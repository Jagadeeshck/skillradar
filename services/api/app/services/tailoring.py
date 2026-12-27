"""Tailored CV versions: one per user and target job, built from a base CV by reordering skills only."""
from __future__ import annotations

import copy

from sqlalchemy.orm import Session

from app.models import Job, ResumeDocument, ResumeProfile, RewriteSuggestion, User
from app.services.ats import target_from_job
from app.services.rewrite import content_from_profile, order_skills


def tailor_for_job(db: Session, user: User, source: ResumeDocument, job: Job) -> tuple[ResumeDocument, bool]:
    """Create or refresh the user's tailored version for `job`. Returns (document, replaced). Does not commit."""
    content = copy.deepcopy(source.content)
    content["skills"] = order_skills([s for s in content.get("skills") or []], target_from_job(job))
    title = f"Tailored for {job.title}"[:255]
    existing = db.query(ResumeDocument).filter(ResumeDocument.user_id == user.id, ResumeDocument.target_job_id == job.id).first()
    if existing is not None:
        db.query(RewriteSuggestion).filter(RewriteSuggestion.document_id == existing.id).delete(synchronize_session=False)
        existing.content, existing.title, existing.variant, existing.resume_profile_id = content, title, source.variant, source.resume_profile_id
        return existing, True
    document = ResumeDocument(
        user_id=user.id, resume_profile_id=source.resume_profile_id, kind="tailored", target_job_id=job.id, title=title, variant=source.variant, content=content
    )
    db.add(document)
    return document, False


def base_document_for(db: Session, user: User) -> ResumeDocument | None:
    """The user's newest base CV, created from their latest resume profile when none exists yet. None without a profile."""
    document = (
        db.query(ResumeDocument)
        .filter(ResumeDocument.user_id == user.id, ResumeDocument.kind == "base")
        .order_by(ResumeDocument.created_at.desc(), ResumeDocument.id.desc())
        .first()
    )
    if document is not None:
        return document
    profile = (
        db.query(ResumeProfile)
        .filter(ResumeProfile.owner_user_id == user.id)
        .order_by(ResumeProfile.created_at.desc(), ResumeProfile.id.desc())
        .first()
    )
    if profile is None:
        return None
    document = ResumeDocument(user_id=user.id, resume_profile_id=profile.id, kind="base", title="Base CV", variant="en-GB", content=content_from_profile(profile))
    db.add(document)
    db.flush()
    return document
