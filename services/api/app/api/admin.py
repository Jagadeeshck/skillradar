from __future__ import annotations

import logging

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.core.auth import require_role
from app.db.session import get_db
from app.models import User
from app.schemas import RoleUpdate, UserRead
from app.schemas.job_feedback import FeedbackExport
from app.services.job_feedback import feedback_aggregate
from app.services.apm_observability import stable_hash

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/admin", tags=["admin"], dependencies=[Depends(require_role("admin"))])


@router.post("/users/{user_id}/role", response_model=UserRead)
def set_user_role(
    user_id: str,
    payload: RoleUpdate,
    admin: User = Depends(require_role("admin")),
    db: Session = Depends(get_db),
) -> User:
    if user_id == admin.id:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="cannot_change_own_role")
    target = db.get(User, user_id)
    if target is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="user_not_found")
    target.role = payload.role
    db.commit()
    db.refresh(target)
    logger.info(
        "user role changed",
        extra={"ecs": {"event.action": "admin.role_change", "skillradar.target_hash": stable_hash(user_id), "skillradar.role": payload.role, "skillradar.admin_hash": stable_hash(admin.id)}},
    )
    return target
@router.get("/matching/feedback-export", response_model=FeedbackExport)
def matching_feedback_export(db: Session = Depends(get_db)) -> dict:
    """Aggregated job-fit votes for offline tuning: no user ids, emails or job text, cells under three users suppressed."""
    return feedback_aggregate(db)
