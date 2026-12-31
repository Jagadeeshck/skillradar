"""Daily shortlist for the SkillRadar Agent (plan D2 ranking, D11 scheduling).

The scoring, filtering and picking helpers are pure functions over plain attributes, so they can be tested without a
database. `run_for_user` is the only function that writes, and it never touches `job_applications`: a shortlisted job
becomes a tracked application only when the user approves it. Logs carry hashed ids and counts only.
"""
from __future__ import annotations

import logging
import math
import re
from dataclasses import dataclass, field
from datetime import UTC, date, datetime, time, timedelta
from typing import Any
from zoneinfo import ZoneInfo

from sqlalchemy import Date, cast, func, literal
from sqlalchemy.orm import Session, selectinload

from app.core.config import settings
from app.models import (
    AgentActivity,
    AgentPreferences,
    AgentShortlistItem,
    Job,
    JobApplication,
    JobSkill,
    ResumeProfile,
    User,
)
from app.services import insights
from app.services.agent_pack import build_pack
from app.services.apm_observability import capture_observed_span, stable_hash
from app.services.job_origin import LIVE_SOURCES
from app.services.notify import create_notification
from app.services.career_preferences import list_preferences
from app.services.context_ranker import ResumeScorer
from app.services.job_feedback import load_signal
from app.services.matching import SENIORITY_RANK, _infer_seniority_rank, get_embedder

logger = logging.getLogger("skillradar.agent_shortlist")

LOOKBACK_DAYS = 21
MIN_MATCH = 0.50  # same bar as GET /jobs/fit (MIN_SHOW): the context score has no floor, and keyword-only overlap is capped at 0.40
MAX_PER_COMPANY = 2
ROLE_FAMILY_SHARE = 0.6
RUN_AFTER_HOUR = 7
EXPIRE_AFTER_DAYS = 30
MAX_CANDIDATES = 500
WEIGHTS = {"match": 0.70, "salary_fit": 0.10, "work_fit": 0.10, "freshness": 0.05, "preferred_company": 0.05}

_NO_SPONSORSHIP = re.compile(
    r"\b(?:no\s+(?:visa\s+)?sponsorship|(?:unable|not\s+able|cannot|can't|can\s+not|won't|will\s+not|do\s+not|don't)\s+(?:to\s+)?(?:offer\s+|provide\s+)?(?:visa\s+)?sponsor(?:ship)?|"
    r"sponsorship\s+(?:is\s+)?(?:not\s+(?:available|offered|provided)|unavailable)|without\s+(?:visa\s+)?sponsorship|"
    r"(?:must|need\s+to|required\s+to)\s+(?:already\s+)?(?:have|hold|possess)\s+(?:the\s+)?(?:legal\s+|existing\s+|full\s+)?right\s+to\s+work)",
    re.IGNORECASE,
)


# ------------------------------------------------------------------ pure helpers
def local_now(now: datetime, tz_name: str) -> datetime:
    return now.astimezone(ZoneInfo(tz_name))


def local_day_start(now: datetime, tz_name: str) -> datetime:
    local = local_now(now, tz_name)
    return datetime.combine(local.date(), time.min, tzinfo=local.tzinfo)


def is_due(prefs: Any, now: datetime) -> bool:
    """True when the user's scheduled run should happen now: enabled, not paused, after 07:00 local, not yet run today."""
    if not prefs.enabled or prefs.paused:
        return False
    local = local_now(now, prefs.timezone)
    if prefs.last_shortlist_on is not None and prefs.last_shortlist_on >= local.date():
        return False
    return local.hour >= RUN_AFTER_HOUR


def job_event_date(job: Any, today: date) -> date:
    """posted_date, else the day the job was first seen, else the day it was created. Never in the future."""
    for value in (job.posted_date, job.first_seen_at, job.created_at):
        if value is not None:
            day = value.date() if isinstance(value, datetime) else value
            return min(day, today)
    return today


def freshness(age_days: float) -> float:
    return max(0.0, 1.0 - age_days / LOOKBACK_DAYS)


def _num(value: Any) -> float | None:
    return None if value is None else float(value)


