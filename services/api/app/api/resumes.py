"""Resume library: list, rename, set primary, upload, replace the file, re-parse and delete.
Every query is filtered by the caller's user id, so another user's resume is a 404. Resume text, names and emails never
go to logs or span attributes; only hashed ids, counts and error classes do.
"""
from __future__ import annotations
from typing import Any
from fastapi import APIRouter, Depends, File, HTTPException, Response, UploadFile, status
from fastapi.concurrency import run_in_threadpool
from sqlalchemy.orm import Session
from app.core.apm import capture_span, set_transaction_name
from app.core.auth import require_role
from app.db.session import get_db
from app.models import ResumeProfile, User
from app.schemas.resumes import ResumeDetail, ResumeList, ResumePatch, ResumeScores, ResumeSummary
from app.services import resume_library as library
from app.services import resume_scoring
from app.services.resume_inspect import inspect_file
from app.services.resume_parser import ResumeAnalysis, ResumeTooLargeError, _read_limited, detect_file_kind, extract_text_from_bytes, get_resume_parser
from app.services.resume_library import get_active_resume
router = APIRouter(prefix="/resumes", tags=["resumes"])
def _display_name(profile: ResumeProfile) -> str:
    return profile.label or profile.original_filename or f"Resume {profile.id}"
def _summary(profile: ResumeProfile, active_id: int | None) -> dict[str, Any]:
    return {
        "id": profile.id,
        "label": profile.label,
        "original_filename": profile.original_filename,
        "display_name": _display_name(profile),
        "created_at": profile.created_at,
        "updated_at": profile.updated_at,
        "is_primary": profile.id == active_id,
        "seniority": profile.seniority,
        "years_experience": profile.years_experience,
        "top_titles": list(profile.titles or [])[:3],
        "skill_count": len(profile.extracted_skills or []),
        "parser": profile.parser,
        "file_checks": profile.file_checks,
    }
def _detail(db: Session, user: User, profile: ResumeProfile) -> dict[str, Any]:
    active = library.get_active_resume(db, user)
    return {
        **_summary(profile, active.id if active else None),
        "summary": profile.summary,
        "titles": list(profile.titles or []),
        "target_roles": list(profile.target_roles or []),
        "extracted_skills": list(profile.extracted_skills or []),
        "education": list(profile.education or []),
    }
def _owned_or_404(db: Session, user: User, resume_id: int) -> ResumeProfile:
    profile = library.get_owned(db, user, resume_id)
    if profile is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Resume not found")
    return profile
def _inspect(content: bytes, filename: str | None, content_type: str | None) -> dict[str, Any] | None:
    try:
        return library.file_checks_from_facts(inspect_file(content, detect_file_kind(filename, content_type)))
    except Exception:
        return None
def _extract(content: bytes, filename: str | None, content_type: str | None) -> tuple[str, dict[str, Any] | None]:
    text = extract_text_from_bytes(content, filename, content_type)
    return text, _inspect(content, filename, content_type)
async def read_resume_upload(file: UploadFile) -> tuple[str, dict[str, Any] | None]:
    """Extract the text and the file facts. Maps failures to 413, 415 and 400. Raises 400 when no text is found."""
    try:
        with capture_span("resume text extraction", "skillradar.resume"):
            content = await _read_limited(file)
            text, checks = await run_in_threadpool(_extract, content, file.filename, file.content_type)
    except ResumeTooLargeError as exc:
        raise HTTPException(status_code=413, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_415_UNSUPPORTED_MEDIA_TYPE, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Could not extract text from resume file.") from exc
    if not text.strip():
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Resume file did not contain extractable text.")
    return text, checks
async def _warm_scores(db: Session, profile: ResumeProfile) -> None:
    """Score the new text off the event loop so the first list after an upload is a cache hit."""
    await run_in_threadpool(resume_scoring.warm, db, profile)
def limit_detail() -> str:
    return f"You can keep up to {library.MAX_RESUMES} resumes. Delete one before uploading another."
@router.get("", response_model=ResumeList)
def list_resumes(db: Session = Depends(get_db), user: User = Depends(require_role("job_seeker"))) -> dict[str, Any]:
    set_transaction_name("skillradar.resumes.list")
    rows = library.list_resumes(db, user)
    active_id = rows[0].id if rows else None
    analyses = resume_scoring.analyse_many(db, rows)  # releases the DB transaction before the CPU-bound work
    memo: dict[str, Any] = {}  # per-request: the user's agent preferences, chosen jobs and role targets are loaded once, not per resume
    items = [{**_summary(row, active_id), "scores": resume_scoring.score_pair(db, user, row, analyses[row.id], memo) if row.id in analyses else None} for row in rows]
    return {"items": items, "max_resumes": library.MAX_RESUMES}
@router.post("", response_model=ResumeDetail, status_code=status.HTTP_201_CREATED)
async def upload_resume(file: UploadFile = File(...), db: Session = Depends(get_db), user: User = Depends(require_role("job_seeker"))) -> dict[str, Any]:
    set_transaction_name("skillradar.resumes.create")
    if len(library.list_resumes(db, user)) >= library.MAX_RESUMES:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=limit_detail())
    text, checks = await read_resume_upload(file)
    analysis = await run_in_threadpool(get_resume_parser().analyse, text, file.filename)
    try:
        profile = library.create_from_upload(db, user, analysis, checks)
    except library.ResumeLimitError as exc:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=limit_detail()) from exc
    await _warm_scores(db, profile)
    return _detail(db, user, profile)
