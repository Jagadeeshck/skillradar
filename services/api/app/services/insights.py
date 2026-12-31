from __future__ import annotations

import math
from collections import defaultdict
from datetime import date, datetime, timedelta
from typing import Any

from sqlalchemy import Date, and_, cast, func, literal, select
from sqlalchemy.orm import Session, aliased

from app.core.config import settings
from app.models import Company, IngestionRun, Job, JobSkill, Skill
from app.services.classifier import ROLE_RULES
from app.services.job_origin import ADZUNA_ATTRIBUTION, LIVE_SOURCES, REMOTEOK_ATTRIBUTION, source_attribution

DEFAULT_ROLE_FAMILY = "Software Engineering"
ROLE_FAMILIES: tuple[str, ...] = (DEFAULT_ROLE_FAMILY, *(family for family, _ in ROLE_RULES))
SALARY_SOURCES = ("structured", "text")
EMPLOYMENT_TYPES = ("permanent", "contract", "freelance", "part_time", "internship", "any")
MIN_SKILL_JOBS = 10
MIN_PREVIOUS_JOBS = 30
HOT_WINDOW_DAYS = 14
HOT_CANDIDATES = 500
FALLBACK_LABEL = "Most in demand (trend needs more history)"


def _today(today: date | None) -> date:
    return today or date.today()


def _event_date(today: date):  # type: ignore[no-untyped-def]
    return func.least(
        func.coalesce(Job.posted_date, cast(Job.first_seen_at, Date), cast(Job.created_at, Date)),
        literal(today, Date),
    )


def _conditions(region: str = "all", country: str | None = None, open_only: bool = True) -> list[Any]:
    conditions: list[Any] = [Job.source.in_(sorted(LIVE_SOURCES))]
    if open_only:
        conditions.append(Job.status == "open")
    if region and region != "all":
        conditions.append(Job.region == region)
    if country:
        conditions.append(Job.country_code == country.upper())
    return conditions


def _has_salary():  # type: ignore[no-untyped-def]
    return and_(Job.salary_source.in_(SALARY_SOURCES), Job.currency.is_not(None), (Job.salary_min_annual.is_not(None) | Job.salary_max_annual.is_not(None)))


def _round(value: float | None, digits: int = 1) -> float | None:
    return None if value is None else round(float(value), digits)


# ---------------------------------------------------------------- data status

def data_status(db: Session) -> dict[str, Any]:
    real_jobs = db.scalar(select(func.count(Job.id)).where(*_conditions())) or 0
    last = db.scalar(select(func.max(IngestionRun.completed_at)).where(IngestionRun.status == "completed", IngestionRun.source.in_(sorted(LIVE_SOURCES))))
    attribution = [
        dict(entry)
        for source, entry in (("adzuna", ADZUNA_ATTRIBUTION), ("remoteok", REMOTEOK_ATTRIBUTION))
        if db.scalar(select(func.count(Job.id)).where(Job.source == source, Job.status == "open"))
    ]
    return {
        "real_jobs_count": int(real_jobs),
        "last_ingested_at": last.isoformat() if isinstance(last, datetime) else None,
        "attribution": attribution,
    }


# ---------------------------------------------------------------- trends

def compute_trends(
    current: dict[str, int],
    previous: dict[str, int],
    current_total: int,
    previous_total: int,
    limit: int,
    min_current_jobs: int = MIN_SKILL_JOBS,
    min_previous_total: int = MIN_PREVIOUS_JOBS,
) -> dict[str, Any]:
    """Pure trend math. Share = jobs with the item / all jobs in the window."""
    def share(count: int, total: int) -> float:
        return (count / total * 100.0) if total else 0.0

    trend_available = previous_total >= min_previous_total and current_total > 0
    rows: list[dict[str, Any]] = []
    for name, count in current.items():
        cur_share = share(count, current_total)
        prev_count = previous.get(name, 0)
        prev_share = share(prev_count, previous_total)
        rows.append(
            {
                "name": name,
                "current_jobs": count,
                "previous_jobs": prev_count,
                "current_share": _round(cur_share, 2),
                "previous_share": _round(prev_share, 2),
                "change_pp": _round(cur_share - prev_share, 2) if trend_available else None,
                "relative_growth": _round((cur_share - prev_share) / prev_share, 3) if trend_available and prev_share > 0 else None,
            }
        )
    if trend_available:
        eligible = [row for row in rows if row["current_jobs"] >= min_current_jobs]
        eligible.sort(key=lambda r: (-r["change_pp"], -(r["relative_growth"] if r["relative_growth"] is not None else math.inf), r["name"]))
        label = "Rising"
    else:
        eligible = sorted(rows, key=lambda r: (-r["current_jobs"], r["name"]))
        label = FALLBACK_LABEL
    return {
        "trend_available": trend_available,
        "label": label,
        "current_jobs_total": current_total,
        "previous_jobs_total": previous_total,
        "items": eligible[:limit],
    }


