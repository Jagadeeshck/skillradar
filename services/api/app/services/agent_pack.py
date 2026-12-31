"""Apply pack builder (plan D8): tailored CV, cover letter, recruiter email, screening answers and an interview link.

Every text part passes `check_generated` with the known company names. A part that fails stays empty and is listed in
`guardrail.needs_input`; flagged text is never stored. Packs are built in rules mode unless the caller passes use_ai
(only the regenerate route does, and only when the user turned use_ai on in the agent settings).
Logs carry hashed ids, counts and error classes only, never CV text, names, employers or answers.
"""
from __future__ import annotations

import logging
from datetime import UTC, datetime
from typing import Any

from sqlalchemy.orm import Session, selectinload

from app.ai.factory import get_fallback_provider, get_llm_provider
from app.models import AgentApplyPack, AgentPreferences, AgentShortlistItem, Job, JobSkill, ResumeDocument, User
from app.services.apm_observability import stable_hash
from app.services.guardrail import build_source_facts, check_generated, content_text_items, known_company_names
from app.services.letters import LetterGuardrailError, generate_letter
from app.services.resume_source import load_source_content
from app.services.screening import ScreeningContext, draft_answers
from app.services.tailoring import base_document_for, tailor_for_job

logger = logging.getLogger("skillradar.agent_pack")

LETTER_PARTS = ("cover_letter", "recruiter_email")


def interview_link(job_id: int) -> str:
    return f"/interview?job_id={job_id}"


def _empty_letter(kinds: list[str]) -> dict[str, Any]:
    return {"subject": "", "body": "", "mode": "rules", "guardrail": {"ok": False, "violations": [{"kind": k, "value": ""} for k in kinds]}}


def screening_context(content: dict[str, Any], job: Job, prefs: AgentPreferences) -> ScreeningContext:
    weights = sorted(
        ((3 if row.is_core else 2 if row.is_required else 1, row.skill.name) for row in job.skills or [] if row.skill),
        key=lambda pair: (-pair[0], pair[1]),
    )
    return ScreeningContext(
        content=content,
        job_title=job.title,
        company=job.company.name if job.company else None,
        country_code=job.country_code,
        job_skills=weights,
        profile=dict(prefs.profile_answers or {}),
        needs_sponsorship=bool(prefs.needs_sponsorship),
        salary_floor=prefs.salary_floor,
        currency=prefs.currency or "GBP",
        work_modes=list(prefs.work_modes or []),
    )


def summarise_guardrail(blocked: list[str], answers: list[dict[str, Any]]) -> dict[str, Any]:
    missing = [f"screening:{a['key']}" for a in answers if a.get("needs_input") or (a.get("suggested") and not a.get("approved"))]
    return {"ok": not blocked, "blocked": list(blocked), "needs_input": [*blocked, *missing]}


def _tailored_cv(db: Session, user: User, job: Job, content: dict[str, Any]) -> tuple[ResumeDocument | None, bool]:
    """Tailor the base CV for the job. Returns (document or None, ok). The guardrail checks every text that changed."""
    base = base_document_for(db, user)
    if base is None:
        return None, False
    document, replaced = tailor_for_job(db, user, base, job)
    facts = build_source_facts(base.content or {})
    old = dict(content_text_items(base.content or {}))
    known = known_company_names(db)
    for path, text in content_text_items(document.content or {}):
        if old.get(path) != text and not check_generated(text, facts, known_names=known).ok:
            if not replaced:
                db.expunge(document)
            return None, False
    db.flush()
    return document, True