def job_midpoint(job: Any) -> float | None:
    low, high = _num(job.salary_min_annual), _num(job.salary_max_annual)
    if low is None and high is None:
        return None
    return ((low if low is not None else high) + (high if high is not None else low)) / 2  # type: ignore[operator]


def salary_fit(job: Any, stats: dict[str, Any] | None) -> float:
    """0.5 when unknown. Otherwise 1.0 at or above p75, 0.75 at or above the median, 0.4 at or above p25, else 0.1."""
    midpoint = job_midpoint(job)
    if midpoint is None or not stats or stats.get("status") != "ok":
        return 0.5
    if midpoint >= stats["p75"]:
        return 1.0
    if midpoint >= stats["median"]:
        return 0.75
    if midpoint >= stats["p25"]:
        return 0.4
    return 0.1


def salary_label(job: Any) -> str:
    low, high = _num(job.salary_min_annual), _num(job.salary_max_annual)
    if low is None and high is None:
        return "salary not disclosed"
    currency = job.currency or ""
    if low is not None and high is not None and low != high:
        return f"{currency} {low:,.0f} to {high:,.0f} a year".strip()
    return f"{currency} {(high if high is not None else low):,.0f} a year".strip()


def sponsorship_blocked(description: str | None) -> bool:
    return bool(description and _NO_SPONSORSHIP.search(description))


def visa_label(prefs: Any) -> str:
    return "visa unknown" if prefs.needs_sponsorship else ""


def _norm(values: list[str] | None) -> list[str]:
    return [v.strip().lower() for v in values or [] if v and v.strip()]


def drop_reason(job: Any, prefs: Any, company_name: str | None) -> str | None:
    """Why a job fails the hard filters, or None when it passes. Empty preference lists mean no constraint."""
    if company_name and company_name.strip().lower() in _norm(prefs.avoid_companies):
        return "avoid_company"
    countries = [c.upper() for c in prefs.countries or []]
    if countries and job.country_code and job.country_code.upper() not in countries:
        return "country"
    cities = _norm(prefs.cities)
    if cities and job.work_mode != "remote" and job.city and job.city.strip().lower() not in cities:
        return "city"
    modes = _norm(prefs.work_modes)
    if modes and job.work_mode not in (None, "", "unknown") and job.work_mode not in modes:
        return "work_mode"
    types = _norm(prefs.employment_types)
    if types and job.employment_type not in (None, "", "unknown") and job.employment_type not in types:
        return "employment_type"
    titles, families = _norm(prefs.titles), _norm(prefs.role_families)
    if titles or families:
        title_hit = any(t in job.title.lower() for t in titles)
        family_hit = bool(job.role_family) and job.role_family.lower() in families
        if not (title_hit or family_hit):
            return "role"
    if prefs.seniority and job.seniority:
        rank = _infer_seniority_rank(job.seniority)
        if min(abs(rank - SENIORITY_RANK.get(level, 3)) for level in prefs.seniority) > 1:
            return "seniority"
    floor = prefs.salary_floor
    if floor and job.currency and job.currency.upper() == (prefs.currency or "").upper() and job.salary_max_annual is not None and float(job.salary_max_annual) < floor:
        return "salary_floor"
    if prefs.needs_sponsorship and sponsorship_blocked(job.description):
        return "visa"
    return None


def work_fit(job: Any, prefs: Any) -> float:
    """1.0 when work mode and country both match (or are unconstrained), 0.6 when either is unknown or partly matches."""
    modes, countries = _norm(prefs.work_modes), [c.upper() for c in prefs.countries or []]
    mode_ok = not modes or job.work_mode in modes
    country_ok = not countries or bool(job.country_code and job.country_code.upper() in countries)
    return 1.0 if mode_ok and country_ok else 0.6


def compute_score(match: float, salary: float, work: float, fresh: float, preferred: float) -> float:
    total = (
        WEIGHTS["match"] * match
        + WEIGHTS["salary_fit"] * salary
        + WEIGHTS["work_fit"] * work
        + WEIGHTS["freshness"] * fresh
        + WEIGHTS["preferred_company"] * preferred
    )
    return round(100 * total, 1)


@dataclass
class Candidate:
    job_id: int
    score: float
    event_date: date
    company_key: str
    role_family: str | None
    explanation: dict[str, Any] = field(default_factory=dict)


