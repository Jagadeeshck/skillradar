"""A job seeker's resume library: which resume is primary, and creating, replacing, re-parsing and deleting them.

`get_active_resume` is the one place that decides which resume every feature reads. Everything derived from a resume
(CV versions, rewrite suggestions, stored recommendations, the CV-derived parts of pending agent packs) is removed in
the same transaction when the resume is deleted or its file is replaced. Resume text is PII: nothing here logs it.
"""
from __future__ import annotations
import logging
from datetime import UTC, datetime
from typing import Any

from sqlalchemy.orm import Session

from app.models import AgentApplyPack, AgentShortlistItem, JobRecommendation, ResumeDocument, ResumeProfile, RewriteSuggestion, User
from app.services.apm_observability import stable_hash
from app.services.resume_inspect import FileFacts
from app.services.resume_parser import ResumeAnalysis

logger = logging.getLogger("skillradar.resume_library")

MAX_RESUMES = 5
PACK_STATUSES = ("pending", "approved")


class ResumeLimitError(Exception):
    """The user already holds MAX_RESUMES resumes."""


def _invalidate(user_id: str) -> None:
    from app.services import profile_overview  # imported late: profile_overview reads resumes through this module

    profile_overview.invalidate(user_id)


def _user_id(user: User | str) -> str:
    return user if isinstance(user, str) else user.id


def _ordered(db: Session, user: User | str):  # type: ignore[no-untyped-def]
    return (
        db.query(ResumeProfile)
        .filter(ResumeProfile.owner_user_id == _user_id(user))
        .order_by(ResumeProfile.is_primary.desc(), ResumeProfile.created_at.desc(), ResumeProfile.id.desc())
    )


def get_active_resume(db: Session, user: User | str) -> ResumeProfile | None:
    """The primary resume, else the newest one, else None."""
    return _ordered(db, user).first()


def list_resumes(db: Session, user: User | str) -> list[ResumeProfile]:
    """Every resume of the user, the active one first, then newest first."""
    return _ordered(db, user).all()


def get_owned(db: Session, user: User | str, resume_id: int) -> ResumeProfile | None:
    """The user's own resume, or None for an unknown id or another user's resume."""
    profile = db.get(ResumeProfile, resume_id)
    return profile if profile is not None and profile.owner_user_id == _user_id(user) else None


def file_checks_from_facts(facts: FileFacts | None) -> dict[str, Any] | None:
    """Booleans and counts from the original file. Never text, font names or header text."""
    if facts is None:
        return None
    return {
        "file_type": facts.kind,
        "page_count": facts.pages,
        "has_tables": facts.tables > 0,
        "has_columns": facts.columns > 1,
        "has_images": facts.images > 0,
        "has_text_boxes": facts.text_boxes > 0,
        "has_header_footer": bool(facts.header_footer_text),
        "nonstandard_font_count": len(facts.nonstandard_fonts),
    }


def _apply_analysis(profile: ResumeProfile, analysis: ResumeAnalysis) -> None:
    profile.original_filename = analysis.original_filename
    profile.extracted_text = analysis.extracted_text
    _apply_parsed(profile, analysis)


def _apply_parsed(profile: ResumeProfile, analysis: ResumeAnalysis) -> None:
    profile.summary = analysis.summary
    profile.seniority = analysis.seniority
    profile.target_roles = analysis.target_roles
    profile.extracted_skills = [skill.name for skill in analysis.extracted_skills]
    profile.years_experience = analysis.years_experience
    profile.education = analysis.education
    profile.titles = analysis.titles
    profile.parser = analysis.parser
    profile.updated_at = datetime.now(UTC)


def _log(action: str, user: User | str, profile: ResumeProfile | None = None, **fields: Any) -> None:
    extra: dict[str, Any] = {"event.action": action, "skillradar.user_hash": stable_hash(_user_id(user)), **fields}
    if profile is not None:
        extra["skillradar.resume_profile_id_hash"] = stable_hash(profile.id)
    logger.info("resume library", extra={"ecs": extra})


def create_from_upload(db: Session, user: User, analysis: ResumeAnalysis, file_checks: dict[str, Any] | None = None) -> ResumeProfile:
    """Store a new resume. It becomes primary only when the user has none. Raises ResumeLimitError at MAX_RESUMES."""
    existing = list_resumes(db, user)
    if len(existing) >= MAX_RESUMES:
        raise ResumeLimitError
    profile = ResumeProfile(owner_user_id=user.id, is_primary=not existing, file_checks=file_checks)
    _apply_analysis(profile, analysis)
    db.add(profile)
    db.commit()
    db.refresh(profile)
    _invalidate(user.id)
    _log("resume.created", user, profile, **{"skillradar.resume_count": len(existing) + 1, "skillradar.is_primary": profile.is_primary})
    return profile


def _rebuild_packs(db: Session, user: User) -> None:
    """Redraft the open agent packs from the active resume. A failure here never undoes the resume change."""
    from app.services.agent_pack import rebuild_open_packs  # local import: agent_pack reads the active resume from this module

    try:
        rebuild_open_packs(db, user)
    except Exception as exc:  # noqa: BLE001
        db.rollback()
        logger.warning("pack rebuild after resume change failed", extra={"ecs": {"event.action": "resume.pack_rebuild_failed", "skillradar.user_hash": stable_hash(user.id), "error.type": type(exc).__name__}})