def _window(today: date, window_days: int) -> tuple[tuple[date, date], tuple[date, date]]:
    """Return ((current_start_exclusive, current_end), (previous_start_exclusive, previous_end))."""
    current = (today - timedelta(days=window_days), today)
    previous = (today - timedelta(days=2 * window_days), today - timedelta(days=window_days))
    return current, previous


def _window_total(db: Session, region: str, country: str | None, today: date, span: tuple[date, date]) -> int:
    event = _event_date(today)
    return int(db.scalar(select(func.count(Job.id)).where(*_conditions(region, country, open_only=False), event > span[0], event <= span[1])) or 0)


def _skill_counts(db: Session, region: str, country: str | None, today: date, span: tuple[date, date]) -> dict[str, int]:
    event = _event_date(today)
    stmt = (
        select(Skill.name, func.count(func.distinct(Job.id)))
        .join(JobSkill, JobSkill.skill_id == Skill.id)
        .join(Job, Job.id == JobSkill.job_id)
        .where(*_conditions(region, country, open_only=False), event > span[0], event <= span[1])
        .group_by(Skill.name)
    )
    return {name: int(count) for name, count in db.execute(stmt)}


def _role_counts(db: Session, region: str, country: str | None, today: date, span: tuple[date, date]) -> dict[str, int]:
    event = _event_date(today)
    stmt = (
        select(Job.role_family, func.count(Job.id))
        .where(*_conditions(region, country, open_only=False), Job.role_family.is_not(None), event > span[0], event <= span[1])
        .group_by(Job.role_family)
    )
    return {name: int(count) for name, count in db.execute(stmt)}


def _trends(db: Session, counter, region: str, country: str | None, window_days: int, limit: int, today: date | None) -> dict[str, Any]:  # type: ignore[no-untyped-def]
    day = _today(today)
    current_span, previous_span = _window(day, window_days)
    result = compute_trends(
        counter(db, region, country, day, current_span),
        counter(db, region, country, day, previous_span),
        _window_total(db, region, country, day, current_span),
        _window_total(db, region, country, day, previous_span),
        limit,
    )
    result.update({"window_days": window_days, "region": region, "country": country, "data_status": data_status(db)})
    return result


def skill_trends(db: Session, region: str = "all", country: str | None = None, window_days: int = 30, limit: int = 10, today: date | None = None) -> dict[str, Any]:
    return _trends(db, _skill_counts, region, country, window_days, limit, today)


def role_trends(db: Session, region: str = "all", country: str | None = None, window_days: int = 30, limit: int = 10, today: date | None = None) -> dict[str, Any]:
    return _trends(db, _role_counts, region, country, window_days, limit, today)


# ---------------------------------------------------------------- hot jobs

def hot_score(age_days: float, skill_demand: float, salary_disclosed: bool, open_jobs_at_company: int) -> float:
    """0.40 recency + 0.30 skill demand (0..1) + 0.20 salary disclosed + 0.10 company volume."""
    recency = max(0.0, min(1.0, 1.0 - age_days / HOT_WINDOW_DAYS))
    demand = max(0.0, min(1.0, skill_demand))
    volume = min(1.0, math.log(1 + max(0, open_jobs_at_company)) / math.log(1 + 50))
    return 0.40 * recency + 0.30 * demand + 0.20 * (1.0 if salary_disclosed else 0.0) + 0.10 * volume


def _skills_by_job(db: Session, job_ids: list[int]) -> dict[int, list[str]]:
    if not job_ids:
        return {}
    result: dict[int, list[str]] = defaultdict(list)
    rows = db.execute(
        select(JobSkill.job_id, Skill.name).join(Skill, Skill.id == JobSkill.skill_id).where(JobSkill.job_id.in_(job_ids)).order_by(JobSkill.job_id, JobSkill.is_core.desc(), Skill.name)
    )
    for job_id, name in rows:
        result[int(job_id)].append(name)
    return result


