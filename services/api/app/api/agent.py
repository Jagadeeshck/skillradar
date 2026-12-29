"""SkillRadar Agent routes (job seekers only): settings, daily shortlist, approval queue, dashboard and statistics.

Every query is filtered by the caller's user id, so another user's item is a 404. There is no route that submits an
application to an employer (plan D1) and no field for third-party credentials: the user submits on the employer's page.
Logs carry hashed ids, counts and error classes only.
"""
from __future__ import annotations

import logging
from datetime import UTC, datetime
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from app.core.apm import set_transaction_name
from app.core.auth import require_role
from app.core.config import settings
from app.db.session import get_db
from app.models import AgentActivity, AgentPreferences, User
from app.schemas import (
    AgentActivityRead,
    AgentDashboard,
    AgentDismiss,
    AgentItemRead,
    AgentOutcomes,
    AgentPackPatch,
    AgentPackUpdated,
    AgentPreferencesPatch,
    AgentPreferencesRead,
    AgentPreferencesWrite,
    AgentRegenerate,
    AgentRunResponse,
    ItemStatus,
)
from app.services import agent_queue, agent_stats, profile_overview
from app.services.agent_shortlist import add_activity, get_or_create_preferences, manual_runs_today, run_for_user
from app.services.apm_observability import stable_hash

logger = logging.getLogger("skillradar.agent")
router = APIRouter(prefix="/agent", tags=["agent"], dependencies=[Depends(require_role("job_seeker"))])
_seeker = Depends(require_role("job_seeker"))


def _now() -> datetime:
    return datetime.now(UTC)


def _read_prefs(prefs: AgentPreferences) -> AgentPreferencesRead:
    return AgentPreferencesRead.model_validate(prefs)


def _record_pause_change(db: Session, user: User, was_paused: bool, prefs: AgentPreferences) -> None:
    if prefs.paused != was_paused:
        add_activity(db, user.id, "agent_paused" if prefs.paused else "agent_resumed")


# ------------------------------------------------------------ preferences
@router.get("/preferences", response_model=AgentPreferencesRead)
def get_preferences(db: Session = Depends(get_db), user: User = _seeker) -> AgentPreferencesRead:
    prefs = get_or_create_preferences(db, user.id)
    db.commit()
    return _read_prefs(prefs)


@router.put("/preferences", response_model=AgentPreferencesRead)
def put_preferences(payload: AgentPreferencesWrite, db: Session = Depends(get_db), user: User = _seeker) -> AgentPreferencesRead:
    set_transaction_name("skillradar.agent.preferences.put")
    prefs = get_or_create_preferences(db, user.id)
    was_paused = prefs.paused
    for name, value in payload.model_dump().items():
        setattr(prefs, name, value)
    _record_pause_change(db, user, was_paused, prefs)
    db.commit()
    profile_overview.invalidate(user.id)
    db.refresh(prefs)
    return _read_prefs(prefs)


@router.patch("/preferences", response_model=AgentPreferencesRead)
def patch_preferences(payload: AgentPreferencesPatch, db: Session = Depends(get_db), user: User = _seeker) -> AgentPreferencesRead:
    set_transaction_name("skillradar.agent.preferences.patch")
    prefs = get_or_create_preferences(db, user.id)
    was_paused = prefs.paused
    data = payload.model_dump(exclude_unset=True)
    for name, value in data.items():
        setattr(prefs, name, value)
    _record_pause_change(db, user, was_paused, prefs)
    db.commit()
    profile_overview.invalidate(user.id)
    db.refresh(prefs)
    return _read_prefs(prefs)


# -------------------------------------------------------------- shortlist
@router.post("/shortlist/run", response_model=AgentRunResponse)
def run_shortlist(db: Session = Depends(get_db), user: User = _seeker) -> AgentRunResponse:
    set_transaction_name("skillradar.agent.shortlist.run")
    prefs = get_or_create_preferences(db, user.id)
    if prefs.paused:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="agent_paused")
    now = _now()
    used = manual_runs_today(db, user.id, prefs.timezone, now)
    if used >= settings.agent_max_manual_runs_per_day:
        raise HTTPException(status_code=status.HTTP_429_TOO_MANY_REQUESTS, detail="manual_run_limit_reached")
    result = run_for_user(db, user, now, manual=True)
    return AgentRunResponse(
        created=result.created,
        skipped_reason=result.skipped_reason,
        run_date=result.run_date,
        manual_runs_left=max(0, settings.agent_max_manual_runs_per_day - used - 1),
    )