def pick_diverse(candidates: list[Candidate], size: int, target_families: int = 0) -> list[Candidate]:
    """Highest score first (then newest, then lowest job id). At most 2 per company and, with 2 or more target role
    families, at most ceil(0.6 * size) per role family. Fewer than `size` is a valid result."""
    ordered = sorted(candidates, key=lambda c: (-c.score, -c.event_date.toordinal(), c.job_id))
    family_cap = math.ceil(ROLE_FAMILY_SHARE * size) if target_families >= 2 else None
    per_company: dict[str, int] = {}
    per_family: dict[str, int] = {}
    chosen: list[Candidate] = []
    for cand in ordered:
        if len(chosen) >= size:
            break
        if per_company.get(cand.company_key, 0) >= MAX_PER_COMPANY:
            continue
        family = (cand.role_family or "").lower()
        if family_cap is not None and per_family.get(family, 0) >= family_cap:
            continue
        per_company[cand.company_key] = per_company.get(cand.company_key, 0) + 1
        per_family[family] = per_family.get(family, 0) + 1
        chosen.append(cand)
    return chosen


def why_picked(job: Any, company: str | None, matched: list[str], preferred: bool) -> str:
    where = f" at {company}" if company else ""
    parts = [f"{job.title}{where} matches your profile"]
    if matched:
        parts.append(f"on {', '.join(matched[:3])}")
    if preferred:
        parts.append("and is one of your preferred companies")
    return " ".join(parts) + "."


# ------------------------------------------------------------------ database layer
@dataclass
class RunResult:
    created: int = 0
    skipped_reason: str | None = None
    run_date: date | None = None


def get_or_create_preferences(db: Session, user_id: str) -> AgentPreferences:
    prefs = db.query(AgentPreferences).filter(AgentPreferences.user_id == user_id).first()
    if prefs is None:
        prefs = AgentPreferences(
            user_id=user_id, enabled=False, paused=False, titles=[], role_families=[], countries=[], cities=[], work_modes=[], employment_types=[],
            seniority=[], include_companies=[], avoid_companies=[], currency="GBP", needs_sponsorship=False, shortlist_size=5,
            timezone="Europe/London", use_ai=False, followup_days=7, profile_answers={},
        )
        db.add(prefs)
        db.flush()
    return prefs


def add_activity(db: Session, user_id: str, kind: str, item_id: int | None = None, **detail: Any) -> None:
    db.add(AgentActivity(user_id=user_id, kind=kind, item_id=item_id, detail=detail))


def activity_job_detail(job: Job) -> dict[str, Any]:
    """Only the job id, title and company name. Never CV text."""
    return {"job_id": job.id, "title": job.title, "company": job.company.name if job.company else None}


def manual_runs_today(db: Session, user_id: str, tz_name: str, now: datetime) -> int:
    start = local_day_start(now, tz_name)
    return (
        db.query(AgentActivity)
        .filter(AgentActivity.user_id == user_id, AgentActivity.kind == "shortlist_manual_run", AgentActivity.created_at >= start)
        .count()
    )


def expire_stale_items(db: Session, user_id: str, today: date) -> int:
    """pending or approved items whose job is no longer open and that are older than 30 days become expired."""
    cutoff = today - timedelta(days=EXPIRE_AFTER_DAYS)
    rows = (
        db.query(AgentShortlistItem)
        .join(Job, Job.id == AgentShortlistItem.job_id)
        .filter(AgentShortlistItem.user_id == user_id, AgentShortlistItem.status.in_(("pending", "approved")), AgentShortlistItem.run_date <= cutoff, Job.status != "open")
        .all()
    )
    for row in rows:
        row.status = "expired"
        row.decided_at = datetime.now(UTC)
    return len(rows)


