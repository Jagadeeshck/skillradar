"""Stored CV versions, rewrite suggestions and DOCX/PDF downloads.

Every query is filtered by the caller's user id, so another user's document or suggestion is a 404. CV text, bullets,
names, emails and phone numbers never go to logs or span attributes; only hashed ids, counts and error classes do.
"""
from __future__ import annotations

import copy
import logging
from typing import Any, Literal

from fastapi import APIRouter, Depends, HTTPException, Query, Response, status
from sqlalchemy.orm import Session

from app.ai.factory import get_fallback_provider, get_llm_provider
from app.api.routes import _get_job_or_404
from app.core.apm import set_transaction_name
from app.core.auth import require_role
from app.db.session import get_db
from app.models import ResumeDocument, ResumeProfile, RewriteSuggestion, User
from app.schemas import (
    ResumeDocumentFromProfile,
    ResumeDocumentPatch,
    ResumeDocumentRead,
    ResumeDocumentTailor,
    ResumeDocumentUpdated,
    RewriteAcceptResponse,
    RewriteSuggestionCreate,
    RewriteSuggestionRead,
    RewriteSuggestionsResponse,
)
from app.services.apm_observability import capture_observed_span, stable_hash
from app.services.ats import target_from_job, target_from_role
from app.services.guardrail import build_source_facts, check_generated, content_text_items, known_company_names
from app.services.resume_parser import ROLE_FAMILIES
from app.services.resume_render import render_docx, render_pdf
from app.services.rewrite import apply_at_path, content_from_profile, generate_suggestions, get_at_path, order_skills

logger = logging.getLogger("skillradar.resume_documents")

router = APIRouter(prefix="/resume-documents", tags=["resume-documents"], dependencies=[Depends(require_role("job_seeker"))])

_MEDIA = {
    "docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    "pdf": "application/pdf",
}
_TARGET_JOB_SKILLS = 10


def _get_document(db: Session, user: User, document_id: int) -> ResumeDocument:
    document = db.query(ResumeDocument).filter(ResumeDocument.id == document_id, ResumeDocument.user_id == user.id).first()
    if document is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Resume document not found")
    return document


def _get_suggestion(db: Session, user: User, suggestion_id: int) -> RewriteSuggestion:
    suggestion = db.query(RewriteSuggestion).filter(RewriteSuggestion.id == suggestion_id, RewriteSuggestion.user_id == user.id).first()
    if suggestion is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Suggestion not found")
    return suggestion


def _latest_profile(db: Session, user: User) -> ResumeProfile:
    profile = (
        db.query(ResumeProfile)
        .filter(ResumeProfile.owner_user_id == user.id)
        .order_by(ResumeProfile.created_at.desc(), ResumeProfile.id.desc())
        .first()
    )
    if profile is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Resume profile not found")
    return profile


def _log(action: str, user: User, document: ResumeDocument | None = None, **fields: Any) -> None:
    ecs: dict[str, Any] = {"event.action": action, "skillradar.user_hash": stable_hash(user.id), **fields}
    if document is not None:
        ecs["skillradar.document_hash"] = stable_hash(document.id)
    logger.info(action.replace(".", " ").replace("_", " "), extra={"ecs": ecs})


@router.post("/from-profile", response_model=ResumeDocumentRead)
def create_from_profile(
    response: Response,
    payload: ResumeDocumentFromProfile | None = None,
    db: Session = Depends(get_db),
    user: User = Depends(require_role("job_seeker")),
) -> ResumeDocument:
    set_transaction_name("skillradar.resume_documents.from_profile")
    profile = _latest_profile(db, user)
    existing = (
        db.query(ResumeDocument)
        .filter(ResumeDocument.user_id == user.id, ResumeDocument.resume_profile_id == profile.id, ResumeDocument.kind == "base")
        .first()
    )
    if existing is not None:
        return existing
    document = ResumeDocument(
        user_id=user.id,
        resume_profile_id=profile.id,
        kind="base",
        title="Base CV",
        variant=(payload.variant if payload else "en-GB"),
        content=content_from_profile(profile),
    )
    db.add(document)
    db.commit()
    db.refresh(document)
    response.status_code = status.HTTP_201_CREATED
    _log("resume_document.created", user, document, **{"skillradar.document_kind": "base"})
    return document


@router.get("", response_model=list[ResumeDocumentRead])
def list_documents(db: Session = Depends(get_db), user: User = Depends(require_role("job_seeker"))) -> list[ResumeDocument]:
    return db.query(ResumeDocument).filter(ResumeDocument.user_id == user.id).order_by(ResumeDocument.created_at.desc(), ResumeDocument.id.desc()).all()


