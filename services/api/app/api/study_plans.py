"""Study plans for job seekers. Rows are per user; another user's plan is a 404."""
from __future__ import annotations

import logging

from fastapi import APIRouter, Depends, HTTPException, Response, status
from sqlalchemy.orm import Session

from app.ai.factory import get_fallback_provider, get_llm_provider
from app.core.apm import set_transaction_name
from app.core.auth import require_role
from app.db.session import get_db
from app.models import ResumeProfile, StudyPlan, User
from app.schemas.learning import StudyPlanCreate, StudyPlanRead
from app.services.apm_observability import capture_observed_span, stable_hash
from app.services.study_plan import JobNotFoundError, PlanInputs, UnknownRoleError, build_study_plan, stored_inputs

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/study-plans", tags=["study-plans"], dependencies=[Depends(require_role("job_seeker"))])


def _get_plan(db: Session, user: User, plan_id: int) -> StudyPlan:
    plan = db.query(StudyPlan).filter(StudyPlan.id == plan_id, StudyPlan.user_id == user.id).first()
    if plan is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Study plan not found")
    return plan


@router.post("", response_model=StudyPlanRead, status_code=status.HTTP_201_CREATED)
def create_study_plan(payload: StudyPlanCreate, db: Session = Depends(get_db), user: User = Depends(require_role("job_seeker"))) -> StudyPlan:
    set_transaction_name("skillradar.study_plans.create")
    profile = (
        db.query(ResumeProfile)
        .filter(ResumeProfile.owner_user_id == user.id)
        .order_by(ResumeProfile.created_at.desc(), ResumeProfile.id.desc())
        .first()
    )
    if profile is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Resume profile not found")
    inputs = PlanInputs(
        target_job_ids=payload.target_job_ids or None,
        target_role=payload.target_role,
        weeks=payload.weeks,
        hours_per_week=payload.hours_per_week,
        free_only=payload.free_only,
        use_ai=payload.use_ai,
    )
    llm = get_llm_provider() if inputs.use_ai else None
    fallback = get_fallback_provider() if inputs.use_ai else None
    try:
        with capture_observed_span("study_plan.build", "skillradar.study_plan", {"skillradar.resume_profile_id_hash": stable_hash(profile.id)}):
            title, body, mode = build_study_plan(db, profile, inputs, llm, fallback)
    except JobNotFoundError:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Job not found") from None
    except UnknownRoleError:
        raise HTTPException(status_code=422, detail="Unknown target_role") from None
    plan = StudyPlan(user_id=user.id, title=title, inputs=stored_inputs(inputs), plan=body, mode=mode)
    db.add(plan)
    db.commit()
    db.refresh(plan)
    logger.info(
        "study plan created",
        extra={"ecs": {"event.action": "study_plan.created", "skillradar.plan_hash": stable_hash(plan.id), "skillradar.plan_mode": mode, "skillradar.gap_skills_count": len(body["gap_skills"])}},
    )
    return plan


@router.get("", response_model=list[StudyPlanRead])
def list_study_plans(db: Session = Depends(get_db), user: User = Depends(require_role("job_seeker"))) -> list[StudyPlan]:
    return db.query(StudyPlan).filter(StudyPlan.user_id == user.id).order_by(StudyPlan.created_at.desc(), StudyPlan.id.desc()).all()


@router.get("/{plan_id}", response_model=StudyPlanRead)
def get_study_plan(plan_id: int, db: Session = Depends(get_db), user: User = Depends(require_role("job_seeker"))) -> StudyPlan:
    return _get_plan(db, user, plan_id)


@router.delete("/{plan_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_study_plan(plan_id: int, db: Session = Depends(get_db), user: User = Depends(require_role("job_seeker"))) -> Response:
    plan = _get_plan(db, user, plan_id)
    db.delete(plan)
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)
