"""Approval queue for shortlisted jobs (plan D7).

Only `approve` (the user, with their JWT) moves an item from pending to approved, and it creates or reuses the
tracker row with status 'saved'. `applied` is set only by `mark_applied` on an approved item. Nothing in the
shortlist run or the read functions writes `job_applications`.
Logs carry hashed ids, counts and error classes only.
"""
from __future__ import annotations

import logging
from datetime import UTC, datetime
from typing import Any

from fastapi import HTTPException, status
from sqlalchemy.orm import Session, joinedload, selectinload

from app.api.job_seeker import _change_status
from app.models import (
    AgentApplyPack,
    AgentPreferences,
    AgentShortlistItem,
    ApplicationDocument,
    ApplicationEvent,
    Job,
    JobApplication,
    JobSkill,
    User,
)
from app.schemas.agent import AgentDismiss, AgentPackPatch, AgentRegenerate
from app.services.agent_pack import build_pack, screening_context, summarise_guardrail
from app.services.agent_shortlist import activity_job_detail, add_activity, get_or_create_preferences
from app.services.apm_observability import stable_hash
from app.services.ats_detect import apply_route
from app.services.guardrail import known_company_names
from app.services.letters import check_letter, letter_context
from app.services.resume_source import load_source_content
from app.services.screening import check_answer, load_bank

logger = logging.getLogger("skillradar.agent_queue")

ACTIVE_STATUSES = ("pending", "approved")


def _log(action: str, user: User, item: AgentShortlistItem | None = None, **fields: Any) -> None:
    ecs: dict[str, Any] = {"event.action": action, "skillradar.user_hash": stable_hash(user.id), **fields}
    if item is not None:
        ecs["skillradar.item_hash"] = stable_hash(item.id)
    logger.info(action.replace(".", " ").replace("_", " "), extra={"ecs": ecs})


def _conflict(detail: str) -> HTTPException:
    return HTTPException(status_code=status.HTTP_409_CONFLICT, detail=detail)


def _item_query(db: Session, user: User):  # type: ignore[no-untyped-def]
    return (
        db.query(AgentShortlistItem)
        .options(joinedload(AgentShortlistItem.job).joinedload(Job.company), joinedload(AgentShortlistItem.pack))
        .filter(AgentShortlistItem.user_id == user.id)
    )


def get_item(db: Session, user: User, item_id: int) -> AgentShortlistItem:
    item = _item_query(db, user).filter(AgentShortlistItem.id == item_id).first()
    if item is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Item not found")
    return item


def list_items(db: Session, user: User, status_filter: str | None) -> list[AgentShortlistItem]:
    query = _item_query(db, user)
    query = query.filter(AgentShortlistItem.status == status_filter) if status_filter else query.filter(AgentShortlistItem.status.in_(ACTIVE_STATUSES))
    return query.order_by(AgentShortlistItem.run_date.desc(), AgentShortlistItem.rank, AgentShortlistItem.id).all()


def _application_for(db: Session, user: User, job_id: int) -> JobApplication | None:
    return db.query(JobApplication).filter(JobApplication.user_id == user.id, JobApplication.job_id == job_id).first()


def item_view(db: Session, user: User, item: AgentShortlistItem) -> dict[str, Any]:
    """Shape of AgentItemRead. The application id is only looked up once the user has approved."""
    job = item.job
    application = _application_for(db, user, item.job_id) if item.status in ("approved", "applied") else None
    pack = item.pack
    pack_view = None
    if pack is not None:
        pack_view = {
            "resume_document_id": pack.resume_document_id,
            "cover_letter": pack.cover_letter or {},
            "recruiter_email": pack.recruiter_email or {},
            "screening_answers": pack.screening_answers or [],
            "interview_link": pack.interview_link,
            "guardrail": pack.guardrail or {},
            "needs_input": list((pack.guardrail or {}).get("needs_input", [])),
            "mode": pack.mode,
            "edited_at": pack.edited_at,
        }
    return {
        "id": item.id,
        "job": {
            "id": job.id,
            "title": job.title,
            "company_name": job.company.name if job.company else None,
            "city": job.city,
            "country": job.country,
            "work_mode": job.work_mode,
            "apply_url": job.apply_url,
            "is_open": job.status == "open",
            "closed_at": job.closed_at,
        },
        "run_date": item.run_date,
        "rank": item.rank,
        "score": item.score,
        "explanation": item.explanation or {},
        "status": item.status,
        "dismiss_reason": item.dismiss_reason,
        "dismiss_note": item.dismiss_note,
        "decided_at": item.decided_at,
        "application_id": application.id if application else None,
        "ats": apply_route(job.apply_url),
        "pack": pack_view,
    }


