"""Dashboard counts and outcome statistics for the caller (plan D12). Reads only; never writes."""
from __future__ import annotations

from collections import defaultdict
from datetime import datetime
from typing import Any

from sqlalchemy import func
from sqlalchemy.orm import Session, joinedload

from app.core.config import settings
from app.models import AgentPreferences, AgentShortlistItem, Job, JobApplication, User
from app.services.agent_shortlist import local_now, manual_runs_today

PIPELINE_STATUSES = ("saved", "applied", "interviewing", "offer", "rejected")
ITEM_STATUSES = ("pending", "approved", "dismissed", "applied", "expired")
RESPONSE_STATUSES = frozenset({"interviewing", "offer", "rejected"})
INTERVIEW_STATUSES = frozenset({"interviewing", "offer"})
DEFAULT_TIMEZONE = "Europe/London"


def dashboard(db: Session, user: User, now: datetime) -> dict[str, Any]:
    prefs = db.query(AgentPreferences).filter(AgentPreferences.user_id == user.id).first()
    tz = prefs.timezone if prefs else DEFAULT_TIMEZONE
    today = local_now(now, tz).date()
    queue = dict.fromkeys(ITEM_STATUSES, 0)
    for state, count in db.query(AgentShortlistItem.status, func.count()).filter(AgentShortlistItem.user_id == user.id).group_by(AgentShortlistItem.status):
        queue[state] = count
    pipeline = dict.fromkeys(PIPELINE_STATUSES, 0)
    for state, count in db.query(JobApplication.status, func.count()).filter(JobApplication.user_id == user.id).group_by(JobApplication.status):
        pipeline[state] = count
    shortlisted_today = db.query(AgentShortlistItem).filter(AgentShortlistItem.user_id == user.id, AgentShortlistItem.run_date == today).count()
    return {
        "enabled": bool(prefs and prefs.enabled),
        "paused": bool(prefs and prefs.paused),
        "last_shortlist_on": prefs.last_shortlist_on if prefs else None,
        "today": today,
        "shortlisted_today": shortlisted_today,
        "queue": queue,
        "pipeline": pipeline,
        "manual_runs_left": max(0, settings.agent_max_manual_runs_per_day - manual_runs_today(db, user.id, tz, now)),
    }


def _group(name: str, apps: list[JobApplication]) -> dict[str, Any]:
    applied = len(apps)
    responded = interviews = 0
    for app in apps:
        reached = {event.to_status for event in app.events}
        responded += bool(reached & RESPONSE_STATUSES)
        interviews += bool(reached & INTERVIEW_STATUSES)
    enough = applied >= settings.min_salary_sample
    return {
        "group": name,
        "applied": applied,
        "responded": responded,
        "interviews": interviews,
        "response_rate": round(responded / applied, 3) if enough else None,
        "interview_rate": round(interviews / applied, 3) if enough else None,
        "status": "ok" if enough else "insufficient_data",
    }


def outcomes(db: Session, user: User) -> dict[str, Any]:
    """Applications the user has applied to (applied_at is set), grouped by role family and by job source."""
    apps = (
        db.query(JobApplication)
        .options(joinedload(JobApplication.job), joinedload(JobApplication.events))
        .filter(JobApplication.user_id == user.id, JobApplication.applied_at.is_not(None))
        .all()
    )
    by_role: dict[str, list[JobApplication]] = defaultdict(list)
    by_source: dict[str, list[JobApplication]] = defaultdict(list)
    for app in apps:
        job: Job = app.job
        by_role[job.role_family or "Unclassified"].append(app)
        by_source[job.source or "unknown"].append(app)

    def groups(mapping: dict[str, list[JobApplication]]) -> list[dict[str, Any]]:
        return sorted((_group(name, rows) for name, rows in mapping.items()), key=lambda g: (-g["applied"], g["group"]))

    return {"min_sample": settings.min_salary_sample, "by_role_family": groups(by_role), "by_source": groups(by_source)}
