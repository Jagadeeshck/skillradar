"""Company list, graph, profile and recommendations, derived from jobs with SQL aggregates."""
from __future__ import annotations

import json
import unicodedata
from collections import defaultdict
from datetime import UTC, datetime, timedelta
from functools import lru_cache
from pathlib import Path
from typing import Any

from sqlalchemy import Date, cast, func, literal_column, select
from sqlalchemy.orm import Session, joinedload, selectinload

from app.core.config import settings
from app.models import AgentPreferences, Company, Job, JobSkill, ResumeProfile, Skill, User
from app.schemas.entities import CompanyRead
from app.services import reviews
from app.services.benefits import extract_benefits
from app.services.insights import _has_salary
from app.services.job_origin import LIVE_SOURCES
from app.services.career_preferences import list_preferences
from app.services.context_ranker import ResumeScorer
from app.services.job_feedback import load_signal
from app.services.fit_scale import to_percent
from app.services.matching import get_embedder

MAX_LIMIT = 100
GRAPH_COMPANY_CAP = 300
GRAPH_SKILLS_PER_COMPANY = 6
CANDIDATE_JOB_CAP = 300
TREND_WEEKS = 12
SORTS = ("open_jobs", "name", "remote_share")
_CITIES_PATH = Path(__file__).resolve().parent.parent / "data" / "cities.json"


@lru_cache(maxsize=1)
def _city_table() -> dict[str, dict[str, Any]]:
    return json.loads(_CITIES_PATH.read_text(encoding="utf-8"))


def city_key(city: str | None) -> str:
    text = unicodedata.normalize("NFKD", (city or "").split(",")[0]).encode("ascii", "ignore").decode().casefold()
    return " ".join(text.split())


def _job_conditions(
    origin: str = "live",
    country: str | None = None,
    work_mode: str | None = None,
    role_family: str | None = None,
    skill: str | None = None,
    min_salary: float | None = None,
) -> list[Any]:
    conditions: list[Any] = [Job.status == "open", Job.company_id.is_not(None)]
    if origin != "all":
        conditions.append(Job.source.in_(sorted(LIVE_SOURCES)))
    if country:
        conditions.append(Job.country_code == country.upper())
    if work_mode:
        conditions.append(Job.work_mode == work_mode)
    if role_family:
        conditions.append(Job.role_family == role_family)
    if skill:
        conditions.append(Job.id.in_(select(JobSkill.job_id).join(Skill, Skill.id == JobSkill.skill_id).where(func.lower(Skill.name) == skill.lower())))
    if min_salary is not None:
        conditions.append(func.coalesce(Job.salary_max_annual, Job.salary_min_annual) >= min_salary)
    return conditions


def _top_per_company(db: Session, company_ids: list[int], conditions: list[Any], columns: list[Any], per_company: int, skills: bool = False) -> dict[int, list[tuple[Any, ...]]]:
    """Top rows per company by job count, ranked inside SQL. Each row is (*column values, job_count)."""
    count = func.count(Job.id).label("n")
    inner = select(Job.company_id.label("cid"), *[column.label(f"c{i}") for i, column in enumerate(columns)], count)
    if skills:
        inner = inner.join(JobSkill, JobSkill.job_id == Job.id).join(Skill, Skill.id == JobSkill.skill_id)
    inner = inner.where(Job.company_id.in_(company_ids), *conditions, *[column.is_not(None) for column in columns[:1]]).group_by(Job.company_id, *columns).subquery()
    label_columns = [inner.c[f"c{i}"] for i in range(len(columns))]
    ranked = select(
        inner.c.cid,
        *label_columns,
        inner.c.n,
        func.row_number().over(partition_by=inner.c.cid, order_by=(inner.c.n.desc(), *label_columns)).label("rn"),
    ).subquery()
    out: dict[int, list[tuple[Any, ...]]] = defaultdict(list)
    for row in db.execute(select(ranked).where(ranked.c.rn <= per_company).order_by(ranked.c.cid, ranked.c.rn)):
        out[row[0]].append(tuple(row[1 : 2 + len(columns)]))
    return out


