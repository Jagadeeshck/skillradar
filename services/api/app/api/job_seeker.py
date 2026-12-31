"""Job-seeker routes: explainable match, application tracker, job alerts, notifications."""

from __future__ import annotations

from datetime import UTC, datetime

from fastapi import APIRouter, Depends, HTTPException, Query, Response, status
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, joinedload

from app.api.routes import _get_job_or_404
from app.core.auth import require_role
from app.core.apm import set_transaction_name
from app.db.session import get_db
from app.models import ApplicationEvent, Job, JobAlert, JobApplication, Notification, ResumeProfile, User
from app.schemas import (
    AlertRunResponse,
    ApplicationCreate,
    ApplicationDetail,
    ApplicationRead,
    ApplicationUpdate,
    JobAlertCreate,
    JobAlertRead,
    JobAlertUpdate,
    JobMatchResponse,
    MarkAllReadResponse,
    NotificationRead,
    UnreadCountResponse,
)
from app.services.apm_observability import capture_observed_span, stable_hash
from app.services.job_alerts import evaluate_alerts
from app.services.matching import build_action_plan, explain_match, get_embedder

_seeker = [Depends(require_role("job_seeker"))]
MAX_ALERTS_PER_USER = 10

match_router = APIRouter(tags=["matching"], dependencies=_seeker)
applications_router = APIRouter(prefix="/applications", tags=["applications"], dependencies=_seeker)
alerts_router = APIRouter(prefix="/job-alerts", tags=["job-alerts"], dependencies=_seeker)
notifications_router = APIRouter(prefix="/notifications", tags=["notifications"], dependencies=_seeker)


def _utcnow() -> datetime:
    return datetime.now(UTC)


# ---------------------------------------------------------------- matching
@match_router.get("/jobs/{job_id}/match", response_model=JobMatchResponse)
def get_job_match(
    job_id: int,
    resume_profile_id: int | None = None,
    db: Session = Depends(get_db),
    user: User = Depends(require_role("job_seeker")),
) -> dict:
    set_transaction_name("skillradar.jobs.match")
    if resume_profile_id is None:
        profile = (
            db.query(ResumeProfile)
            .filter(ResumeProfile.owner_user_id == user.id)
            .order_by(ResumeProfile.created_at.desc(), ResumeProfile.id.desc())
            .first()
        )
    else:
        profile = db.get(ResumeProfile, resume_profile_id)
        if profile is not None and profile.owner_user_id != user.id:
            profile = None
    if profile is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Resume profile not found")
    job = _get_job_or_404(db, job_id)
    with capture_observed_span("match.explain", "skillradar.match", {"skillradar.job_id_hash": stable_hash(job.id), "skillradar.resume_profile_id_hash": stable_hash(profile.id)}):
        explanation = explain_match(job, profile.extracted_skills or [], profile.target_roles or [], profile.seniority, get_embedder())
    action_plan, other_actions = build_action_plan(explanation)
    return {
        "job_id": job.id,
        "resume_profile_id": profile.id,
        **{k: explanation[k] for k in ("score", "mode", "low_confidence", "components", "skills", "matched_count", "missing_count", "summary")},
        "action_plan": action_plan,
        "other_actions": other_actions,
    }


# ------------------------------------------------------------ applications
def _application_query(db: Session, user: User):  # type: ignore[no-untyped-def]
    return (
        db.query(JobApplication)
        .options(joinedload(JobApplication.job).joinedload(Job.company), joinedload(JobApplication.events))
        .filter(JobApplication.user_id == user.id)
    )


def _get_application(db: Session, user: User, application_id: int) -> JobApplication:
    application = _application_query(db, user).filter(JobApplication.id == application_id).first()
    if application is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Application not found")
    return application


