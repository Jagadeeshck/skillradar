"""One entry point for creating in-app notifications (the source of truth) and queueing their push messages.
Dedupe: a notification with a `dedupe_key` is created at most once per user. Settings: a kind switched off in the
user's notification settings creates nothing; with in-app switched off the row is stored already read (so push
still has its source) and is not counted as unread.
"""
from __future__ import annotations
from datetime import UTC, datetime
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session
from app.models import Notification, NotificationSettings
from app.services import push
# Kinds a user can switch off in notification settings.
SWITCHABLE_KINDS = ("agent_shortlist_ready", "followup", "interview_prep", "near_miss", "job_alert_match")
def get_settings(db: Session, user_id: str) -> NotificationSettings | None:
    return db.query(NotificationSettings).filter(NotificationSettings.user_id == user_id).first()
def kind_enabled(db: Session, user_id: str, kind: str) -> bool:
    row = get_settings(db, user_id)
    return row is None or (row.kinds or {}).get(kind, True) is not False
def create_notification(
    db: Session,
    user_id: str,
    kind: str,
    title: str,
    body: str | None = None,
    job_id: int | None = None,
    link: str | None = None,
    dedupe_key: str | None = None,
    now: datetime | None = None,
) -> Notification | None:
    """Create the notification and queue push messages. Returns None when deduped or switched off. The caller commits."""
    row = get_settings(db, user_id)
    if row is not None and (row.kinds or {}).get(kind, True) is False:
        return None
    if dedupe_key is not None and db.query(Notification.id).filter(Notification.user_id == user_id, Notification.dedupe_key == dedupe_key).first():
        return None
    now = now or datetime.now(UTC)
    note = Notification(
        user_id=user_id, kind=kind, title=title[:255], body=body, job_id=job_id,
        link=link[:255] if link else None, dedupe_key=dedupe_key, created_at=now,
        read_at=now if row is not None and row.in_app_enabled is False else None,
    )
    try:
        with db.begin_nested():
            db.add(note)
            db.flush()
    except IntegrityError:  # a concurrent run created the same dedupe key first
        return None
    push.enqueue_push(db, note, now)
    return note
