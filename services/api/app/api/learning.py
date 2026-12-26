"""Learning resource catalog: admin management plus a signed-in read route."""
from __future__ import annotations

import logging

from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Query, Response, status
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.apm import set_transaction_name
from app.core.auth import require_role, require_user
from app.db.session import get_db
from app.models import LearningResource, ResumeProfile, User
from app.schemas.learning import (
    LearningResourceCreate,
    LearningResourceRead,
    LearningResourceUpdate,
    SeedResult,
    SkillDemandResponse,
)
from app.services.apm_observability import stable_hash
from app.services.learning import seed_resources
from app.services.skill_demand import compute_skill_demand

logger = logging.getLogger(__name__)

admin_router = APIRouter(prefix="/admin/learning-resources", tags=["admin"], dependencies=[Depends(require_role("admin"))])
router = APIRouter(tags=["learning"], dependencies=[Depends(require_user)])
skills_router = APIRouter(tags=["skills"], dependencies=[Depends(require_role("job_seeker"))])


def _log(action: str, resource: LearningResource) -> None:
    logger.info(
        "learning resource %s",
        action,
        extra={"ecs": {"event.action": f"learning_resource.{action}", "skillradar.resource_hash": stable_hash(resource.url)}},
    )


def _get(db: Session, resource_id: int) -> LearningResource:
    row = db.get(LearningResource, resource_id)
    if row is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="learning_resource_not_found")
    return row


@admin_router.get("", response_model=list[LearningResourceRead])
def admin_list_resources(skill: str | None = None, db: Session = Depends(get_db)) -> list[LearningResource]:
    query = db.query(LearningResource)
    if skill:
        query = query.filter(LearningResource.skill_name == skill)
    return query.order_by(LearningResource.skill_name, LearningResource.id).all()


@admin_router.post("", response_model=LearningResourceRead, status_code=status.HTTP_201_CREATED)
def create_resource(payload: LearningResourceCreate, db: Session = Depends(get_db)) -> LearningResource:
    row = LearningResource(**payload.model_dump())
    db.add(row)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="learning_resource_exists") from None
    db.refresh(row)
    _log("created", row)
    return row


@admin_router.post("/seed", response_model=SeedResult)
def seed_catalog(db: Session = Depends(get_db)) -> SeedResult:
    created, updated = seed_resources(db)
    logger.info("learning catalog seeded", extra={"ecs": {"event.action": "learning_resource.seeded", "skillradar.created": created, "skillradar.updated": updated}})
    return SeedResult(created=created, updated=updated)


@admin_router.patch("/{resource_id}", response_model=LearningResourceRead)
def update_resource(resource_id: int, payload: LearningResourceUpdate, db: Session = Depends(get_db)) -> LearningResource:
    row = _get(db, resource_id)
    changes = payload.model_dump(exclude_unset=True)
    for key, value in changes.items():
        if value is None and key != "est_hours":
            continue
        setattr(row, key, value)
    if "url" in changes:
        row.link_ok = None
        row.link_checked_at = None
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="learning_resource_exists") from None
    db.refresh(row)
    _log("updated", row)
    return row


@admin_router.delete("/{resource_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_resource(resource_id: int, db: Session = Depends(get_db)) -> Response:
    row = _get(db, resource_id)
    _log("deleted", row)
    db.delete(row)
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get("/learning-resources", response_model=list[LearningResourceRead])
def list_learning_resources(
    skill: str | None = None,
    is_free: bool | None = None,
    type: str | None = Query(default=None, max_length=30),
    level: str | None = Query(default=None, max_length=30),
    language: str | None = Query(default=None, max_length=10),
    db: Session = Depends(get_db),
) -> list[LearningResource]:
    query = db.query(LearningResource).filter(LearningResource.is_active.is_(True))
    if skill:
        query = query.filter(LearningResource.skill_name == skill)
    if is_free is not None:
        query = query.filter(LearningResource.is_free.is_(is_free))
    if type:
        query = query.filter(LearningResource.type == type)
    if level:
        query = query.filter(LearningResource.level == level)
    if language:
        query = query.filter(LearningResource.language == language)
    return query.order_by(LearningResource.skill_name, LearningResource.id).all()


@skills_router.get("/skills/demand", response_model=SkillDemandResponse)
def get_skill_demand(
    top_n: int = Query(default=50, ge=1, le=100),
    region: Literal["uk", "eu", "all"] = "all",
    db: Session = Depends(get_db),
    user: User = Depends(require_role("job_seeker")),
) -> dict:
    set_transaction_name("skillradar.skills.demand")
    profile = (
        db.query(ResumeProfile)
        .filter(ResumeProfile.owner_user_id == user.id)
        .order_by(ResumeProfile.created_at.desc(), ResumeProfile.id.desc())
        .first()
    )
    if profile is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Resume profile not found")
    return compute_skill_demand(db, profile, top_n=top_n, region=region)