# ------------------------------------------------------------------ queue
@router.get("/queue", response_model=list[AgentItemRead])
def get_queue(
    status_filter: ItemStatus | None = Query(default=None, alias="status"), db: Session = Depends(get_db), user: User = _seeker
) -> list[dict[str, Any]]:
    return [agent_queue.item_view(db, user, item) for item in agent_queue.list_items(db, user, status_filter)]


@router.get("/items/{item_id}", response_model=AgentItemRead)
def get_item(item_id: int, db: Session = Depends(get_db), user: User = _seeker) -> dict[str, Any]:
    return agent_queue.item_view(db, user, agent_queue.get_item(db, user, item_id))


@router.patch("/items/{item_id}/pack", response_model=AgentPackUpdated)
def patch_pack(item_id: int, payload: AgentPackPatch, db: Session = Depends(get_db), user: User = _seeker) -> dict[str, Any]:
    set_transaction_name("skillradar.agent.pack.patch")
    item = agent_queue.get_item(db, user, item_id)
    flags = agent_queue.edit_pack(db, user, item, payload)
    db.refresh(item)
    return {**agent_queue.item_view(db, user, item), "flags": flags}


@router.post("/items/{item_id}/regenerate", response_model=AgentItemRead)
def regenerate_pack(item_id: int, payload: AgentRegenerate | None = None, db: Session = Depends(get_db), user: User = _seeker) -> dict[str, Any]:
    set_transaction_name("skillradar.agent.pack.regenerate")
    item = agent_queue.get_item(db, user, item_id)
    agent_queue.regenerate(db, user, item, payload or AgentRegenerate())
    db.refresh(item)
    return agent_queue.item_view(db, user, item)


@router.post("/items/{item_id}/approve", response_model=AgentItemRead)
def approve_item(item_id: int, db: Session = Depends(get_db), user: User = _seeker) -> dict[str, Any]:
    set_transaction_name("skillradar.agent.item.approve")
    item = agent_queue.get_item(db, user, item_id)
    agent_queue.approve(db, user, item)
    db.refresh(item)
    return agent_queue.item_view(db, user, item)


@router.post("/items/{item_id}/dismiss", response_model=AgentItemRead)
def dismiss_item(item_id: int, payload: AgentDismiss, db: Session = Depends(get_db), user: User = _seeker) -> dict[str, Any]:
    set_transaction_name("skillradar.agent.item.dismiss")
    item = agent_queue.get_item(db, user, item_id)
    agent_queue.dismiss(db, user, item, payload)
    db.refresh(item)
    return agent_queue.item_view(db, user, item)


@router.post("/items/{item_id}/mark-applied", response_model=AgentItemRead)
def mark_item_applied(item_id: int, db: Session = Depends(get_db), user: User = _seeker) -> dict[str, Any]:
    set_transaction_name("skillradar.agent.item.mark_applied")
    item = agent_queue.get_item(db, user, item_id)
    agent_queue.mark_applied(db, user, item)
    db.refresh(item)
    return agent_queue.item_view(db, user, item)


# ------------------------------------------------- dashboard and statistics
@router.get("/dashboard", response_model=AgentDashboard)
def get_dashboard(db: Session = Depends(get_db), user: User = _seeker) -> dict[str, Any]:
    return agent_stats.dashboard(db, user, _now())


@router.get("/activity", response_model=list[AgentActivityRead])
def get_activity(limit: int = Query(default=50, ge=1, le=200), db: Session = Depends(get_db), user: User = _seeker) -> list[AgentActivity]:
    return db.query(AgentActivity).filter(AgentActivity.user_id == user.id).order_by(AgentActivity.created_at.desc(), AgentActivity.id.desc()).limit(limit).all()


@router.get("/stats/outcomes", response_model=AgentOutcomes)
def get_outcomes(db: Session = Depends(get_db), user: User = _seeker) -> dict[str, Any]:
    return agent_stats.outcomes(db, user)
