"""The caller's CV content used as the source of truth for letters and interview preparation."""
from __future__ import annotations
from typing import Any
from sqlalchemy.orm import Session
from app.models import ResumeDocument, ResumeProfile, User
from app.services.rewrite import content_from_profile
def load_source_content(db: Session, user: User) -> tuple[dict[str, Any], str] | None:
    """Return (content, variant) from the user's newest base CV, else from the latest resume profile, else None."""
    document = (
        db.query(ResumeDocument)
        .filter(ResumeDocument.user_id == user.id, ResumeDocument.kind == "base")
        .order_by(ResumeDocument.created_at.desc(), ResumeDocument.id.desc())
        .first()
    )
    if document is not None:
        return document.content or {}, document.variant
    profile = (
        db.query(ResumeProfile)
        .filter(ResumeProfile.owner_user_id == user.id)
        .order_by(ResumeProfile.created_at.desc(), ResumeProfile.id.desc())
        .first()
    )
    if profile is None:
        return None
    return content_from_profile(profile), "en-GB"