def _application_read(application: JobApplication, detail: bool = False) -> ApplicationRead | ApplicationDetail:
    job = application.job
    data = {
        "id": application.id,
        "job_id": application.job_id,
        "status": application.status,
        "notes": application.notes,
        "applied_at": application.applied_at,
        "status_updated_at": application.status_updated_at,
        "created_at": application.created_at,
        "updated_at": application.updated_at,
        "job": {
            "id": job.id,
            "title": job.title,
            "company_name": job.company.name if job.company else None,
            "city": job.city,
            "country": job.country,
            "remote_policy": job.remote_policy,
            "apply_url": job.apply_url,
            "status": job.status,
            "closed_at": job.closed_at,
            "closed_reason": job.closed_reason,
        },
    }
    if detail:
        return ApplicationDetail.model_validate({**data, "events": application.events})
    return ApplicationRead.model_validate(data)


def _change_status(application: JobApplication, new_status: str, now: datetime) -> None:
    application.events.append(ApplicationEvent(from_status=application.status, to_status=new_status))
    application.status = new_status
    application.status_updated_at = now
    if new_status == "applied" and application.applied_at is None:
        application.applied_at = now


@applications_router.post("", response_model=ApplicationRead, status_code=status.HTTP_201_CREATED)
def create_application(
    payload: ApplicationCreate,
    response: Response,
    db: Session = Depends(get_db),
    user: User = Depends(require_role("job_seeker")),
) -> ApplicationRead:
    set_transaction_name("skillradar.applications.create")
    _get_job_or_404(db, payload.job_id)
    existing = _application_query(db, user).filter(JobApplication.job_id == payload.job_id).first()
    if existing is not None:
        response.status_code = status.HTTP_200_OK
        return _application_read(existing)  # type: ignore[return-value]
    now = _utcnow()
    application = JobApplication(user_id=user.id, job_id=payload.job_id, status=payload.status, notes=payload.notes, status_updated_at=now)
    if payload.status == "applied":
        application.applied_at = now
    application.events.append(ApplicationEvent(from_status=None, to_status=payload.status))
    db.add(application)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        existing = _application_query(db, user).filter(JobApplication.job_id == payload.job_id).first()
        if existing is None:
            raise
        response.status_code = status.HTTP_200_OK
        return _application_read(existing)  # type: ignore[return-value]
    return _application_read(_get_application(db, user, application.id))  # type: ignore[return-value]


@applications_router.get("", response_model=list[ApplicationRead])
def list_applications(
    status_filter: str | None = Query(default=None, alias="status", pattern="^(saved|applied|interviewing|offer|rejected)$"),
    db: Session = Depends(get_db),
    user: User = Depends(require_role("job_seeker")),
) -> list[ApplicationRead]:
    query = _application_query(db, user)
    if status_filter:
        query = query.filter(JobApplication.status == status_filter)
    rows = query.order_by(JobApplication.updated_at.desc(), JobApplication.id.desc()).all()
    return [_application_read(row) for row in rows]  # type: ignore[misc]


@applications_router.get("/{application_id}", response_model=ApplicationDetail)
def get_application(application_id: int, db: Session = Depends(get_db), user: User = Depends(require_role("job_seeker"))) -> ApplicationDetail:
    return _application_read(_get_application(db, user, application_id), detail=True)  # type: ignore[return-value]


@applications_router.patch("/{application_id}", response_model=ApplicationDetail)
def update_application(
    application_id: int,
    payload: ApplicationUpdate,
    db: Session = Depends(get_db),
    user: User = Depends(require_role("job_seeker")),
) -> ApplicationDetail:
    set_transaction_name("skillradar.applications.update")
    application = _get_application(db, user, application_id)
    if "notes" in payload.model_fields_set:
        application.notes = payload.notes
    if payload.status is not None and payload.status != application.status:
        _change_status(application, payload.status, _utcnow())
    db.commit()
    return _application_read(_get_application(db, user, application_id), detail=True)  # type: ignore[return-value]