def build_pack(
    db: Session,
    user: User,
    item: AgentShortlistItem,
    job: Job,
    prefs: AgentPreferences,
    *,
    use_ai: bool = False,
    existing: AgentApplyPack | None = None,
    keep_suggested: bool = True,
) -> AgentApplyPack:
    """Create or rebuild the pack for `item`. Does not commit.

    Answers the user edited or approved are kept. `keep_suggested` is false after the active resume changed, so a
    suggestion drafted from the old resume is redrafted and must be approved again.
    """
    source = load_source_content(db, user)
    content = source[0] if source else {}
    known = known_company_names(db)
    blocked: list[str] = []

    document, cv_ok = _tailored_cv(db, user, job, content) if source else (None, False)
    if not cv_ok:
        blocked.append("cv")

    letters: dict[str, dict[str, Any]] = {}
    llm = get_llm_provider() if use_ai else None
    fallback = get_fallback_provider() if use_ai else None
    for kind in LETTER_PARTS:
        try:
            subject, body, mode, guardrail = generate_letter(
                kind, content, job, use_ai=use_ai, llm=llm, fallback=fallback, names=[user.display_name or ""], known_names=known
            )
            letters[kind] = {"subject": subject, "body": body, "mode": mode, "guardrail": guardrail}
        except LetterGuardrailError as exc:
            letters[kind] = _empty_letter(exc.kinds)
            blocked.append(kind)

    answers = draft_answers(screening_context(content, job, prefs), known)
    if existing is not None:
        kept = {a["key"]: a for a in existing.screening_answers or [] if a.get("edited") and (keep_suggested or not a.get("suggested"))}
        answers = [kept.get(a["key"], a) for a in answers]
    blocked.extend(f"screening:{a['key']}" for a in answers if a["guardrail"].get("checked") and not a["guardrail"].get("ok", True))

    mode = "ai" if any(part["mode"] == "ai" for part in letters.values()) else "rules"
    summary = summarise_guardrail(blocked, answers)
    pack = existing or AgentApplyPack(item_id=item.id, user_id=user.id)
    pack.resume_document_id = document.id if document is not None else None
    pack.cover_letter = letters["cover_letter"]
    pack.recruiter_email = letters["recruiter_email"]
    pack.screening_answers = answers
    pack.interview_link = interview_link(job.id)
    pack.guardrail = summary
    pack.mode = mode
    if existing is not None:
        pack.edited_at = None
    else:
        db.add(pack)
    db.flush()
    logger.info(
        "agent pack built",
        extra={
            "ecs": {
                "event.action": "agent_pack.built",
                "skillradar.user_hash": stable_hash(user.id),
                "skillradar.item_hash": stable_hash(item.id),
                "skillradar.mode": mode,
                "skillradar.needs_input_count": len(summary["needs_input"]),
                "skillradar.blocked_count": len(blocked),
                "skillradar.rebuilt": existing is not None,
            }
        },
    )
    return pack


def rebuild_open_packs(db: Session, user: User) -> int:
    """Rebuild the packs of pending and approved items from the active resume. Returns how many were rebuilt.

    Called after the active resume changed. Applied, dismissed and expired items are left alone, and no tracker row is
    created or changed. A pack that fails to rebuild keeps its previous state. Commits.
    """
    from app.services.agent_queue import ACTIVE_STATUSES  # local import: agent_queue imports this module
    from app.services.agent_shortlist import get_or_create_preferences

    items = db.query(AgentShortlistItem).filter(AgentShortlistItem.user_id == user.id, AgentShortlistItem.status.in_(ACTIVE_STATUSES)).all()
    prefs = get_or_create_preferences(db, user.id)
    rebuilt = 0
    for item in items:
        if item.pack is None:
            continue
        try:
            with db.begin_nested():
                job = db.query(Job).options(selectinload(Job.skills).selectinload(JobSkill.skill), selectinload(Job.company)).filter(Job.id == item.job_id).one()
                build_pack(db, user, item, job, prefs, existing=item.pack, keep_suggested=False)
            rebuilt += 1
        except Exception as exc:  # noqa: BLE001  (one bad pack must not block the resume change)
            logger.warning("agent pack rebuild failed", extra={"ecs": {"event.action": "agent_pack.rebuild_failed", "skillradar.item_hash": stable_hash(item.id), "error.type": type(exc).__name__}})
    db.commit()
    logger.info("agent packs rebuilt", extra={"ecs": {"event.action": "agent_pack.rebuilt_open", "skillradar.user_hash": stable_hash(user.id), "skillradar.rebuilt_count": rebuilt}})
    return rebuilt
def mark_edited(pack: AgentApplyPack) -> None:
    pack.edited_at = datetime.now(UTC)