def set_primary(db: Session, user: User, profile: ResumeProfile) -> ResumeProfile:
    """Make `profile` the one every feature reads."""
    if not profile.is_primary or any(p.is_primary and p.id != profile.id for p in list_resumes(db, user)):
        for other in list_resumes(db, user):
            other.is_primary = other.id == profile.id
        db.commit()
        db.refresh(profile)
        _invalidate(user.id)
        _log("resume.primary_set", user, profile)
        _rebuild_packs(db, user)
    return profile


def rename(db: Session, user: User, profile: ResumeProfile, label: str | None) -> ResumeProfile:
    profile.label = (label or "").strip()[:255] or None
    profile.updated_at = datetime.now(UTC)
    db.commit()
    db.refresh(profile)
    _invalidate(user.id)
    _log("resume.renamed", user, profile)
    return profile


def _clear_pack_parts(db: Session, user: User, document_ids: list[int], *, every_pack: bool) -> int:
    """Empty the CV-derived parts of the user's pending and approved packs. Returns how many packs changed.

    `every_pack` is true when the active resume is affected: every open pack was built from it, including packs
    whose tailored CV was blocked and so hold no document id.
    """
    query = (
        db.query(AgentApplyPack)
        .join(AgentShortlistItem, AgentShortlistItem.id == AgentApplyPack.item_id)
        .filter(AgentApplyPack.user_id == user.id, AgentShortlistItem.status.in_(PACK_STATUSES))
    )
    if not every_pack:
        if not document_ids:
            return 0
        query = query.filter(AgentApplyPack.resume_document_id.in_(document_ids))
    changed = 0
    for pack in query.all():
        blank = {"subject": "", "body": "", "mode": "rules", "guardrail": {"ok": False, "violations": [{"kind": "cv", "value": ""}]}}
        pack.resume_document_id = None
        pack.cover_letter = dict(blank)
        pack.recruiter_email = dict(blank)
        answers = [
            {**answer, "answer": None, "needs_input": True, "guardrail": {"ok": True, "violations": [], "checked": False}, "edited": False}
            for answer in pack.screening_answers or []
        ]
        pack.screening_answers = answers
        pack.guardrail = {
            "ok": False,
            "blocked": ["cv"],
            "needs_input": ["cv", *(f"screening:{a['key']}" for a in answers if "key" in a)],
        }
        pack.mode = "rules"
        pack.edited_at = None
        changed += 1
    return changed


def _drop_derived(db: Session, user: User, profile: ResumeProfile) -> dict[str, int]:
    """Delete what was derived from `profile`. Does not commit."""
    active = get_active_resume(db, user)
    document_ids = [
        row[0]
        for row in db.query(ResumeDocument.id).filter(ResumeDocument.user_id == user.id, ResumeDocument.resume_profile_id == profile.id).all()
    ]
    packs = _clear_pack_parts(db, user, document_ids, every_pack=active is not None and active.id == profile.id)
    suggestions = 0
    if document_ids:
        suggestions = db.query(RewriteSuggestion).filter(RewriteSuggestion.document_id.in_(document_ids)).delete(synchronize_session=False)
        db.query(ResumeDocument).filter(ResumeDocument.id.in_(document_ids)).delete(synchronize_session=False)
    recommendations = db.query(JobRecommendation).filter(JobRecommendation.resume_profile_id == profile.id).delete(synchronize_session=False)
    return {"documents": len(document_ids), "suggestions": suggestions, "recommendations": recommendations, "packs": packs}


def replace(db: Session, user: User, profile: ResumeProfile, analysis: ResumeAnalysis, file_checks: dict[str, Any] | None) -> ResumeProfile:
    """Swap in a new file for the same resume. Keeps the id, label and primary flag; derived data is dropped."""
    counts = _drop_derived(db, user, profile)
    _apply_analysis(profile, analysis)
    profile.file_checks = file_checks
    db.commit()
    db.refresh(profile)
    _invalidate(user.id)
    _log("resume.replaced", user, profile, **{f"skillradar.dropped_{k}": v for k, v in counts.items()})
    _rebuild_packs(db, user)
    return profile


def reparse(db: Session, user: User, profile: ResumeProfile, analysis: ResumeAnalysis) -> ResumeProfile:
    """Refresh the parsed fields from the stored text. The text and the CV versions built on it stay as they are."""
    _apply_parsed(profile, analysis)
    db.commit()
    db.refresh(profile)
    _invalidate(user.id)
    _log("resume.reparsed", user, profile, **{"skillradar.skills_count": len(profile.extracted_skills or [])})
    _rebuild_packs(db, user)
    return profile


def delete_resume(db: Session, user: User, profile: ResumeProfile) -> None:
    """Remove the resume and everything derived from it in one transaction. The newest remaining resume becomes primary."""
    was_primary = profile.is_primary
    active = get_active_resume(db, user)
    was_active = active is not None and active.id == profile.id
    counts = _drop_derived(db, user, profile)
    profile_id = profile.id
    db.delete(profile)
    db.flush()
    promoted = False
    if was_primary or was_active:
        successor = get_active_resume(db, user)
        if successor is not None and not successor.is_primary:
            successor.is_primary = True
            promoted = True
    db.commit()
    _invalidate(user.id)
    _rebuild_packs(db, user)
    logger.info(
        "resume library",
        extra={
            "ecs": {
                "event.action": "resume.deleted",
                "skillradar.user_hash": stable_hash(user.id),
                "skillradar.resume_profile_id_hash": stable_hash(profile_id),
                "skillradar.promoted": promoted,
                **{f"skillradar.dropped_{k}": v for k, v in counts.items()},
            }
        },
    )