@applications_router.delete("/{application_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_application(application_id: int, db: Session = Depends(get_db), user: User = Depends(require_role("job_seeker"))) -> Response:
    application = _get_application(db, user, application_id)
    db.delete(application)
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


# ------------------------------------------------------------------ alerts
def _get_alert(db: Session, user: User, alert_id: int) -> JobAlert:
    alert = db.query(JobAlert).filter(JobAlert.id == alert_id, JobAlert.user_id == user.id).first()
    if alert is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Alert not found")
    return alert


@alerts_router.post("", response_model=JobAlertRead, status_code=status.HTTP_201_CREATED)
def create_alert(payload: JobAlertCreate, db: Session = Depends(get_db), user: User = Depends(require_role("job_seeker"))) -> JobAlert:
    set_transaction_name("skillradar.alerts.create")
    count = db.query(JobAlert).filter(JobAlert.user_id == user.id).count()
    if count >= MAX_ALERTS_PER_USER:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="alert_limit_reached")
    now = _utcnow()
    alert = JobAlert(
        user_id=user.id,
        name=payload.name,
        criteria=payload.criteria.model_dump(exclude_none=True),
        is_active=payload.is_active,
        created_at=now,
        updated_at=now,
        last_checked_at=now,
    )
    db.add(alert)
    db.commit()
    db.refresh(alert)
    return alert


@alerts_router.get("", response_model=list[JobAlertRead])
def list_alerts(db: Session = Depends(get_db), user: User = Depends(require_role("job_seeker"))) -> list[JobAlert]:
    return db.query(JobAlert).filter(JobAlert.user_id == user.id).order_by(JobAlert.id).all()


@alerts_router.post("/run", response_model=AlertRunResponse)
def run_alerts_now(db: Session = Depends(get_db), user: User = Depends(require_role("job_seeker"))) -> AlertRunResponse:
    set_transaction_name("skillradar.alerts.run")
    return AlertRunResponse(created=evaluate_alerts(db, user_id=user.id))


@alerts_router.patch("/{alert_id}", response_model=JobAlertRead)
def update_alert(alert_id: int, payload: JobAlertUpdate, db: Session = Depends(get_db), user: User = Depends(require_role("job_seeker"))) -> JobAlert:
    alert = _get_alert(db, user, alert_id)
    if payload.name is not None:
        alert.name = payload.name
    if payload.criteria is not None:
        alert.criteria = payload.criteria.model_dump(exclude_none=True)
    if payload.is_active is not None:
        alert.is_active = payload.is_active
    alert.updated_at = _utcnow()
    db.commit()
    db.refresh(alert)
    return alert


@alerts_router.delete("/{alert_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_alert(alert_id: int, db: Session = Depends(get_db), user: User = Depends(require_role("job_seeker"))) -> Response:
    alert = _get_alert(db, user, alert_id)
    db.delete(alert)
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


# ----------------------------------------------------------- notifications
@notifications_router.get("", response_model=list[NotificationRead])
def list_notifications(
    unread_only: bool = False,
    limit: int = Query(default=50, ge=1, le=200),
    db: Session = Depends(get_db),
    user: User = Depends(require_role("job_seeker")),
) -> list[Notification]:
    query = db.query(Notification).filter(Notification.user_id == user.id)
    if unread_only:
        query = query.filter(Notification.read_at.is_(None))
    return query.order_by(Notification.created_at.desc(), Notification.id.desc()).limit(limit).all()


@notifications_router.get("/unread-count", response_model=UnreadCountResponse)
def unread_count(db: Session = Depends(get_db), user: User = Depends(require_role("job_seeker"))) -> UnreadCountResponse:
    count = db.query(Notification).filter(Notification.user_id == user.id, Notification.read_at.is_(None)).count()
    return UnreadCountResponse(count=count)


@notifications_router.post("/read-all", response_model=MarkAllReadResponse)
def mark_all_read(db: Session = Depends(get_db), user: User = Depends(require_role("job_seeker"))) -> MarkAllReadResponse:
    updated = (
        db.query(Notification)
        .filter(Notification.user_id == user.id, Notification.read_at.is_(None))
        .update({Notification.read_at: _utcnow()}, synchronize_session=False)
    )
    db.commit()
    return MarkAllReadResponse(updated=updated)


@notifications_router.post("/{notification_id}/read", response_model=NotificationRead)
def mark_read(notification_id: int, db: Session = Depends(get_db), user: User = Depends(require_role("job_seeker"))) -> Notification:
    notification = db.query(Notification).filter(Notification.id == notification_id, Notification.user_id == user.id).first()
    if notification is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Notification not found")
    if notification.read_at is None:
        notification.read_at = _utcnow()
        db.commit()
        db.refresh(notification)
    return notification
