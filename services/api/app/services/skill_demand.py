"""Skill demand and gap for one resume profile, measured over the jobs that match it best."""
from __future__ import annotations

from collections import defaultdict
from typing import Any

from sqlalchemy import Date, cast, func, or_, select
from sqlalchemy.orm import Session, selectinload

from app.models import Job, JobSkill, ResumeProfile, Skill
from app.services.job_origin import LIVE_SOURCES
from app.services.matching import _skill_weight, explain_match

CANDIDATE_LIMIT = 300


def candidate_jobs(
    db: Session,
    profile: ResumeProfile,
    region: str = "all",
    limit: int = CANDIDATE_LIMIT,
    roles: list[str] | None = None,
    conditions: list[Any] | None = None,
) -> list[Job]:
    """Most recent open real-source jobs that share a skill or the role family with the profile."""
    resume_skills = {str(name).lower() for name in (profile.extracted_skills or [])}
    roles = [str(role) for role in (profile.target_roles if roles is None else roles)]
    shares: list[Any] = []
    if resume_skills:
        shares.append(
            Job.id.in_(
                select(JobSkill.job_id).join(Skill, Skill.id == JobSkill.skill_id).where(func.lower(Skill.name).in_(sorted(resume_skills)))
            )
        )
    if roles:
        shares.append(Job.role_family.in_(roles))
    if not shares:
        return []
    query = (
        db.query(Job)
        .options(selectinload(Job.skills).selectinload(JobSkill.skill))
        .filter(Job.source.in_(sorted(LIVE_SOURCES)), Job.status == "open", or_(*shares))
    )
    if region != "all":
        query = query.filter(Job.region == region)
    if conditions:
        query = query.filter(*conditions)
    event = func.coalesce(Job.posted_date, cast(Job.first_seen_at, Date), cast(Job.created_at, Date))
    return query.order_by(event.desc(), Job.id.desc()).limit(limit).all()


def compute_skill_demand(
    db: Session, profile: ResumeProfile, top_n: int = 50, region: str = "all", roles: list[str] | None = None
) -> dict[str, Any]:
    resume_skills = list(profile.extracted_skills or [])
    resume_lower = {str(name).lower() for name in resume_skills}
    roles = list(profile.target_roles or []) if roles is None else list(roles)
    scored = [
        (explain_match(job, resume_skills, roles, profile.seniority)["score"], job)
        for job in candidate_jobs(db, profile, region, roles=roles)
    ]
    scored.sort(key=lambda pair: (-pair[0], -pair[1].id))
    matching = scored[:top_n]

    counts: dict[str, int] = defaultdict(int)
    required: dict[str, int] = defaultdict(int)
    core: dict[str, int] = defaultdict(int)
    weights: dict[str, int] = defaultdict(int)
    for _, job in matching:
        seen: set[str] = set()
        for row in job.skills or []:
            if not row.skill or row.skill.name in seen:
                continue
            seen.add(row.skill.name)
            name = row.skill.name
            counts[name] += 1
            required[name] += int(bool(row.is_required))
            core[name] += int(bool(row.is_core))
            weights[name] += _skill_weight(bool(row.is_core), bool(row.is_required))

    total = len(matching)
    items = [
        {
            "skill": name,
            "count": count,
            "pct": round(100.0 * count / total, 1) if total else 0.0,
            "required_count": required[name],
            "core_count": core[name],
            "user_has": name.lower() in resume_lower,
            "gap_score": round(count * (weights[name] / count), 2),
        }
        for name, count in counts.items()
    ]
    skills = sorted(items, key=lambda item: (-item["count"], item["skill"]))
    gap = sorted((item for item in items if not item["user_has"]), key=lambda item: (-item["gap_score"], -item["count"], item["skill"]))
    return {"resume_profile_id": profile.id, "matched_jobs_count": total, "region": region, "skills": skills, "gap": gap}