def _full_job(db: Session, job_id: int) -> Job:
    return db.query(Job).options(selectinload(Job.skills).selectinload(JobSkill.skill), selectinload(Job.company)).filter(Job.id == job_id).one()


# ------------------------------------------------------------------ pack edits
def edit_pack(db: Session, user: User, item: AgentShortlistItem, payload: AgentPackPatch) -> list[dict[str, str]]:
    """Apply the user's edits. The guardrail flags them but never blocks them."""
    if item.status not in ACTIVE_STATUSES:
        raise _conflict("This item can no longer be edited.")
    pack = item.pack
    if pack is None:
        raise _conflict("This item has no pack yet. Regenerate it first.")
    source = load_source_content(db, user)
    content = source[0] if source else {}
    job = _full_job(db, item.job_id)
    ctx = letter_context(content, job)
    known = known_company_names(db)
    flags: list[dict[str, str]] = []
    blocked = [p for p in (pack.guardrail or {}).get("blocked", [])]
    for part in ("cover_letter", "recruiter_email"):
        patch = getattr(payload, part)
        if patch is None:
            continue
        letter = dict(getattr(pack, part) or {})
        if patch.subject is not None:
            letter["subject"] = patch.subject
        if patch.body is not None:
            letter["body"] = patch.body
        if not str(letter.get("body") or "").strip():
            continue
        result = check_letter(str(letter.get("subject") or ""), str(letter["body"]), content, ctx, known)
        letter["mode"], letter["guardrail"] = "edited", result.as_dict()
        flags.extend({"part": part, "kind": v["kind"], "value": v["value"]} for v in result.violations)
        setattr(pack, part, letter)
        if part in blocked:
            blocked.remove(part)
    if payload.screening_answers is not None:
        known_keys = {q["key"] for q in load_bank()["questions"]}
        answers = [dict(a) for a in pack.screening_answers or []]
        by_key = {a["key"]: a for a in answers}
        for patch in payload.screening_answers:
            if patch.key not in known_keys or patch.key not in by_key:
                raise HTTPException(status_code=422, detail="Unknown screening question")
            answer = by_key[patch.key]
            if patch.answer is None:
                if not patch.approve:
                    raise HTTPException(status_code=422, detail="Send an answer or approve the existing one")
                if not str(answer.get("answer") or "").strip():
                    raise HTTPException(status_code=422, detail="There is no answer to approve")
                text = str(answer["answer"])
            else:
                text = " ".join(patch.answer.split())
            answer.update(answer=text or None, needs_input=not text, edited=bool(text))
            if answer.get("suggested"):
                answer["approved"] = bool(text)  # saving or approving a suggested answer is the user's decision
            if text and answer["source"] == "job" and patch.answer is not None:
                answer["guardrail"] = check_answer(text, screening_context(content, job, get_or_create_preferences(db, user.id)), known)
                flags.extend({"part": f"screening:{patch.key}", "kind": v["kind"], "value": v["value"]} for v in answer["guardrail"]["violations"])
            if f"screening:{patch.key}" in blocked and text:
                blocked.remove(f"screening:{patch.key}")
        pack.screening_answers = answers
    pack.guardrail = summarise_guardrail(blocked, pack.screening_answers or [])
    pack.edited_at = datetime.now(UTC)
    add_activity(db, user.id, "pack_edited", item.id, **activity_job_detail(item.job))
    db.commit()
    _log("agent_item.pack_edited", user, item, **{"skillradar.flag_count": len(flags)})
    return flags