def _job_item(job: Job, company_name: str | None, skills: list[str], event: date | None, extra: dict[str, Any] | None = None) -> dict[str, Any]:
    disclosed = job.salary_source in SALARY_SOURCES and job.currency is not None and (job.salary_min_annual is not None or job.salary_max_annual is not None)
    item = {
        "id": job.id,
        "title": job.title,
        "company": company_name,
        "city": job.city,
        "country_code": job.country_code,
        "region": job.region,
        "work_mode": job.work_mode,
        "employment_type": job.employment_type,
        "salary_min_annual": _round(job.salary_min_annual, 0) if disclosed else None,
        "salary_max_annual": _round(job.salary_max_annual, 0) if disclosed else None,
        "currency": job.currency if disclosed else None,
        "apply_url": job.apply_url,
        "posted_date": event.isoformat() if event else None,
        "skills": skills[:8],
        "source": job.source,
        "attribution": source_attribution(job.source),
    }
    if extra:
        item.update(extra)
    return item


def _job_rows(db: Session, region: str, country: str | None, today: date, extra_conditions: list[Any], limit: int) -> list[tuple[Job, str | None, date | None]]:
    event = _event_date(today)
    stmt = (
        select(Job, Company.name, event.label("event_date"))
        .outerjoin(Company, Company.id == Job.company_id)
        .where(*_conditions(region, country), *extra_conditions)
        .order_by(event.desc(), Job.id.desc())
        .limit(limit)
    )
    return [(job, name, ev) for job, name, ev in db.execute(stmt)]


def hot_jobs(db: Session, region: str = "all", country: str | None = None, limit: int = 10, today: date | None = None) -> dict[str, Any]:
    day = _today(today)
    event = _event_date(day)
    rows = _job_rows(db, region, country, day, [event > day - timedelta(days=HOT_WINDOW_DAYS)], HOT_CANDIDATES)
    current_span, _ = _window(day, 30)
    shares = _skill_counts(db, region, country, day, current_span)
    max_share = max(shares.values(), default=0)
    skills = _skills_by_job(db, [job.id for job, _, _ in rows])
    company_ids = {job.company_id for job, _, _ in rows if job.company_id}
    volumes: dict[int, int] = {}
    if company_ids:
        volumes = {cid: int(n) for cid, n in db.execute(select(Job.company_id, func.count(Job.id)).where(*_conditions(region, country), Job.company_id.in_(company_ids)).group_by(Job.company_id))}
    scored: list[dict[str, Any]] = []
    for job, company_name, ev in rows:
        names = skills.get(job.id, [])
        demand = (sum(shares.get(name, 0) for name in names) / len(names) / max_share) if names and max_share else 0.0
        item = _job_item(job, company_name, names, ev)
        score = hot_score((day - ev).days if ev else HOT_WINDOW_DAYS, demand, item["currency"] is not None, volumes.get(job.company_id or 0, 0))
        item["hot_score"] = round(score, 3)
        scored.append(item)
    scored.sort(key=lambda i: (-i["hot_score"], -i["id"]))
    return {"region": region, "country": country, "items": scored[:limit], "data_status": data_status(db)}


# ---------------------------------------------------------------- lists

def _job_list(db: Session, region: str, country: str | None, limit: int, today: date | None, condition: Any) -> dict[str, Any]:
    day = _today(today)
    rows = _job_rows(db, region, country, day, [condition], limit)
    skills = _skills_by_job(db, [job.id for job, _, _ in rows])
    items = [_job_item(job, name, skills.get(job.id, []), ev) for job, name, ev in rows]
    return {"region": region, "country": country, "items": items, "data_status": data_status(db)}


def remote_jobs(db: Session, region: str = "all", country: str | None = None, limit: int = 10, today: date | None = None) -> dict[str, Any]:
    return _job_list(db, region, country, limit, today, Job.work_mode == "remote")


def contract_jobs(db: Session, region: str = "all", country: str | None = None, limit: int = 10, today: date | None = None) -> dict[str, Any]:
    return _job_list(db, region, country, limit, today, Job.employment_type == "contract")


# ---------------------------------------------------------------- companies, overview

def top_companies(db: Session, region: str = "all", country: str | None = None, limit: int = 10) -> dict[str, Any]:
    open_jobs = func.count(Job.id)
    stmt = (
        select(Company.name, open_jobs, func.count(Job.id).filter(Job.work_mode == "remote"))
        .join(Company, Company.id == Job.company_id)
        .where(*_conditions(region, country))
        .group_by(Company.id, Company.name)
        .order_by(open_jobs.desc(), Company.name)
        .limit(limit)
    )
    items = [{"company": name, "open_jobs": int(total), "remote_jobs": int(remote)} for name, total, remote in db.execute(stmt)]
    return {"region": region, "country": country, "items": items, "data_status": data_status(db)}


