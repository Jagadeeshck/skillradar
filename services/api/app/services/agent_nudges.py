"""Agent nudges (plan D9): rules only, in-app plus push, deduplicated by key. Reads applications and never writes
`job_applications`. Each kind is sent at most once per user per local day and only for users whose agent is enabled
and not paused; a kind switched off in notification settings is skipped.
"""
from __future__ import annotations
import logging
from datetime import UTC, datetime, timedelta
from typing import Any
from sqlalchemy.orm import Session, joinedload
from app.models import AgentPreferences, InterviewPrep, Job, JobApplication, Notification, ResumeProfile, User
from app.services.agent_shortlist import local_day_start
from app.services.apm_observability import stable_hash
from app.services.notify import create_notification, kind_enabled
from app.services.skill_demand import candidate_jobs, compute_skill_demand
logger = logging.getLogger("skillradar.agent")
GAP_CANDIDATES = 10
def _job_label(job: Job) -> str:
    company = job.company.name if job.company is not None else None
    return f"{job.title} at {company}" if company else job.title
def _sent_today(db: Session, user_id: str, kind: str, day_start: datetime) -> bool:
    return db.query(Notification.id).filter(Notification.user_id == user_id, Notification.kind == kind, Notification.created_at >= day_start).first() is not None
def _used_keys(db: Session, user_id: str, kind: str) -> set[str]:
    return {key for (key,) in db.query(Notification.dedupe_key).filter(Notification.user_id == user_id, Notification.kind == kind, Notification.dedupe_key.is_not(None))}
def _followup(db: Session, user: User, prefs: AgentPreferences, now: datetime) -> bool:
    cutoff = now - timedelta(days=max(prefs.followup_days or 7, 1))
    used = _used_keys(db, user.id, "followup")
    rows = (
        db.query(JobApplication).options(joinedload(JobApplication.job).joinedload(Job.company))
        .filter(JobApplication.user_id == user.id, JobApplication.status == "applied", JobApplication.status_updated_at <= cutoff)
        .order_by(JobApplication.status_updated_at, JobApplication.id).all()
    )
    for app in rows:
        key = f"followup:{app.id}"
        if key in used:
            continue
        note = create_notification(
            db, user.id, "followup", f"Follow up on {_job_label(app.job)}",
            f"You applied {max(prefs.followup_days or 7, 1)} or more days ago and the status has not changed. A short, polite follow-up often helps.",
            job_id=app.job_id, link="/applications", dedupe_key=key, now=now,
        )
        if note is not None:
            return True
    return False
def _interview_prep(db: Session, user: User, now: datetime) -> bool:
    used = _used_keys(db, user.id, "interview_prep")
    prepared = {aid for (aid,) in db.query(InterviewPrep.application_id).filter(InterviewPrep.user_id == user.id, InterviewPrep.application_id.is_not(None))}
    rows = (
        db.query(JobApplication).options(joinedload(JobApplication.job).joinedload(Job.company))
        .filter(JobApplication.user_id == user.id, JobApplication.status == "interviewing")
        .order_by(JobApplication.status_updated_at, JobApplication.id).all()
    )
    for app in rows:
        key = f"interview_prep:{app.id}"
        if app.id in prepared or key in used:
            continue
        note = create_notification(
            db, user.id, "interview_prep", f"Prepare for your interview: {_job_label(app.job)}",
            "Generate interview preparation and practise answers for this role.",
            job_id=app.job_id, link=f"/interview?job_id={app.job_id}", dedupe_key=key, now=now,
        )
        if note is not None:
            return True
    return False
def unlock_counts(jobs: list[Job], resume_skills: set[str]) -> dict[str, int]:
    """For each missing core skill: the number of jobs where it is the only core skill the user lacks."""
    counts: dict[str, int] = {}
    for job in jobs:
        core = {row.skill.name for row in job.skills or [] if row.skill is not None and row.is_core}
        missing = {name for name in core if name.lower() not in resume_skills}
        if len(missing) == 1:
            name = next(iter(missing))
            counts[name] = counts.get(name, 0) + 1
    return counts
def _near_miss(db: Session, user: User, now: datetime) -> bool:
    week = now.isocalendar()
    week_tag = f"{week.year}-W{week.week:02d}"
    suffix = f":{week_tag}"
    if any(key.endswith(suffix) for key in _used_keys(db, user.id, "near_miss")):
        return False
    profile = db.query(ResumeProfile).filter(ResumeProfile.owner_user_id == user.id).order_by(ResumeProfile.created_at.desc(), ResumeProfile.id.desc()).first()
    if profile is None:
        return False
    gap = [item["skill"] for item in compute_skill_demand(db, profile)["gap"][:GAP_CANDIDATES]]
    if not gap:
        return False
    counts = unlock_counts(candidate_jobs(db, profile), {str(s).lower() for s in (profile.extracted_skills or [])})
    best = max(((counts.get(skill, 0), -index, skill) for index, skill in enumerate(gap)), default=None)
    if best is None or best[0] <= 0:
        return False
    unlocked, _, skill = best
    note = create_notification(
        db, user.id, "near_miss", f"Learn {skill} to unlock {unlocked} more job{'s' if unlocked != 1 else ''}",
        f"{unlocked} open job{'s' if unlocked != 1 else ''} match your profile except for {skill}.",
        link=f"/study-plans?skill={skill}", dedupe_key=f"near_miss:{skill}:{week_tag}", now=now,
    )
    return note is not None
def run_for_user(db: Session, user: User, prefs: AgentPreferences, now: datetime) -> dict[str, int]:
    day_start = local_day_start(now, prefs.timezone or "Europe/London")
    created = {"followup": 0, "interview_prep": 0, "near_miss": 0}
    checks: dict[str, Any] = {
        "followup": lambda: _followup(db, user, prefs, now),
        "interview_prep": lambda: _interview_prep(db, user, now),
        "near_miss": lambda: _near_miss(db, user, now),
    }
    for kind, check in checks.items():
        if not kind_enabled(db, user.id, kind) or _sent_today(db, user.id, kind, day_start):
            continue
        created[kind] = int(check())
    db.commit()
    return created
def run_scheduled(db: Session, now: datetime | None = None) -> dict[str, int]:
    """Beat entry: every enabled, unpaused user in its own transaction, so one failure never stops the others."""
    now = now or datetime.now(UTC)
    user_ids = [uid for (uid,) in db.query(AgentPreferences.user_id).filter(AgentPreferences.enabled.is_(True), AgentPreferences.paused.is_(False)).order_by(AgentPreferences.id)]
    stats = {"users": 0, "created": 0, "failed": 0}
    for user_id in user_ids:
        try:
            prefs = db.query(AgentPreferences).filter(AgentPreferences.user_id == user_id).first()
            user = db.get(User, user_id)
            if prefs is None or user is None or user.role != "job_seeker":
                continue
            outcome = run_for_user(db, user, prefs, now)
            stats["users"] += 1
            stats["created"] += sum(outcome.values())
        except Exception as exc:  # noqa: BLE001
            db.rollback()
            stats["failed"] += 1
            logger.error("agent nudges failed for user %s: %s", stable_hash(user_id), type(exc).__name__)
    logger.info("agent nudges run", extra={"ecs": {"event.action": "agent_nudges.run", **{f"skillradar.{k}": v for k, v in stats.items()}}})
    return stats