def _salary_by_company(db: Session, company_ids: list[int], conditions: list[Any]) -> dict[int, dict[str, Any]]:
    low = func.coalesce(Job.salary_min_annual, Job.salary_max_annual)
    high = func.coalesce(Job.salary_max_annual, Job.salary_min_annual)
    count = func.count(Job.id)
    stmt = (
        select(Job.company_id, Job.currency, count, func.min(low), func.percentile_cont(0.5).within_group((low + high) / 2), func.max(high))
        .where(Job.company_id.in_(company_ids), *conditions, _has_salary())
        .group_by(Job.company_id, Job.currency)
        .order_by(Job.company_id, count.desc(), Job.currency)
    )
    result: dict[int, dict[str, Any]] = {}
    for company_id, currency, n, lo, median, hi in db.execute(stmt):
        if int(n) < settings.min_salary_sample or company_id in result:
            continue
        result[company_id] = {"currency": currency, "sample_size": int(n), "min": round(float(lo)), "median": round(float(median)), "max": round(float(hi))}
    return result


def list_companies(
    db: Session,
    *,
    q: str | None = None,
    country: str | None = None,
    work_mode: str | None = None,
    role_family: str | None = None,
    skill: str | None = None,
    min_salary: float | None = None,
    origin: str = "live",
    sort: str = "open_jobs",
    limit: int = 50,
    offset: int = 0,
) -> tuple[list[dict[str, Any]], int]:
    limit = max(1, min(limit, MAX_LIMIT))
    conditions = _job_conditions(origin, country, work_mode, role_family, skill, min_salary)
    name_filter = [func.lower(Company.name).contains(q.strip().lower(), autoescape=True)] if q and q.strip() else []
    open_jobs = func.count(Job.id)
    remote_jobs = func.count(Job.id).filter(Job.work_mode == "remote")
    order = {
        "open_jobs": (open_jobs.desc(), Company.name),
        "name": (Company.name,),
        "remote_share": ((remote_jobs * 1.0 / open_jobs).desc(), open_jobs.desc(), Company.name),
    }[sort if sort in SORTS else "open_jobs"]
    total = db.scalar(select(func.count(func.distinct(Job.company_id))).join(Company, Company.id == Job.company_id).where(*conditions, *name_filter)) or 0
    rows = db.execute(
        select(Company, open_jobs, remote_jobs)
        .join(Job, Job.company_id == Company.id)
        .where(*conditions, *name_filter)
        .group_by(Company.id)
        .order_by(*order)
        .limit(limit)
        .offset(max(offset, 0))
    ).all()
    ids = [company.id for company, _, _ in rows]
    if not ids:
        return [], int(total)
    roles = _top_per_company(db, ids, conditions, [Job.role_family], 3)
    skills = _top_per_company(db, ids, conditions, [Skill.name], 5, skills=True)
    cities = _top_per_company(db, ids, conditions, [Job.city, Job.country_code], 3)
    country_rows = db.execute(select(Job.company_id, Job.country_code).where(Job.company_id.in_(ids), *conditions, Job.country_code.is_not(None)).distinct()).all()
    countries: dict[int, list[str]] = defaultdict(list)
    for company_id, code in country_rows:
        countries[company_id].append(code)
    salaries = _salary_by_company(db, ids, conditions)
    review_summaries = reviews.summaries(db, ids)
    items: list[dict[str, Any]] = []
    for company, n, remote in rows:
        items.append(
            {
                **CompanyRead.model_validate(company).model_dump(),
                "origin": company.origin,
                "open_jobs": int(n),
                "remote_share": round(int(remote) / int(n), 2) if n else 0.0,
                "role_mix": [{"name": name, "count": int(count)} for name, count in roles.get(company.id, [])],
                "top_skills": [{"name": name, "count": int(count)} for name, count in skills.get(company.id, [])],
                "cities": [{"city": city, "country_code": code, "count": int(count)} for city, code, count in cities.get(company.id, [])],
                "countries": sorted(countries.get(company.id, [])),
                "salary": salaries.get(company.id),
                "reviews": review_summaries.get(company.id),
            }
        )
    return items, int(total)


