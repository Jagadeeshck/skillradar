"""The caller's CV content used as the source of truth for letters and interview preparation."""
from __future__ import annotations
from typing import Any
from sqlalchemy.orm import Session
from app.models import ResumeDocument, ResumeProfile, User
from app.services.rewrite import content_from_profile
from app.services.resume_library import get_active_resume

# Sections a user edits by hand. Skills and contact links also follow the parsed resume, so they do not count as edits.
EDITED_SECTIONS = ("summary", "experience", "education")


def base_is_stale(document: ResumeDocument, profile: ResumeProfile, fresh: dict[str, Any]) -> bool:
    """True when the resume was re-parsed after the base CV was saved and the base CV still has the parsed text, not user edits."""
    stamp = document.updated_at or document.created_at
    if stamp is None or profile.updated_at is None or stamp >= profile.updated_at:
        return False
    saved = document.content or {}
    return all(saved.get(section) == fresh.get(section) for section in EDITED_SECTIONS)


def load_source_content(db: Session, user: User) -> tuple[dict[str, Any], str] | None:
    """Return (content, variant) from the base CV of the active resume, else from the active resume itself, else None.

    A base CV the user edited keeps priority. One that only mirrors an older parse of the resume is replaced by the
    content parsed from the active resume now.
    """
    profile = get_active_resume(db, user.id)
    if profile is None:
        return None
    fresh = content_from_profile(profile)
    document = (
        db.query(ResumeDocument)
        .filter(ResumeDocument.user_id == user.id, ResumeDocument.kind == "base", ResumeDocument.resume_profile_id == profile.id)
        .order_by(ResumeDocument.created_at.desc(), ResumeDocument.id.desc())
        .first()
    )
    if document is not None and not base_is_stale(document, profile, fresh):
        return document.content or {}, document.variant
    return fresh, document.variant if document is not None else "en-GB"
