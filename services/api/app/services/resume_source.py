"""The caller's CV content used as the source of truth for letters and interview preparation."""
from __future__ import annotations
from typing import Any
from sqlalchemy.orm import Session
from app.models import ResumeDocument, ResumeProfile, User
from app.services.rewrite import content_from_profile
from app.services.resume_library import get_active_resume
def load_source_content(db: Session, user: User) -> tuple[dict[str, Any], str] | None:
    """Return (content, variant) from the base CV of the active resume, else from the active resume itself, else None."""
    profile = get_active_resume(db, user.id)
    if profile is None:
        return None
    document = (
        db.query(ResumeDocument)
        .filter(ResumeDocument.user_id == user.id, ResumeDocument.kind == "base", ResumeDocument.resume_profile_id == profile.id)
        .order_by(ResumeDocument.created_at.desc(), ResumeDocument.id.desc())
        .first()
    )
    if document is not None:
        return document.content or {}, document.variant
    return content_from_profile(profile), "en-GB"