def company_graph(db: Session, **filters: Any) -> dict[str, Any]:
    items, total = list_companies(db, limit=GRAPH_COMPANY_CAP, offset=0, sort="open_jobs", **{k: v for k, v in filters.items() if k not in {"limit", "offset", "sort"}})
    ids = [item["id"] for item in items]
    if not ids:
        return {"companies": [], "skills": [], "edges": [], "cities": [], "unmapped_jobs": 0, "capped": False}
    conditions = _job_conditions(
        filters.get("origin", "live"), filters.get("country"), filters.get("work_mode"), filters.get("role_family"), filters.get("skill"), filters.get("min_salary")
    )
    skill_rows = _top_per_company(db, ids, conditions, [Skill.name], GRAPH_SKILLS_PER_COMPANY, skills=True)
    edges = [{"company_id": cid, "skill": name, "jobs": int(n)} for cid, rows in skill_rows.items() for name, n in rows]
    skill_companies: dict[str, int] = defaultdict(int)
    for edge in edges:
        skill_companies[edge["skill"]] += 1
    names = {item["id"]: item["name"] for item in items}
    logos = {item["id"]: item.get("logo_url") for item in items}
    city_rows = db.execute(
        select(Job.company_id, Job.city, Job.country_code, func.count(Job.id)).where(Job.company_id.in_(ids), *conditions).group_by(Job.company_id, Job.city, Job.country_code)
    ).all()
    table = _city_table()
    groups: dict[tuple[str, str], dict[str, Any]] = {}
    unmapped = 0
    for cid, city, code, n in city_rows:
        entry = table.get(city_key(city))
        if entry is None:
            unmapped += int(n)
            continue
        group = groups.setdefault((city_key(city), entry["country_code"]), {"city": city.split(",")[0].strip(), "country_code": entry["country_code"], "lat": entry["lat"], "lon": entry["lon"], "open_jobs": 0, "companies": {}})
        group["open_jobs"] += int(n)
        group["companies"][cid] = group["companies"].get(cid, 0) + int(n)
    cities = []
    for group in sorted(groups.values(), key=lambda g: (-g["open_jobs"], g["city"])):
        top = sorted(group["companies"].items(), key=lambda pair: (-pair[1], names[pair[0]]))[:10]
        cities.append({**group, "company_count": len(group["companies"]), "companies": [{"id": cid, "name": names[cid], "logo_url": logos.get(cid), "open_jobs": n} for cid, n in top]})
    by_company: dict[int, list[str]] = defaultdict(list)
    for edge in edges:
        by_company[edge["company_id"]].append(edge["skill"])
    return {
        "companies": [{"id": i["id"], "name": i["name"], "logo_url": i.get("logo_url"), "open_jobs": i["open_jobs"], "remote_share": i["remote_share"], "top_skills": by_company.get(i["id"], [])} for i in items],
        "skills": [{"name": name, "companies": n} for name, n in sorted(skill_companies.items(), key=lambda pair: (-pair[1], pair[0]))],
        "edges": edges,
        "cities": cities,
        "unmapped_jobs": unmapped,
        "capped": total > len(items),
    }