@router.get("/{document_id}", response_model=ResumeDocumentRead)
def get_document(document_id: int, db: Session = Depends(get_db), user: User = Depends(require_role("job_seeker"))) -> ResumeDocument:
    return _get_document(db, user, document_id)


@router.patch("/{document_id}", response_model=ResumeDocumentUpdated)
def update_document(
    document_id: int, payload: ResumeDocumentPatch, db: Session = Depends(get_db), user: User = Depends(require_role("job_seeker"))
) -> dict[str, Any]:
    set_transaction_name("skillradar.resume_documents.update")
    document = _get_document(db, user, document_id)
    flags: list[dict[str, Any]] = []
    if payload.content is not None:
        new_content = payload.content.model_dump()
        profile = db.get(ResumeProfile, document.resume_profile_id)
        original = content_from_profile(profile) if profile is not None else {}
        facts = build_source_facts(original)
        known_names = known_company_names(db)
        old = dict(content_text_items(document.content or {}))
        for path, text in content_text_items(new_content):
            if old.get(path) != text:
                result = check_generated(text, facts, known_names=known_names)
                if not result.ok:
                    flags.append({"path": path, "violations": result.violations})
        document.content = new_content
    if payload.title is not None:
        document.title = payload.title
    if payload.variant is not None:
        document.variant = payload.variant
    db.commit()
    db.refresh(document)
    _log("resume_document.updated", user, document, **{"skillradar.flag_count": len(flags)})
    return {**ResumeDocumentRead.model_validate(document).model_dump(), "flags": flags}


@router.delete("/{document_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_document(document_id: int, db: Session = Depends(get_db), user: User = Depends(require_role("job_seeker"))) -> Response:
    document = _get_document(db, user, document_id)
    db.delete(document)
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post("/{document_id}/suggestions", response_model=RewriteSuggestionsResponse)
def create_suggestions(
    document_id: int, payload: RewriteSuggestionCreate, db: Session = Depends(get_db), user: User = Depends(require_role("job_seeker"))
) -> dict[str, Any]:
    set_transaction_name("skillradar.resume_documents.suggestions")
    document = _get_document(db, user, document_id)
    target: dict[str, Any] | None = None
    job_context: dict[str, Any] | None = None
    job_id = payload.job_id or document.target_job_id
    if job_id is not None:
        job = _get_job_or_404(db, job_id)
        target = target_from_job(job)
        job_context = {"title": job.title, "skills": [k["name"] for k in target["keywords"][:_TARGET_JOB_SKILLS]]}
    elif payload.target_role:
        if payload.target_role not in ROLE_FAMILIES:
            raise HTTPException(status_code=422, detail="target_role must be one of the supported role families")
        target = target_from_role(db, payload.target_role)
    names = [str((document.content.get("contact") or {}).get("name") or ""), user.display_name or ""]
    llm = get_llm_provider() if payload.use_ai else None
    fallback = get_fallback_provider() if payload.use_ai else None
    with capture_observed_span("resume.rewrite", "skillradar.resume", {"skillradar.document_hash": stable_hash(document.id), "skillradar.use_ai": payload.use_ai}):
        generated, tips = generate_suggestions(
            document.content, variant=document.variant, target=target, job=job_context, use_ai=payload.use_ai, llm=llm, fallback=fallback, names=names,
            known_names=known_company_names(db),
        )
    db.query(RewriteSuggestion).filter(
        RewriteSuggestion.document_id == document.id, RewriteSuggestion.user_id == user.id, RewriteSuggestion.status.in_(("pending", "blocked"))
    ).delete(synchronize_session=False)
    rows = [RewriteSuggestion(user_id=user.id, document_id=document.id, **item) for item in generated]
    db.add_all(rows)
    db.commit()
    for row in rows:
        db.refresh(row)
    _log(
        "resume_document.suggestions",
        user,
        document,
        **{"skillradar.suggestion_count": len(rows), "skillradar.blocked_count": sum(1 for r in rows if r.status == "blocked"), "skillradar.use_ai": payload.use_ai},
    )
    return {"suggestions": rows, "tips": tips}


@router.get("/{document_id}/suggestions", response_model=list[RewriteSuggestionRead])
def list_suggestions(document_id: int, db: Session = Depends(get_db), user: User = Depends(require_role("job_seeker"))) -> list[RewriteSuggestion]:
    document = _get_document(db, user, document_id)
    return db.query(RewriteSuggestion).filter(RewriteSuggestion.document_id == document.id, RewriteSuggestion.user_id == user.id).order_by(RewriteSuggestion.id).all()


@router.post("/suggestions/{suggestion_id}/accept", response_model=RewriteAcceptResponse)
def accept_suggestion(suggestion_id: int, db: Session = Depends(get_db), user: User = Depends(require_role("job_seeker"))) -> dict[str, Any]:
    set_transaction_name("skillradar.resume_documents.accept")
    suggestion = _get_suggestion(db, user, suggestion_id)
    document = _get_document(db, user, suggestion.document_id)
    if suggestion.status == "blocked":
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="This suggestion was blocked because it adds facts that are not in your CV.")
    if suggestion.status != "pending":
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=f"Suggestion is already {suggestion.status}.")
    if get_at_path(document.content, suggestion.path) != suggestion.before:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Your CV changed since this suggestion was made. Generate new suggestions.")
    result = check_generated(suggestion.after, build_source_facts(document.content), known_names=known_company_names(db))
    if not result.ok:
        suggestion.status = "blocked"
        suggestion.guardrail = result.as_dict()
        db.commit()
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="This suggestion was blocked because it adds facts that are not in your CV.")
    try:
        document.content = apply_at_path(document.content, suggestion.path, suggestion.after)
    except ValueError:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Suggestion no longer applies.") from None
    suggestion.status = "accepted"
    db.commit()
    db.refresh(suggestion)
    db.refresh(document)
    _log("resume_document.suggestion_accepted", user, document, **{"skillradar.suggestion_mode": suggestion.mode})
    return {"suggestion": suggestion, "document": document}


