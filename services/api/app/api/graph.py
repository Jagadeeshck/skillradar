"""Skill network graph for the signed-in job seeker's latest resume."""
from __future__ import annotations
import logging
from typing import Annotated, Literal
from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import AfterValidator
from sqlalchemy.orm import Session
from app.core.apm import set_transaction_name
from app.core.auth import require_role
from app.db.session import get_db
from app.models import ResumeProfile, User
from app.schemas.graph import SkillNetworkResponse
from app.services.apm_observability import capture_observed_span, stable_hash
from app.services.matching import get_embedder
from app.services.regions import COUNTRY_TO_REGION
from app.services.skill_graph import DEFAULT_LIMIT, MAX_LIMIT, GraphFilters, build_skill_network
logger = logging.getLogger(__name__)
router = APIRouter(prefix="/graph", tags=["graph"], dependencies=[Depends(require_role("job_seeker"))])
def _country(value: str | None) -> str | None:
    if value is None:
        return None
    code = value.upper()
    if code not in COUNTRY_TO_REGION:
        raise ValueError("unknown country")
    return code
Country = Annotated[str | None, AfterValidator(_country), Query(max_length=2, description="ISO-2 code of a supported country")]
@router.get("/skill-network", response_model=SkillNetworkResponse)
def get_skill_network(
    country: Country = None,
    work_mode: Literal["remote", "hybrid", "onsite", "unknown"] | None = None,
    employment_type: Literal["permanent", "contract", "freelance", "part_time", "internship", "unknown"] | None = None,
    min_salary: float | None = Query(default=None, ge=0, le=10_000_000, description="Annual salary in the job's currency"),
    min_score: float | None = Query(default=None, ge=0, le=1),
    role_family: str | None = Query(default=None, min_length=1, max_length=150),
    limit: int = Query(default=DEFAULT_LIMIT, ge=1, le=MAX_LIMIT),
    db: Session = Depends(get_db),
    user: User = Depends(require_role("job_seeker")),
) -> dict:
    set_transaction_name("skillradar.graph.skill_network")
    profile = (
        db.query(ResumeProfile)
        .filter(ResumeProfile.owner_user_id == user.id)
        .order_by(ResumeProfile.created_at.desc(), ResumeProfile.id.desc())
        .first()
    )
    if profile is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Resume profile not found")
    filters = GraphFilters(country, work_mode, employment_type, min_salary, min_score, role_family)
    with capture_observed_span("graph.skill_network", "skillradar.graph", {"skillradar.resume_profile_id_hash": stable_hash(profile.id)}):
        result = build_skill_network(db, profile, filters, limit, get_embedder())
    logger.info(
        "skill network built",
        extra={
            "ecs": {
                "event.action": "graph.skill_network",
                "skillradar.nodes": len(result["nodes"]),
                "skillradar.edges": len(result["edges"]),
                "skillradar.total_jobs": result["total_jobs"],
                "skillradar.shown_jobs": result["shown_jobs"],
            }
        },
    )
    return result