def company_profile(db: Session, company: Company) -> dict[str, Any]:
    conditions = [Job.company_id == company.id, Job.status == "open"]
    open_total = db.scalar(select(func.count(Job.id)).where(*conditions)) or 0
    role_rows = db.execute(select(Job.role_family, func.count(Job.id)).where(*conditions, Job.role_family.is_not(None)).group_by(Job.role_family).order_by(func.count(Job.id).desc(), Job.role_family)).all()
    skill_rows = db.execute(
        select(Skill.name, func.count(Job.id)).join(JobSkill, JobSkill.skill_id == Skill.id).join(Job, Job.id == JobSkill.job_id).where(*conditions).group_by(Skill.name).order_by(func.count(Job.id).desc(), Skill.name).limit(15)
    ).all()
    location_rows = db.execute(
        select(Job.city, Job.country_code, func.count(Job.id)).where(*conditions, Job.city.is_not(None)).group_by(Job.city, Job.country_code).order_by(func.count(Job.id).desc(), Job.city).limit(10)
    ).all()
    mode_expr = func.coalesce(Job.work_mode, literal_column("'unknown'"))
    kind_expr = func.coalesce(Job.employment_type, literal_column("'unknown'"))
    mode_rows = dict(db.execute(select(mode_expr, func.count(Job.id)).where(*conditions).group_by(mode_expr)).all())
    employment = dict(db.execute(select(kind_expr, func.count(Job.id)).where(*conditions).group_by(kind_expr)).all())
    low = func.coalesce(Job.salary_min_annual, Job.salary_max_annual)
    high = func.coalesce(Job.salary_max_annual, Job.salary_min_annual)
    salary_rows = db.execute(
        select(Job.currency, func.count(Job.id), func.min(low), func.percentile_cont(0.5).within_group((low + high) / 2), func.max(high))
        .where(*conditions, _has_salary())
        .group_by(Job.currency)
        .order_by(func.count(Job.id).desc(), Job.currency)
    ).all()
    salaries = [
        {"currency": cur, "sample_size": int(n), "min": round(float(lo)), "median": round(float(med)), "max": round(float(hi))}
        for cur, n, lo, med, hi in salary_rows
        if int(n) >= settings.min_salary_sample
    ]
    today = datetime.now(UTC).date()
    this_week = today - timedelta(days=today.weekday())
    first_week = this_week - timedelta(weeks=TREND_WEEKS - 1)
    week = func.date_trunc("week", func.coalesce(Job.first_seen_at, Job.created_at))
    trend_rows = db.execute(
        select(cast(week, Date), func.count(Job.id)).where(Job.company_id == company.id, week >= datetime.combine(first_week, datetime.min.time(), tzinfo=UTC)).group_by(week)
    ).all()
    trend_counts = {row_date: int(n) for row_date, n in trend_rows}
    trend = [{"week_start": (first_week + timedelta(weeks=i)).isoformat(), "new_jobs": trend_counts.get(first_week + timedelta(weeks=i), 0)} for i in range(TREND_WEEKS)]
    descriptions = db.scalars(select(Job.description).where(*conditions).order_by(Job.id.desc()).limit(CANDIDATE_JOB_CAP)).all()
    return {
        **CompanyRead.model_validate(company).model_dump(),
        "origin": company.origin,
        "open_jobs": int(open_total),
        "roles": [{"name": name, "count": int(n)} for name, n in role_rows],
        "top_skills": [{"name": name, "count": int(n)} for name, n in skill_rows],
        "locations": [{"city": city, "country_code": code, "count": int(n)} for city, code, n in location_rows],
        "work_mode_share": {mode: round(int(n) / open_total, 2) for mode, n in sorted(mode_rows.items())} if open_total else {},
        "employment_mix": {kind: int(n) for kind, n in sorted(employment.items())},
        "salary": salaries,
        "hiring_trend": trend,
        "benefits": extract_benefits(descriptions),
        "facts": company.facts or {},
        "reviews": reviews.summary_for(db, company.id),
    }


def fit_percent(fraction: float) -> float:
    """Match score on a 0..1 scale to a whole-number percentage clamped to 0..100 (see fit_scale.to_percent)."""
    return float(to_percent(fraction if isinstance(fraction, (int, float)) else None))