@router.post("/suggestions/{suggestion_id}/reject", response_model=RewriteSuggestionRead)
def reject_suggestion(suggestion_id: int, db: Session = Depends(get_db), user: User = Depends(require_role("job_seeker"))) -> RewriteSuggestion:
    suggestion = _get_suggestion(db, user, suggestion_id)
    if suggestion.status == "accepted":
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Suggestion is already accepted.")
    suggestion.status = "rejected"
    db.commit()
    db.refresh(suggestion)
    return suggestion


@router.post("/{document_id}/tailor", response_model=ResumeDocumentRead)
def tailor_document(
    document_id: int, payload: ResumeDocumentTailor, response: Response, db: Session = Depends(get_db), user: User = Depends(require_role("job_seeker"))
) -> ResumeDocument:
    set_transaction_name("skillradar.resume_documents.tailor")
    source = _get_document(db, user, document_id)
    if source.kind != "base":
        raise HTTPException(status_code=422, detail="Tailor from the base version.")
    job = _get_job_or_404(db, payload.job_id)
    content = copy.deepcopy(source.content)
    content["skills"] = order_skills([s for s in content.get("skills") or []], target_from_job(job))
    title = f"Tailored for {job.title}"[:255]
    existing = db.query(ResumeDocument).filter(ResumeDocument.user_id == user.id, ResumeDocument.target_job_id == job.id).first()
    if existing is not None:
        db.query(RewriteSuggestion).filter(RewriteSuggestion.document_id == existing.id).delete(synchronize_session=False)
        existing.content, existing.title, existing.variant, existing.resume_profile_id = content, title, source.variant, source.resume_profile_id
        document = existing
    else:
        document = ResumeDocument(
            user_id=user.id, resume_profile_id=source.resume_profile_id, kind="tailored", target_job_id=job.id, title=title, variant=source.variant, content=content
        )
        db.add(document)
        response.status_code = status.HTTP_201_CREATED
    db.commit()
    db.refresh(document)
    _log("resume_document.tailored", user, document, **{"skillradar.replaced": existing is not None})
    return document


@router.get("/{document_id}/download")
def download_document(
    document_id: int,
    file_format: Literal["docx", "pdf"] = Query(alias="format"),
    db: Session = Depends(get_db),
    user: User = Depends(require_role("job_seeker")),
) -> Response:
    set_transaction_name("skillradar.resume_documents.download")
    document = _get_document(db, user, document_id)
    with capture_observed_span("resume.render", "skillradar.resume", {"skillradar.document_hash": stable_hash(document.id), "skillradar.format": file_format}):
        data = render_docx(document.content, document.variant) if file_format == "docx" else render_pdf(document.content, document.variant)
    _log("resume_document.downloaded", user, document, **{"skillradar.format": file_format, "skillradar.bytes": len(data)})
    return Response(
        content=data,
        media_type=_MEDIA[file_format],
        headers={
            "Content-Disposition": f'attachment; filename="skillradar-cv-{int(document.id)}.{file_format}"',
            "X-Content-Type-Options": "nosniff",
            "Cache-Control": "no-store",
        },
    )