def overview(db: Session, region: str = "all", country: str | None = None, today: date | None = None) -> dict[str, Any]:
    day = _today(today)
    event = _event_date(day)
    base = _conditions(region, country)
    totals = db.execute(
        select(
            func.count(Job.id),
            func.count(Job.id).filter(event > day - timedelta(days=7)),
            func.count(Job.id).filter(Job.work_mode == "remote"),
            func.count(Job.id).filter(Job.employment_type == "contract"),
            func.count(func.distinct(Job.company_id)),
            func.count(Job.id).filter(_has_salary()),
        ).where(*base)
    ).one()
    open_jobs = int(totals[0])
    skill_rows = db.execute(
        select(Skill.name, func.count(func.distinct(Job.id)).label("n"))
        .join(JobSkill, JobSkill.skill_id == Skill.id)
        .join(Job, Job.id == JobSkill.job_id)
        .where(*base)
        .group_by(Skill.name)
        .order_by(func.count(func.distinct(Job.id)).desc(), Skill.name)
        .limit(5)
    ).all()
    role_rows = db.execute(
        select(Job.role_family, func.count(Job.id)).where(*base, Job.role_family.is_not(None)).group_by(Job.role_family).order_by(func.count(Job.id).desc(), Job.role_family).limit(5)
    ).all()

    def pct(count: int) -> float:
        return round(count / open_jobs * 100.0, 1) if open_jobs else 0.0

    return {
        "region": region,
        "country": country,
        "open_jobs": open_jobs,
        "new_last_7_days": int(totals[1]),
        "remote_jobs": int(totals[2]),
        "remote_share": pct(int(totals[2])),
        "contract_jobs": int(totals[3]),
        "contract_share": pct(int(totals[3])),
        "companies_hiring": int(totals[4]),
        "salary_disclosed_jobs": int(totals[5]),
        "salary_disclosed_share": pct(int(totals[5])),
        "top_skills": [{"name": name, "jobs": int(n), "share": pct(int(n))} for name, n in skill_rows],
        "top_roles": [{"name": name, "jobs": int(n), "share": pct(int(n))} for name, n in role_rows],
        "data_status": data_status(db),
    }


# ---------------------------------------------------------------- salaries

def salary_stats(
    db: Session,
    group_by: str = "role",
    region: str = "all",
    country: str | None = None,
    role: str | None = None,
    skill: str | None = None,
    employment_type: str = "permanent",
    limit: int = 10,
    min_sample: int | None = None,
) -> dict[str, Any]:
    threshold = settings.min_salary_sample if min_sample is None else min_sample
    midpoint = (func.coalesce(Job.salary_min_annual, Job.salary_max_annual) + func.coalesce(Job.salary_max_annual, Job.salary_min_annual)) / 2
    group_column = {"role": Job.role_family, "country": Job.country_code, "skill": Skill.name}[group_by]
    conditions = [*_conditions(region, country), _has_salary(), group_column.is_not(None)]
    if employment_type != "any":
        conditions.append(Job.employment_type == employment_type)
    if role:
        conditions.append(Job.role_family == role)
    if skill:
        wanted, wanted_skill = aliased(JobSkill), aliased(Skill)
        conditions.append(Job.id.in_(select(wanted.job_id).join(wanted_skill, wanted_skill.id == wanted.skill_id).where(wanted_skill.name == skill)))
    count = func.count(Job.id)
    stmt = select(
        group_column,
        Job.currency,
        count,
        func.percentile_cont(0.25).within_group(midpoint),
        func.percentile_cont(0.5).within_group(midpoint),
        func.percentile_cont(0.75).within_group(midpoint),
    ).where(*conditions)
    if group_by == "skill":
        stmt = stmt.join(JobSkill, JobSkill.job_id == Job.id).join(Skill, Skill.id == JobSkill.skill_id)
    stmt = stmt.group_by(group_column, Job.currency).order_by(count.desc(), group_column, Job.currency).limit(limit)
    items: list[dict[str, Any]] = []
    for name, currency, n, p25, p50, p75 in db.execute(stmt):
        base = {"group": name, "currency": currency, "sample_size": int(n)}
        if int(n) < threshold:
            items.append({**base, "status": "insufficient_data", "p25": None, "median": None, "p75": None})
        else:
            items.append({**base, "status": "ok", "p25": _round(p25, 0), "median": _round(p50, 0), "p75": _round(p75, 0)})
    return {
        "group_by": group_by,
        "region": region,
        "country": country,
        "employment_type": employment_type,
        "min_sample": threshold,
        "items": items,
        "data_status": data_status(db),
    }