def recommended_companies(db: Session, user: User, limit: int = 10) -> dict[str, Any]:
    profile = db.scalars(select(ResumeProfile).where(ResumeProfile.owner_user_id == user.id).order_by(ResumeProfile.created_at.desc(), ResumeProfile.id.desc()).limit(1)).first()
    if profile is None:
        return {"items": [], "needs_resume": True}
    prefs = db.scalars(select(AgentPreferences).where(AgentPreferences.user_id == user.id)).first()
    countries = {code.upper() for code in (prefs.countries or [])} if prefs else set()
    modes = {mode.lower() for mode in (prefs.work_modes or [])} if prefs else set()
    jobs = (
        db.scalars(
            select(Job)
            .options(selectinload(Job.skills).joinedload(JobSkill.skill), joinedload(Job.company))
            .where(*_job_conditions("live"))
            .order_by(func.coalesce(Job.first_seen_at, Job.created_at).desc(), Job.id.desc())
            .limit(CANDIDATE_JOB_CAP)
        )
        .unique()
        .all()
    )
    scorer = ResumeScorer(profile, prefs, list_preferences(db, user.id), get_embedder(), feedback=load_signal(db, user.id))
    per_company: dict[int, dict[str, Any]] = {}
    for job in jobs:
        score = scorer.score(job)
        if score.excluded:
            continue
        entry = per_company.setdefault(job.company_id, {"company": job.company, "scores": [], "best": (-1.0, []), "descriptions": [], "pref_hit": False})
        entry["scores"].append(score.fit)
        if score.fit > entry["best"][0]:
            entry["best"] = (score.fit, [s for s in score.matched_must if s in scorer.profile.skills or s in scorer.profile.listed])
        entry["descriptions"].append(job.description)
        if (countries and job.country_code and job.country_code.upper() in countries) or (modes and job.work_mode in modes):
            entry["pref_hit"] = True
    summaries = reviews.summaries(db, list(per_company))
    items: list[dict[str, Any]] = []
    for company_id, entry in per_company.items():
        top = sorted(entry["scores"], reverse=True)[:3]
        fit = fit_percent(sum(top) / len(top))
        benefits = extract_benefits(entry["descriptions"])
        summary = summaries.get(company_id)
        review_data = "none" if summary is None else ("thin" if summary["thin"] else "ok")
        rating = summary["overall"] if review_data == "ok" else None
        score = fit * 0.7 + 10 * min(len(benefits), 5) / 5 + (10 * rating / 5 if rating else 0) + (10 if entry["pref_hit"] and (countries or modes) else 0)
        reasons = [f"Your resume fits its top open roles at about {int(fit)}%."]
        if entry["best"][1]:
            reasons.append("Skills you already have that it asks for: " + ", ".join(sorted(entry["best"][1])[:5]) + ".")
        if benefits:
            reasons.append("Job ads mention " + ", ".join(b["label"].lower() for b in benefits[:4]) + ".")
        if review_data == "ok":
            reasons.append(f"Employees rate it {rating:.1f} out of 5 across {summary['count']} reviews.")
        elif review_data == "thin":
            reasons.append("Not enough employee reviews yet to show a rating.")
        if entry["pref_hit"] and (countries or modes):
            reasons.append("Has open roles in your preferred country or work mode.")
        items.append(
            {
                "id": company_id,
                "name": entry["company"].name,
                "open_jobs": len(entry["scores"]),
                "fit_score": fit,
                "score": round(min(score, 100.0), 1),
                "benefits_count": len(benefits),
                "review_data": review_data,
                "review_rating": rating,
                "reasons": reasons,
            }
        )
    items.sort(key=lambda item: (-item["score"], item["name"]))
    return {"items": items[: max(1, min(limit, 20))], "needs_resume": False}
