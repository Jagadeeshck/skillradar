"""Interview preparation and practice answers.
Every query is filtered by the caller's user id (another user's prep is a 404). Practice answers are personal text:
they are stored for the owner only and never go to logs or span attributes (hashed ids, counts and error classes only).
"""
from __future__ import annotations
import copy
import logging
from datetime import UTC, datetime
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Response, status
from sqlalchemy import func
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, selectinload

from app.ai.factory import get_fallback_provider, get_llm_provider
from app.api.routes import _get_job_or_404
from app.core.apm import set_transaction_name
from app.core.auth import require_role
from app.db.session import get_db
from app.models import ApplicationEvent, InterviewAttempt, InterviewPrep, Job, JobApplication, JobSkill, User
from app.schemas import (
    ChecklistUpdate,
    InterviewAttemptRead,
    InterviewPrepCreate,
    InterviewPrepRead,
    InterviewPrepSummary,
    PracticeRequest,
)
from app.services.apm_observability import capture_observed_span, stable_hash
from app.services.interview import build_prep, question_index
from app.services.interview_scoring import MAX_ANSWER_CHARS, MAX_ATTEMPTS_PER_PREP, score_answer
from app.services.resume_parser import ROLE_FAMILIES
from app.services.resume_source import load_source_content

logger = logging.getLogger("skillradar.interview")
router = APIRouter(prefix="/interview-preps", tags=["interview"], dependencies=[Depends(require_role("job_seeker"))])


def _get_prep(db: Session, user: User, prep_id: int) -> InterviewPrep:
    prep = db.query(InterviewPrep).filter(InterviewPrep.id == prep_id, InterviewPrep.user_id == user.id).first()
    if prep is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Interview prep not found")
    return prep


def _log(action: str, user: User, prep: InterviewPrep | None = None, **fields: Any) -> None:
    ecs: dict[str, Any] = {"event.action": action, "skillradar.user_hash": stable_hash(user.id), **fields}
    if prep is not None:
        ecs["skillradar.prep_hash"] = stable_hash(prep.id)
    logger.info(action.replace(".", " ").replace("_", " "), extra={"ecs": ecs})


def _ensure_application(db: Session, user: User, job_id: int) -> JobApplication:
    """The saved application the prep links to, created like the tracker does when the job is not tracked yet."""
    existing = db.query(JobApplication).filter(JobApplication.user_id == user.id, JobApplication.job_id == job_id).first()
    if existing is not None:
        return existing
    application = JobApplication(user_id=user.id, job_id=job_id, status="saved", status_updated_at=datetime.now(UTC))
    application.events.append(ApplicationEvent(from_status=None, to_status="saved"))
    db.add(application)
    try:
        db.flush()
    except IntegrityError:
        db.rollback()
        found = db.query(JobApplication).filter(JobApplication.user_id == user.id, JobApplication.job_id == job_id).first()
        if found is None:
            raise
        return found
    return application


def _summary(prep: InterviewPrep) -> dict[str, Any]:
    checklist = (prep.content or {}).get("checklist") or []
    return {
        "id": prep.id,
        "job_id": prep.job_id,
        "application_id": prep.application_id,
        "target_role": prep.target_role,
        "title": prep.title,
        "checklist_done": sum(1 for item in checklist if item.get("done")),
        "checklist_total": len(checklist),
        "created_at": prep.created_at,
        "updated_at": prep.updated_at,
    }


@router.post("", response_model=InterviewPrepRead)
def create_prep(
    payload: InterviewPrepCreate, response: Response, db: Session = Depends(get_db), user: User = Depends(require_role("job_seeker"))
) -> InterviewPrep:
    set_transaction_name("skillradar.interview.create")
    if (payload.job_id is None) == (payload.target_role is None):
        raise HTTPException(status_code=422, detail="Provide either job_id or target_role.")
    if payload.target_role is not None and payload.target_role not in ROLE_FAMILIES:
        raise HTTPException(status_code=422, detail="target_role must be one of the supported role families")
    job: Job | None = None
    if payload.job_id is not None:
        _get_job_or_404(db, payload.job_id)
        job = db.query(Job).options(selectinload(Job.skills).selectinload(JobSkill.skill), selectinload(Job.company)).filter(Job.id == payload.job_id).one()
    query = db.query(InterviewPrep).filter(InterviewPrep.user_id == user.id)
    existing = (
        query.filter(InterviewPrep.job_id == payload.job_id) if job is not None else query.filter(InterviewPrep.job_id.is_(None), InterviewPrep.target_role == payload.target_role)
    ).order_by(InterviewPrep.id.desc()).first()
    if existing is not None:
        return existing
    source = load_source_content(db, user)
    if source is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Resume profile not found")
    with capture_observed_span("interview.build", "skillradar.interview", {"skillradar.has_job": job is not None}):
        title, content = build_prep(db, source[0], job, payload.target_role)
    application = _ensure_application(db, user, job.id) if job is not None else None
    prep = InterviewPrep(
        user_id=user.id,
        job_id=job.id if job is not None else None,
        application_id=application.id if application is not None else None,
        target_role=payload.target_role,
        title=title,
        content=content,
    )
    db.add(prep)
    db.commit()
    db.refresh(prep)
    response.status_code = status.HTTP_201_CREATED
    _log("interview_prep.created", user, prep, **{"skillradar.technical_count": len(content["technical"]), "skillradar.has_job": job is not None})
    return prep