def _excluded(db: Session, user_id: str) -> tuple[set[int], set[str], dict[str, set[int]]]:
    """(job ids never offered again, dedup keys of shortlisted or progressed jobs, dedup keys of saved jobs -> their job ids)."""
    item_rows = db.query(AgentShortlistItem.job_id, Job.dedup_key).join(Job, Job.id == AgentShortlistItem.job_id).filter(AgentShortlistItem.user_id == user_id).all()
    app_rows = db.query(JobApplication.job_id, JobApplication.status, Job.dedup_key).join(Job, Job.id == JobApplication.job_id).filter(JobApplication.user_id == user_id).all()
    job_ids = {job_id for job_id, _ in item_rows}
    keys = {key for _, key in item_rows if key}
    saved: dict[str, set[int]] = {}
    for job_id, status, key in app_rows:
        if status == "saved":
            if key:
                saved.setdefault(key, set()).add(job_id)
        else:
            job_ids.add(job_id)
            if key:
                keys.add(key)
    return job_ids, keys, saved


def _candidate_jobs(db: Session, user_id: str, today: date) -> list[Job]:
    event = func.least(func.coalesce(Job.posted_date, cast(Job.first_seen_at, Date), cast(Job.created_at, Date)), literal(today, Date))
    excluded_ids, blocked_keys, saved_keys = _excluded(db, user_id)
    jobs = (
        db.query(Job)
        .options(selectinload(Job.skills).selectinload(JobSkill.skill), selectinload(Job.company))
        .filter(Job.status == "open", Job.source.in_(sorted(LIVE_SOURCES)), event >= today - timedelta(days=LOOKBACK_DAYS))
        .order_by(event.desc(), Job.id)
        .limit(MAX_CANDIDATES)
        .all()
    )
    result: list[Job] = []
    for job in jobs:
        if job.id in excluded_ids:
            continue
        if job.dedup_key and (job.dedup_key in blocked_keys or (job.dedup_key in saved_keys and job.id not in saved_keys[job.dedup_key])):
            continue
        result.append(job)
    return result


def _score_candidates(db: Session, jobs: list[Job], prefs: AgentPreferences, profile: ResumeProfile, today: date) -> list[Candidate]:
    scorer = ResumeScorer(profile, prefs, list_preferences(db, prefs.user_id), get_embedder(), today, load_signal(db, prefs.user_id))
    includes = _norm(prefs.include_companies)
    stats_cache: dict[tuple[str | None, str | None], list[dict[str, Any]]] = {}
    candidates: list[Candidate] = []
    for job in jobs:
        company = job.company.name if job.company else None
        if drop_reason(job, prefs, company) is not None:
            continue
        match = scorer.score(job)
        if match.excluded or match.fit < MIN_MATCH:
            continue
        stats: dict[str, Any] | None = None
        if job_midpoint(job) is not None and job.currency and job.role_family:
            cache_key = (job.role_family, job.country_code)
            if cache_key not in stats_cache:
                stats_cache[cache_key] = insights.salary_stats(db, "role", country=job.country_code, role=job.role_family)["items"]
            stats = next((i for i in stats_cache[cache_key] if i["currency"] == job.currency), None)
        age = (today - job_event_date(job, today)).days
        components = {
            "match": match.fit,
            "salary_fit": salary_fit(job, stats),
            "work_fit": work_fit(job, prefs),
            "freshness": round(freshness(age), 4),
            "preferred_company": 1.0 if company and company.strip().lower() in includes else 0.0,
        }
        score = compute_score(components["match"], components["salary_fit"], components["work_fit"], components["freshness"], components["preferred_company"])
        matched = sorted(match.matched)
        explanation = {
            "score": score,
            "components": components,
            "matched_skills": matched,
            "missing_skills": match.missing,
            "salary": salary_label(job),
            "work_mode": job.work_mode or "unknown",
            "visa": visa_label(prefs),
            "why": why_picked(job, company, matched, components["preferred_company"] == 1.0),
        }
        candidates.append(Candidate(job.id, score, job_event_date(job, today), (company or f"job-{job.id}").lower(), job.role_family, explanation))
    return candidates


