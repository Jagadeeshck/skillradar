from __future__ import annotations

import logging
from datetime import UTC, datetime, timedelta

from sqlalchemy import func
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, joinedload

from app.models import Job, JobAlert, JobSkill, Notification, ResumeProfile, Skill
from app.schemas.job_seeker import AlertCriteria
from app.services.apm_observability import capture_observed_span, stable_hash
from app.services.matching import explain_match, get_embedder

logger = logging.getLogger(__name__)

MAX_NOTIFICATIONS_PER_ALERT_RUN = 50


def _matching_jobs(db: Session, criteria: AlertCriteria, since: datetime | None):  # type: ignore[no-untyped-def]
    query = db.query(Job).options(joinedload(Job.company), joinedload(Job.skills).joinedload(JobSkill.skill)).filter(Job.status.ilike("open"))
    if since is not None:
        query = query.filter(Job.created_at > since)
    if criteria.keyword:
        query = query.filter(Job.title.icontains(criteria.keyword, autoescape=True) | Job.description.icontains(criteria.keyword, autoescape=True))
    for skill_name in criteria.skills or []:
        query = query.filter(Job.skills.any(JobSkill.skill.has(func.lower(Skill.name) == skill_name.lower())))
    if criteria.role_family:
        query = query.filter(func.lower(Job.role_family) == criteria.role_family.lower())
    if criteria.remote_policy:
        query = query.filter(func.lower(Job.remote_policy) == criteria.remote_policy.lower())
    if criteria.country:
        query = query.filter(func.lower(Job.country) == criteria.country.lower())
    if criteria.city:
        query = query.filter(func.lower(Job.city) == criteria.city.lower())
    if criteria.min_skillradar_score is not None:
        query = query.filter(Job.skillradar_score >= criteria.min_skillradar_score)
    return query.order_by(Job.created_at.asc(), Job.id.asc())


def evaluate_alerts(db: Session, user_id: str | None = None, now: datetime | None = None) -> int:
    """Create deduplicated notifications for open jobs newer than each alert's last check."""
    try:
        return _evaluate_alerts(db, user_id, now)
    except IntegrityError:
        # A concurrent run inserted the same (user, alert, job) notification. Retry once; the
        # rollback drops this batch and the next pass sees the other run's rows as existing.
        db.rollback()
        logger.warning("job alerts evaluation hit a concurrent insert; retrying once")
        return _evaluate_alerts(db, user_id, now)
def _evaluate_alerts(db: Session, user_id: str | None, now: datetime | None) -> int:
    now = now or datetime.now(UTC)
    query = db.query(JobAlert).filter(JobAlert.is_active.is_(True))
    if user_id is not None:
        query = query.filter(JobAlert.user_id == user_id)
    alerts = query.order_by(JobAlert.id).all()

    embedder = None
    embedder_loaded = False
    resumes: dict[str, ResumeProfile | None] = {}
    created = 0
    with capture_observed_span("job_alerts.evaluate", "skillradar.alerts", {"skillradar.alerts_count": len(alerts)}):
        for alert in alerts:
            criteria = AlertCriteria.model_validate(alert.criteria or {})
            since = alert.last_checked_at or alert.created_at
            jobs = _matching_jobs(db, criteria, since).all()

            if criteria.min_match_score is not None:
                if alert.user_id not in resumes:
                    resumes[alert.user_id] = (
                        db.query(ResumeProfile)
                        .filter(ResumeProfile.owner_user_id == alert.user_id)
                        .order_by(ResumeProfile.created_at.desc(), ResumeProfile.id.desc())
                        .first()
                    )
                resume = resumes[alert.user_id]
                if resume is None:
                    continue
                if not embedder_loaded:
                    embedder, embedder_loaded = get_embedder(), True
                jobs = [
                    job
                    for job in jobs
                    if explain_match(job, resume.extracted_skills or [], resume.target_roles or [], resume.seniority, embedder)["score"]
                    >= criteria.min_match_score
                ]

            existing = {
                job_id
                for (job_id,) in db.query(Notification.job_id).filter(Notification.alert_id == alert.id, Notification.user_id == alert.user_id)
            }
            alert_created = 0
            capped = False
            last_notified: Job | None = None
            for job in jobs:
                if job.id in existing:
                    continue
                if alert_created >= MAX_NOTIFICATIONS_PER_ALERT_RUN:
                    capped = True
                    break
                company = job.company.name if job.company else None
                db.add(
                    Notification(
                        user_id=alert.user_id,
                        kind="job_alert_match",
                        title=f"New job match: {job.title}"[:255],
                        body=f"{job.title} at {company}" if company else job.title,
                        job_id=job.id,
                        alert_id=alert.id,
                    )
                )
                alert_created += 1
                last_notified = job
            if capped and last_notified is not None:
                # Resume from the last notified job so the remaining matches notify on the next run.
                # Already-notified jobs are skipped through the `existing` set.
                alert.last_checked_at = last_notified.created_at - timedelta(microseconds=1)
            else:
                alert.last_checked_at = now
            created += alert_created
        db.commit()
    logger.info("job alerts evaluated: alerts=%d created=%d user=%s", len(alerts), created, stable_hash(user_id) if user_id else "all")
    return created
