"""Career role-family assessment for the signed-in job seeker. Computed from the caller's own resume only."""
from __future__ import annotations
import logging
import time
from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session, joinedload, selectinload
from app.core.apm import set_transaction_name
from app.core.auth import require_role
from app.db.session import get_db
from app.models import AgentPreferences, Job, ResumeProfile, User
from app.schemas.career import CareerGraphResponse, CareerJobBrief, CareerPreferenceRead, CareerPreferenceWrite, CareerRolesResponse
from app.services import career_cache
from app.services.apm_observability import capture_observed_span, stable_hash
from app.services.career_preferences import list_preferences, set_preference
from app.services.career_brief import build_brief
from app.services.career_graph import GraphSelectionError, build_graph
from app.services.career_roles import build_career_roles
from app.services.career_taxonomy import load_taxonomy
from app.services.job_role_index import get_index
from app.ai.factory import get_llm_provider
from app.services.matching import get_embedder
logger = logging.getLogger(__name__)
router = APIRouter(prefix="/career", tags=["career"], dependencies=[Depends(require_role("job_seeker"))])
@router.get("/roles", response_model=CareerRolesResponse)
def get_career_roles(
    refresh: bool = Query(default=False, description="Skip the 60-second cache"),
    db: Session = Depends(get_db),
    user: User = Depends(require_role("job_seeker")),
) -> dict:
    set_transaction_name("skillradar.career.roles")
    resume = (
        db.query(ResumeProfile)
        .filter(ResumeProfile.owner_user_id == user.id)
        .order_by(ResumeProfile.created_at.desc(), ResumeProfile.id.desc())
        .first()
    )
    states = list_preferences(db, user.id)
    signature = ",".join(f"{k}:{v}" for k, v in sorted(states.items()))
    now = time.monotonic()
    resume_id = resume.id if resume else None
    if not refresh and (hit := career_cache.cached(user.id, resume_id, signature, now)) is not None:
        return hit
    taxonomy = load_taxonomy()
    prefs = db.query(AgentPreferences).filter(AgentPreferences.user_id == user.id).first()
    with capture_observed_span("career.roles", "skillradar.career", {"skillradar.user_hash": stable_hash(user.id)}):
        result = build_career_roles(db, resume, prefs, states, taxonomy, get_index(db, taxonomy), get_embedder(), get_llm_provider() if prefs and prefs.use_ai else None)
    career_cache.store(user.id, resume_id, signature, now, result)
    logger.info(
        "career roles built",
        extra={"ecs": {"event": {"action": "career_roles"}, "skillradar": {
            "user_hash": stable_hash(user.id), "needs_resume": result["needs_resume"], "mode": result["mode"],
            "strong": sum(i["tier"] == "strong" for i in result["items"]), "stretch": sum(i["tier"] == "stretch" for i in result["items"]),
            "hidden": len(result["hidden"]),
        }}},
    )
    return result
@router.put("/roles/{role_id}/preference", response_model=CareerPreferenceRead)
def put_role_preference(
    role_id: str,
    payload: CareerPreferenceWrite,
    db: Session = Depends(get_db),
    user: User = Depends(require_role("job_seeker")),
) -> dict:
    set_transaction_name("skillradar.career.role_preference")
    if load_taxonomy().get(role_id) is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Unknown role family")
    set_preference(db, user.id, role_id, payload.state)
    career_cache.invalidate(user.id)
    logger.info("career role preference set", extra={"ecs": {"event": {"action": "career_role_preference"}, "skillradar": {"user_hash": stable_hash(user.id), "state": payload.state}}})
    return {"role_id": role_id, "state": payload.state}

@router.get("/graph", response_model=CareerGraphResponse)
def get_career_graph(
    role: str | None = Query(default=None, max_length=60),
    location: str | None = Query(default=None, max_length=120),
    company_id: int | None = Query(default=None, ge=1),
    db: Session = Depends(get_db),
    user: User = Depends(require_role("job_seeker")),
) -> dict:
    set_transaction_name("skillradar.career.graph")
    resume = (
        db.query(ResumeProfile)
        .filter(ResumeProfile.owner_user_id == user.id)
        .order_by(ResumeProfile.created_at.desc(), ResumeProfile.id.desc())
        .first()
    )
    prefs = db.query(AgentPreferences).filter(AgentPreferences.user_id == user.id).first()
    taxonomy = load_taxonomy()
    with capture_observed_span("career.graph", "skillradar.career", {"skillradar.user_hash": stable_hash(user.id)}):
        try:
            result = build_graph(db, resume, prefs, list_preferences(db, user.id), taxonomy, get_index(db, taxonomy), role, location, company_id)
        except GraphSelectionError as exc:
            raise HTTPException(status_code=exc.status_code, detail=exc.detail) from exc
    logger.info(
        "career graph built",
        extra={"ecs": {"event": {"action": "career_graph"}, "skillradar": {
            "user_hash": stable_hash(user.id), "level": result["level"], "nodes": len(result["nodes"]), "rows": len(result["rows"]), "needs_resume": result["needs_resume"],
        }}},
    )
    return result

@router.get("/jobs/{job_id}/brief", response_model=CareerJobBrief)
def get_job_brief(
    job_id: int,
    db: Session = Depends(get_db),
    user: User = Depends(require_role("job_seeker")),
) -> dict:
    set_transaction_name("skillradar.career.job_brief")
    job = db.query(Job).options(selectinload(Job.skills), joinedload(Job.company)).filter(Job.id == job_id).first()
    if job is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Job not found")
    resume = (
        db.query(ResumeProfile)
        .filter(ResumeProfile.owner_user_id == user.id)
        .order_by(ResumeProfile.created_at.desc(), ResumeProfile.id.desc())
        .first()
    )
    prefs = db.query(AgentPreferences).filter(AgentPreferences.user_id == user.id).first()
    taxonomy = load_taxonomy()
    with capture_observed_span("career.job_brief", "skillradar.career", {"skillradar.user_hash": stable_hash(user.id)}):
        result = build_brief(db, user.id, resume, prefs, list_preferences(db, user.id), taxonomy, get_index(db, taxonomy), job)
    logger.info(
        "career job brief built",
        extra={"ecs": {"event": {"action": "career_job_brief"}, "skillradar": {
            "user_hash": stable_hash(user.id), "job_id": job.id, "needs_resume": result["needs_resume"], "roles": len(result["roles"]),
        }}},
    )
    return result