def regenerate(db: Session, user: User, item: AgentShortlistItem, payload: AgentRegenerate) -> None:
    if item.status not in ACTIVE_STATUSES:
        raise _conflict("This item can no longer be regenerated.")
    prefs: AgentPreferences = get_or_create_preferences(db, user.id)
    use_ai = bool(payload.use_ai and prefs.use_ai)
    build_pack(db, user, item, _full_job(db, item.job_id), prefs, use_ai=use_ai, existing=item.pack)
    add_activity(db, user.id, "pack_regenerated", item.id, **activity_job_detail(item.job))
    db.commit()
    _log("agent_item.regenerated", user, item, **{"skillradar.use_ai": use_ai})


# ------------------------------------------------------------------ decisions
def _copy_documents(db: Session, user: User, application: JobApplication, pack: AgentApplyPack | None) -> None:
    if pack is None:
        return
    for kind, letter in (("cover_letter", pack.cover_letter or {}), ("recruiter_email", pack.recruiter_email or {})):
        body = str(letter.get("body") or "").strip()
        if not body:
            continue
        document = db.query(ApplicationDocument).filter(ApplicationDocument.application_id == application.id, ApplicationDocument.kind == kind).first()
        values = {"subject": str(letter.get("subject") or "")[:300], "body": body, "mode": str(letter.get("mode") or "rules")[:10], "guardrail": dict(letter.get("guardrail") or {})}
        if document is None:
            db.add(ApplicationDocument(application_id=application.id, user_id=user.id, kind=kind, **values))
        else:
            for name, value in values.items():
                setattr(document, name, value)


def approve(db: Session, user: User, item: AgentShortlistItem) -> JobApplication:
    """pending -> approved. Creates or reuses the tracker row with status 'saved' (never 'applied')."""
    if item.status not in ("pending", "approved"):
        raise _conflict(f"This item is {item.status} and cannot be approved.")
    now = datetime.now(UTC)
    application = _application_for(db, user, item.job_id)
    if application is None:
        application = JobApplication(user_id=user.id, job_id=item.job_id, status="saved", status_updated_at=now)
        application.events.append(ApplicationEvent(from_status=None, to_status="saved"))
        db.add(application)
        db.flush()
    _copy_documents(db, user, application, item.pack)
    if item.status == "pending":
        item.status, item.decided_at = "approved", now
        add_activity(db, user.id, "approved", item.id, **activity_job_detail(item.job))
    db.commit()
    _log("agent_item.approved", user, item)
    return application


def dismiss(db: Session, user: User, item: AgentShortlistItem, payload: AgentDismiss) -> None:
    if item.status != "pending":
        raise _conflict(f"This item is {item.status} and cannot be dismissed.")
    item.status, item.decided_at = "dismissed", datetime.now(UTC)
    item.dismiss_reason = payload.reason
    item.dismiss_note = (payload.note or "").strip() or None
    add_activity(db, user.id, "dismissed", item.id, reason=payload.reason, **activity_job_detail(item.job))
    db.commit()
    _log("agent_item.dismissed", user, item, **{"skillradar.reason": payload.reason})


def mark_applied(db: Session, user: User, item: AgentShortlistItem) -> JobApplication:
    """approved -> applied, after the user confirms they submitted the application themselves."""
    if item.status != "approved":
        raise _conflict("Approve this item before marking it as applied.")
    now = datetime.now(UTC)
    application = _application_for(db, user, item.job_id)
    if application is None:
        application = JobApplication(user_id=user.id, job_id=item.job_id, status="saved", status_updated_at=now)
        application.events.append(ApplicationEvent(from_status=None, to_status="saved"))
        db.add(application)
        db.flush()
    if application.status == "saved":
        _change_status(application, "applied", now)
    item.status, item.decided_at = "applied", now
    add_activity(db, user.id, "applied", item.id, **activity_job_detail(item.job))
    db.commit()
    _log("agent_item.applied", user, item)
    return application