def run_for_user(db: Session, user: User, now: datetime, *, manual: bool = False) -> RunResult:
    """Pick up to `shortlist_size` new jobs for the user's local day, build packs and commit. Never writes job_applications."""
    prefs = get_or_create_preferences(db, user.id)
    today = local_now(now, prefs.timezone).date()
    result = RunResult(run_date=today)
    with capture_observed_span("agent.shortlist", "skillradar.agent", {"skillradar.user_hash": stable_hash(user.id), "skillradar.manual": manual}):
        expire_stale_items(db, user.id, today)
        profile = (
            db.query(ResumeProfile)
            .filter(ResumeProfile.owner_user_id == user.id)
            .order_by(ResumeProfile.created_at.desc(), ResumeProfile.id.desc())
            .first()
        )
        taken = (
            db.query(AgentShortlistItem)
            .filter(AgentShortlistItem.user_id == user.id, AgentShortlistItem.run_date == today, AgentShortlistItem.status != "dismissed")
            .count()
        )
        slots = prefs.shortlist_size - taken
        if profile is None:
            result.skipped_reason = "no_resume"
        elif slots <= 0:
            result.skipped_reason = "already_full"
        else:
            jobs = _candidate_jobs(db, user.id, today)
            chosen = pick_diverse(_score_candidates(db, jobs, prefs, profile, today), slots, len(prefs.role_families or []))
            by_id = {job.id: job for job in jobs}
            next_rank = (db.query(func.max(AgentShortlistItem.rank)).filter(AgentShortlistItem.user_id == user.id, AgentShortlistItem.run_date == today).scalar() or 0) + 1
            for offset, cand in enumerate(chosen):
                job = by_id[cand.job_id]
                item = AgentShortlistItem(
                    user_id=user.id, job_id=job.id, run_date=today, rank=next_rank + offset, score=cand.score, explanation=cand.explanation, status="pending"
                )
                db.add(item)
                db.flush()
                add_activity(db, user.id, "shortlisted", item.id, **activity_job_detail(job))
                try:
                    with db.begin_nested():
                        build_pack(db, user, item, job, prefs)
                except Exception as exc:  # noqa: BLE001  (the item stays; the pack can be regenerated)
                    logger.warning("agent pack failed: %s", type(exc).__name__)
                    add_activity(db, user.id, "pack_failed", item.id, error=type(exc).__name__, **activity_job_detail(job))
            result.created = len(chosen)
        add_activity(
            db, user.id, "shortlist_manual_run" if manual else "shortlist_run", None,
            created=result.created, run_date=today.isoformat(), skipped_reason=result.skipped_reason,
        )
        prefs.last_shortlist_on = today
        if result.created:
            _notify(db, user.id, today, result.created)
        db.commit()
    logger.info(
        "agent shortlist run",
        extra={"ecs": {"event.action": "agent_shortlist.run", "skillradar.user_hash": stable_hash(user.id), "skillradar.created": result.created,
                       "skillradar.manual": manual, "skillradar.skipped_reason": result.skipped_reason or ""}},
    )
    return result


def _notify(db: Session, user_id: str, today: date, count: int) -> None:
    """One in-app notification (and push through D6) per local day, deduplicated by `shortlist:<local date>`."""
    create_notification(
        db, user_id, "agent_shortlist_ready", f"Your shortlist for {today.isoformat()} is ready",
        f"{count} job{'s' if count != 1 else ''} to review in your approval queue.",
        link="/agent", dedupe_key=f"shortlist:{today.isoformat()}",
    )
def run_scheduled(db: Session, now: datetime | None = None) -> dict[str, int]:
    """Beat entry (plan D11): every due user in its own transaction, so one failure never stops the others."""
    now = now or datetime.now(UTC)
    user_ids = [uid for (uid,) in db.query(AgentPreferences.user_id).filter(AgentPreferences.enabled.is_(True), AgentPreferences.paused.is_(False)).order_by(AgentPreferences.id)]
    stats = {"users": 0, "created": 0, "failed": 0}
    for user_id in user_ids:
        try:
            prefs = db.query(AgentPreferences).filter(AgentPreferences.user_id == user_id).first()
            user = db.get(User, user_id)
            if prefs is None or user is None or user.role != "job_seeker" or not is_due(prefs, now):
                continue
            outcome = run_for_user(db, user, now)
            stats["users"] += 1
            stats["created"] += outcome.created
        except Exception as exc:  # noqa: BLE001
            db.rollback()
            stats["failed"] += 1
            logger.error("agent shortlist failed for user %s: %s", stable_hash(user_id), type(exc).__name__)
    logger.info("agent shortlist scheduled run", extra={"ecs": {"event.action": "agent_shortlist.scheduled", **{f"skillradar.{k}": v for k, v in stats.items()}}})
    return stats