@router.get("", response_model=list[InterviewPrepSummary])
def list_preps(db: Session = Depends(get_db), user: User = Depends(require_role("job_seeker"))) -> list[dict[str, Any]]:
    rows = db.query(InterviewPrep).filter(InterviewPrep.user_id == user.id).order_by(InterviewPrep.created_at.desc(), InterviewPrep.id.desc()).all()
    return [_summary(row) for row in rows]


@router.get("/{prep_id}", response_model=InterviewPrepRead)
def get_prep(prep_id: int, db: Session = Depends(get_db), user: User = Depends(require_role("job_seeker"))) -> InterviewPrep:
    return _get_prep(db, user, prep_id)


@router.patch("/{prep_id}/checklist", response_model=InterviewPrepRead)
def update_checklist(
    prep_id: int, payload: ChecklistUpdate, db: Session = Depends(get_db), user: User = Depends(require_role("job_seeker"))
) -> InterviewPrep:
    set_transaction_name("skillradar.interview.checklist")
    prep = _get_prep(db, user, prep_id)
    content = copy.deepcopy(prep.content)
    items = {item["key"]: item for item in content.get("checklist") or []}
    unknown = [entry.key for entry in payload.items if entry.key not in items]
    if unknown:
        raise HTTPException(status_code=422, detail="Unknown checklist item")
    for entry in payload.items:
        items[entry.key]["done"] = entry.done
    prep.content = content
    prep.updated_at = datetime.now(UTC)
    db.commit()
    db.refresh(prep)
    return prep


@router.post("/{prep_id}/practice", response_model=InterviewAttemptRead, status_code=status.HTTP_201_CREATED)
def practice(
    prep_id: int, payload: PracticeRequest, db: Session = Depends(get_db), user: User = Depends(require_role("job_seeker"))
) -> InterviewAttempt:
    set_transaction_name("skillradar.interview.practice")
    prep = _get_prep(db, user, prep_id)
    offered = {q["key"] for q in (prep.content.get("technical") or [])} | {q["key"] for q in (prep.content.get("behavioural") or [])}
    question = question_index().get(payload.question_key)
    if question is None or payload.question_key not in offered:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Question not found in this prep")
    attempts = db.query(func.count(InterviewAttempt.id)).filter(InterviewAttempt.prep_id == prep.id).scalar() or 0
    if attempts >= MAX_ATTEMPTS_PER_PREP:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Practice limit reached for this prep. Delete it to start again.")
    answer = payload.answer.strip()[:MAX_ANSWER_CHARS]
    if not answer:
        raise HTTPException(status_code=422, detail="Answer must not be empty")
    llm = get_llm_provider() if payload.use_ai else None
    fallback = get_fallback_provider() if payload.use_ai else None
    names = [user.display_name or "", str(((load_source_content(db, user) or ({}, ""))[0].get("contact") or {}).get("name") or "")] if payload.use_ai else []
    with capture_observed_span("interview.score", "skillradar.interview", {"skillradar.use_ai": payload.use_ai, "skillradar.question_hash": stable_hash(payload.question_key)}):
        result = score_answer(question, answer, use_ai=payload.use_ai, llm=llm, fallback=fallback, names=names)
    attempt = InterviewAttempt(
        prep_id=prep.id,
        user_id=user.id,
        question_key=payload.question_key,
        answer=answer,
        score=int(result["score"]),
        feedback={k: result[k] for k in ("breakdown", "covered", "missed", "tips", "ai_feedback")},
        mode=result["mode"],
    )
    db.add(attempt)
    db.commit()
    db.refresh(attempt)
    _log("interview_prep.practised", user, prep, **{"skillradar.mode": attempt.mode, "skillradar.score": attempt.score, "skillradar.answer_chars": len(answer)})
    return attempt


@router.get("/{prep_id}/attempts", response_model=list[InterviewAttemptRead])
def list_attempts(prep_id: int, db: Session = Depends(get_db), user: User = Depends(require_role("job_seeker"))) -> list[InterviewAttempt]:
    prep = _get_prep(db, user, prep_id)
    return (
        db.query(InterviewAttempt)
        .filter(InterviewAttempt.prep_id == prep.id, InterviewAttempt.user_id == user.id)
        .order_by(InterviewAttempt.id.desc())
        .limit(MAX_ATTEMPTS_PER_PREP)
        .all()
    )


@router.delete("/{prep_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_prep(prep_id: int, db: Session = Depends(get_db), user: User = Depends(require_role("job_seeker"))) -> Response:
    prep = _get_prep(db, user, prep_id)
    db.delete(prep)
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)
