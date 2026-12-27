"""Cover letters and recruiter emails stored with a tracked application.
Every query is filtered by the caller's user id (another user's application or document is a 404). CV text, letter
text, names, emails and phone numbers never go to logs or span attributes: hashed ids, counts and error classes only.
"""
from __future__ import annotations
import logging
from typing import Any, Literal
from fastapi import APIRouter, Depends, HTTPException, Query, Response, status
from sqlalchemy.orm import Session, selectinload
from app.ai.factory import get_fallback_provider, get_llm_provider
from app.api.job_seeker import _get_application
from app.core.apm import set_transaction_name
from app.core.auth import require_role
from app.db.session import get_db
from app.models import ApplicationDocument, Job, JobSkill, User
from app.schemas import (
    ApplicationDocumentGenerate,
    ApplicationDocumentKind,
    ApplicationDocumentPatch,
    ApplicationDocumentRead,
    ApplicationDocumentUpdated,
)
from app.services.apm_observability import capture_observed_span, stable_hash
from app.services.guardrail import known_company_names
from app.services.letters import LetterGuardrailError, check_letter, generate_letter, letter_context
from app.services.resume_render import render_letter_docx, render_letter_pdf
from app.services.resume_source import load_source_content
logger = logging.getLogger("skillradar.application_documents")
router = APIRouter(tags=["application-documents"], dependencies=[Depends(require_role("job_seeker"))])
_MEDIA = {
    "docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    "pdf": "application/pdf",
}
def _get_document(db: Session, user: User, document_id: int) -> ApplicationDocument:
    document = db.query(ApplicationDocument).filter(ApplicationDocument.id == document_id, ApplicationDocument.user_id == user.id).first()
    if document is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Document not found")
    return document
def _load_job(db: Session, job_id: int) -> Job:
    job = db.query(Job).options(selectinload(Job.skills).selectinload(JobSkill.skill), selectinload(Job.company)).filter(Job.id == job_id).first()
    if job is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Job not found")
    return job
def _log(action: str, user: User, document: ApplicationDocument | None = None, **fields: Any) -> None:
    ecs: dict[str, Any] = {"event.action": action, "skillradar.user_hash": stable_hash(user.id), **fields}
    if document is not None:
        ecs["skillradar.document_hash"] = stable_hash(document.id)
    logger.info(action.replace(".", " ").replace("_", " "), extra={"ecs": ecs})
@router.post("/applications/{application_id}/documents/{kind}/generate", response_model=ApplicationDocumentRead)
def generate_document(
    application_id: int,
    kind: ApplicationDocumentKind,
    response: Response,
    payload: ApplicationDocumentGenerate | None = None,
    db: Session = Depends(get_db),
    user: User = Depends(require_role("job_seeker")),
) -> ApplicationDocument:
    set_transaction_name("skillradar.application_documents.generate")
    application = _get_application(db, user, application_id)
    source = load_source_content(db, user)
    if source is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Resume profile not found")
    content, _variant = source
    job = _load_job(db, application.job_id)
    use_ai = bool(payload and payload.use_ai)
    llm = get_llm_provider() if use_ai else None
    fallback = get_fallback_provider() if use_ai else None
    try:
        with capture_observed_span("letters.generate", "skillradar.letters", {"skillradar.kind": kind, "skillradar.use_ai": use_ai}):
            subject, body, mode, guardrail = generate_letter(
                kind, content, job, use_ai=use_ai, llm=llm, fallback=fallback, names=[user.display_name or ""], known_names=known_company_names(db)
            )
    except LetterGuardrailError as exc:
        _log("application_document.guardrail_failed", user, **{"skillradar.kinds": ",".join(exc.kinds), "skillradar.kind": kind})
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail="Could not generate this document.") from None
    existing = db.query(ApplicationDocument).filter(ApplicationDocument.application_id == application.id, ApplicationDocument.kind == kind).first()
    if existing is not None:
        existing.subject, existing.body, existing.mode, existing.guardrail = subject, body, mode, guardrail
        document = existing
    else:
        document = ApplicationDocument(
            application_id=application.id, user_id=user.id, kind=kind, subject=subject, body=body, mode=mode, guardrail=guardrail
        )
        db.add(document)
        response.status_code = status.HTTP_201_CREATED
    db.commit()
    db.refresh(document)
    _log("application_document.generated", user, document, **{"skillradar.kind": kind, "skillradar.mode": mode, "skillradar.replaced": existing is not None})
    return document
@router.get("/applications/{application_id}/documents", response_model=list[ApplicationDocumentRead])
def list_documents(application_id: int, db: Session = Depends(get_db), user: User = Depends(require_role("job_seeker"))) -> list[ApplicationDocument]:
    application = _get_application(db, user, application_id)
    return (
        db.query(ApplicationDocument)
        .filter(ApplicationDocument.application_id == application.id, ApplicationDocument.user_id == user.id)
        .order_by(ApplicationDocument.kind)
        .all()
    )
@router.patch("/application-documents/{document_id}", response_model=ApplicationDocumentUpdated)
def update_document(
    document_id: int, payload: ApplicationDocumentPatch, db: Session = Depends(get_db), user: User = Depends(require_role("job_seeker"))
) -> dict[str, Any]:
    set_transaction_name("skillradar.application_documents.update")
    document = _get_document(db, user, document_id)
    if payload.subject is not None:
        document.subject = payload.subject
    if payload.body is not None:
        document.body = payload.body
    flags: list[dict[str, str]] = []
    source = load_source_content(db, user)
    if source is not None:
        application = _get_application(db, user, document.application_id)
        job = _load_job(db, application.job_id)
        result = check_letter(
            document.subject, document.body, source[0], letter_context(source[0], job), known_company_names(db)
        )
        flags = result.violations
        document.guardrail = result.as_dict()
    if payload.subject is not None or payload.body is not None:
        document.mode = "edited"
    db.commit()
    db.refresh(document)
    _log("application_document.updated", user, document, **{"skillradar.flag_count": len(flags)})
    return {**ApplicationDocumentRead.model_validate(document).model_dump(), "flags": flags}
@router.delete("/application-documents/{document_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_document(document_id: int, db: Session = Depends(get_db), user: User = Depends(require_role("job_seeker"))) -> Response:
    document = _get_document(db, user, document_id)
    db.delete(document)
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)
@router.get("/application-documents/{document_id}/download")
def download_document(
    document_id: int,
    file_format: Literal["docx", "pdf"] = Query(alias="format"),
    db: Session = Depends(get_db),
    user: User = Depends(require_role("job_seeker")),
) -> Response:
    set_transaction_name("skillradar.application_documents.download")
    document = _get_document(db, user, document_id)
    if document.kind != "cover_letter":
        raise HTTPException(status_code=422, detail="Only cover letters can be downloaded.")
    source = load_source_content(db, user)
    name = str(((source[0] if source else {}).get("contact") or {}).get("name") or "")
    with capture_observed_span("letters.render", "skillradar.letters", {"skillradar.document_hash": stable_hash(document.id), "skillradar.format": file_format}):
        data = render_letter_docx(document.body, name) if file_format == "docx" else render_letter_pdf(document.body, name)
    _log("application_document.downloaded", user, document, **{"skillradar.format": file_format, "skillradar.bytes": len(data)})
    return Response(
        content=data,
        media_type=_MEDIA[file_format],
        headers={
            "Content-Disposition": f'attachment; filename="skillradar-cover-letter-{int(document.id)}.{file_format}"',
            "X-Content-Type-Options": "nosniff",
            "Cache-Control": "no-store",
        },
    )