@router.get("/{resume_id}/scores", response_model=ResumeScores)
def get_resume_scores(resume_id: int, db: Session = Depends(get_db), user: User = Depends(require_role("job_seeker"))) -> dict[str, Any]:
    set_transaction_name("skillradar.resumes.scores")
    profile = _owned_or_404(db, user, resume_id)
    scores = resume_scoring.compute_scores(db, user, profile)
    if scores is None:
        return {"resume_id": profile.id, "resume_score": None, "ats_score": None, "bands": None, "disclaimer": resume_scoring.DISCLAIMER}
    return {"resume_id": profile.id, **scores}
@router.get("/{resume_id}", response_model=ResumeDetail)
def get_resume(resume_id: int, db: Session = Depends(get_db), user: User = Depends(require_role("job_seeker"))) -> dict[str, Any]:
    set_transaction_name("skillradar.resumes.get")
    return _detail(db, user, _owned_or_404(db, user, resume_id))
@router.patch("/{resume_id}", response_model=ResumeDetail)
def patch_resume(resume_id: int, payload: ResumePatch, db: Session = Depends(get_db), user: User = Depends(require_role("job_seeker"))) -> dict[str, Any]:
    set_transaction_name("skillradar.resumes.patch")
    profile = _owned_or_404(db, user, resume_id)
    if "label" in payload.model_fields_set:
        library.rename(db, user, profile, payload.label)
    if payload.is_primary:
        library.set_primary(db, user, profile)
    return _detail(db, user, profile)
@router.put("/{resume_id}/file", response_model=ResumeDetail)
async def replace_resume_file(resume_id: int, file: UploadFile = File(...), db: Session = Depends(get_db), user: User = Depends(require_role("job_seeker"))) -> dict[str, Any]:
    set_transaction_name("skillradar.resumes.replace")
    profile = _owned_or_404(db, user, resume_id)
    text, checks = await read_resume_upload(file)
    analysis: ResumeAnalysis = await run_in_threadpool(get_resume_parser().analyse, text, file.filename)
    library.replace(db, user, profile, analysis, checks)
    await _warm_scores(db, profile)
    return _detail(db, user, profile)
@router.post("/{resume_id}/reparse", response_model=ResumeDetail)
async def reparse_resume(resume_id: int, db: Session = Depends(get_db), user: User = Depends(require_role("job_seeker"))) -> dict[str, Any]:
    set_transaction_name("skillradar.resumes.reparse")
    profile = _owned_or_404(db, user, resume_id)
    if not (profile.extracted_text or "").strip():
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="This resume has no stored text. Upload the file again.")
    analysis = await run_in_threadpool(get_resume_parser().analyse, profile.extracted_text or "", profile.original_filename)
    library.reparse(db, user, profile, analysis)
    return _detail(db, user, profile)
@router.delete("/{resume_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_resume(resume_id: int, db: Session = Depends(get_db), user: User = Depends(require_role("job_seeker"))) -> Response:
    set_transaction_name("skillradar.resumes.delete")
    library.delete_resume(db, user, _owned_or_404(db, user, resume_id))
    return Response(status_code=status.HTTP_204_NO_CONTENT)
