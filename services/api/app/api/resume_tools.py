"""Resume tools: ATS check, spelling and grammar check, profile completeness.
Uploaded files are held in memory for the request only. Logs carry counts, ids hashed and the score, never text.
"""
from __future__ import annotations
import logging
from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile, status
from fastapi.concurrency import run_in_threadpool
from sqlalchemy.orm import Session
from app.api.routes import _get_job_or_404
from app.core.apm import set_transaction_name
from app.core.auth import require_role
from app.db.session import get_db
from app.models import ResumeProfile, Skill, User
from app.schemas import AtsCheckResponse, CompletenessResponse, SpellcheckRequest, SpellcheckResponse
from app.services.apm_observability import capture_observed_span, stable_hash
from app.services.ats import run_ats_check, target_from_job, target_from_role
from app.services.completeness import profile_completeness
from app.services.resume_inspect import FileFacts, inspect_file
from app.services.resume_parser import ROLE_FAMILIES, ResumeTooLargeError, _read_limited, detect_file_kind, extract_text_from_bytes
from app.services.resume_structure import parse_resume_structure
from app.services.spellcheck import VARIANTS, check_text
logger = logging.getLogger("skillradar.resume_tools")
router = APIRouter(prefix="/resume", tags=["resume-tools"], dependencies=[Depends(require_role("job_seeker"))])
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
def _skill_names(db: Session) -> list[str]:
    return [name for (name,) in db.query(Skill.name).all()]
def _counts(issues: list) -> dict[str, int]:  # type: ignore[type-arg]
    return {kind: sum(1 for i in issues if i.kind == kind) for kind in ("spelling", "variant", "grammar")}
def _read_file(content: bytes, filename: str | None, content_type: str | None) -> tuple[str, FileFacts]:
    kind = detect_file_kind(filename, content_type)
    text = extract_text_from_bytes(content, filename, content_type)
    return text, inspect_file(content, kind)
@router.post("/ats-check", response_model=AtsCheckResponse)
async def ats_check(
    file: UploadFile | None = File(default=None),
    job_id: int | None = Form(default=None),
    target_role: str | None = Form(default=None),
    variant: str = Form(default="en-GB"),
    db: Session = Depends(get_db),
    user: User = Depends(require_role("job_seeker")),
) -> dict:
    set_transaction_name("skillradar.resume.ats_check")
    if variant not in VARIANTS:
        raise HTTPException(status_code=422, detail="variant must be en-GB or en-US")
    if target_role and target_role not in ROLE_FAMILIES:
        raise HTTPException(status_code=422, detail="target_role must be one of the supported role families")
    profile = _latest_profile(db, user)
    target = None
    if job_id is not None:
        job = _get_job_or_404(db, job_id)
        target = target_from_job(job)
    elif target_role:
        target = target_from_role(db, target_role)
    facts: FileFacts | None = None
    text = profile.extracted_text or ""
    if file is not None:
        try:
            content = await _read_limited(file)
            text, facts = await run_in_threadpool(_read_file, content, file.filename, file.content_type)
        except ResumeTooLargeError as exc:
            raise HTTPException(status_code=413, detail=str(exc)) from exc
        except ValueError as exc:
            raise HTTPException(status_code=status.HTTP_415_UNSUPPORTED_MEDIA_TYPE, detail=str(exc)) from exc
        except Exception as exc:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Could not read the uploaded file.") from exc
        if not text.strip():
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="The file did not contain extractable text.")
    if not text.strip():
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Resume has no text to check.")
    extra_terms = _skill_names(db)
    def work() -> dict:
        structure = parse_resume_structure(text)
        issues = check_text(text, variant, extra_terms, structure)
        return run_ats_check(text, structure, facts, target, issues, variant)
    with capture_observed_span("resume.ats_check", "skillradar.resume", {"skillradar.resume_profile_id_hash": stable_hash(profile.id), "skillradar.file_assessed": facts is not None}):
        result = await run_in_threadpool(work)
    logger.info(
        "ats check completed",
        extra={"ecs": {"event.action": "resume.ats_check", "skillradar.user_hash": stable_hash(user.id), "skillradar.score": result["score"], "skillradar.file_assessed": facts is not None, "skillradar.not_assessed": result["score_basis"]["not_assessed"], "skillradar.failed_checks": [c["id"] for c in result["checks"] if c["status"] == "fail"]}},
    )
    return {**result, "resume_profile_id": profile.id, "file_assessed": facts is not None}
@router.post("/spellcheck", response_model=SpellcheckResponse)
async def spellcheck(payload: SpellcheckRequest, db: Session = Depends(get_db), user: User = Depends(require_role("job_seeker"))) -> dict:
    set_transaction_name("skillradar.resume.spellcheck")
    profile = _latest_profile(db, user)
    text = profile.extracted_text or ""
    extra_terms = _skill_names(db)
    def work() -> list:  # type: ignore[type-arg]
        return check_text(text, payload.variant, extra_terms, parse_resume_structure(text))
    issues = await run_in_threadpool(work)
    counts = _counts(issues)
    logger.info("spellcheck completed", extra={"ecs": {"event.action": "resume.spellcheck", "skillradar.user_hash": stable_hash(user.id), "skillradar.issue_counts": counts}})
    return {"variant": payload.variant, "issue_count": len(issues), "counts": counts, "issues": [vars(issue) for issue in issues]}
@router.get("/completeness", response_model=CompletenessResponse)
def completeness(db: Session = Depends(get_db), user: User = Depends(require_role("job_seeker"))) -> dict:
    set_transaction_name("skillradar.resume.completeness")
    profile = _latest_profile(db, user)
    result = profile_completeness(profile, parse_resume_structure(profile.extracted_text or ""))
    return {**result, "resume_profile_id": profile.id}
