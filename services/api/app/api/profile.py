"""Generated job-seeker profile. Computed per request from the caller's own rows."""
from __future__ import annotations
import time
from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session
from app.api.job_search import JobSearchIndexer, get_search_embedder
from app.core.apm import set_transaction_name
from app.core.auth import require_role
from app.db.session import get_db
from app.models import ResumeProfile, User
from app.schemas.profile import ProfileOverview
from app.services import profile_overview as overview
router = APIRouter(prefix="/profile", tags=["profile"])
@router.get("/overview", response_model=ProfileOverview)
def profile_overview(
    refresh: bool = Query(default=False, description="Skip the 60-second cache"),
    db: Session = Depends(get_db),
    user: User = Depends(require_role("job_seeker")),
) -> dict:
    set_transaction_name("skillradar.profile.overview")
    resume_id = (
        db.query(ResumeProfile.id)
        .filter(ResumeProfile.owner_user_id == user.id)
        .order_by(ResumeProfile.created_at.desc(), ResumeProfile.id.desc())
        .limit(1)
        .scalar()
    )
    now = time.monotonic()
    if not refresh and (hit := overview.cached(user.id, resume_id, now)) is not None:
        return hit
    result = overview.build_profile_overview(db, user, JobSearchIndexer(), get_search_embedder())
    overview.store(user.id, resume_id, now, result)
    return result
