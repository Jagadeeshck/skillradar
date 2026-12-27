"""Skill network for one resume profile: the user, skill nodes, and the jobs that match best, with weighted edges."""
from __future__ import annotations
from collections import defaultdict
from dataclasses import dataclass
from typing import Any
from sqlalchemy import func
from sqlalchemy.orm import Session
from app.models import Job, LearningResource, ResumeProfile
from app.services.classifier import SKILL_CATALOG
from app.services.matching import Embedder, _skill_weight, explain_match
from app.services.skill_demand import candidate_jobs
from app.services.study_plan import _resource_sort_key
DEFAULT_LIMIT = 120
MAX_LIMIT = 300
GRAPH_CANDIDATE_LIMIT = 600
UNLOCK_THRESHOLD = 0.70
MAX_OTHER_SKILLS = 40
MAX_CLUSTERS = 8
RESOURCES_PER_SKILL = 3
OTHER_FAMILY = "Other"
_CATALOG_CATEGORY = {name.lower(): (name, category) for name, (category, _) in SKILL_CATALOG.items()}
@dataclass(frozen=True)
class GraphFilters:
    country: str | None = None
    work_mode: str | None = None
    employment_type: str | None = None
    min_salary: float | None = None
    min_score: float | None = None
    role_family: str | None = None
def _conditions(filters: GraphFilters) -> list[Any]:
    found: list[Any] = []
    if filters.country:
        found.append(Job.country_code == filters.country.upper())
    if filters.work_mode:
        found.append(Job.work_mode == filters.work_mode)
    if filters.employment_type:
        found.append(Job.employment_type == filters.employment_type)
    if filters.min_salary is not None:
        found.append(func.coalesce(Job.salary_max_annual, Job.salary_min_annual) >= filters.min_salary)
    if filters.role_family:
        found.append(Job.role_family == filters.role_family)
    return found
def _job_skills(job: Job) -> dict[str, dict[str, Any]]:
    """Distinct skills of one job keyed by lower-case name."""
    found: dict[str, dict[str, Any]] = {}
    for row in job.skills or []:
        if row.skill is None or row.skill.name.lower() in found:
            continue
        found[row.skill.name.lower()] = {
            "name": row.skill.name,
            "category": row.skill.category,
            "weight": _skill_weight(bool(row.is_core), bool(row.is_required)),
        }
    return found
def _clusters(rest: list[tuple[float, Job]]) -> list[dict[str, Any]]:
    groups: dict[str, list[float]] = defaultdict(list)
    for score, job in rest:
        groups[job.role_family or OTHER_FAMILY].append(score)
    named = sorted(((f, s) for f, s in groups.items() if f != OTHER_FAMILY), key=lambda item: (-len(item[1]), item[0]))
    keep, merged = named[: MAX_CLUSTERS - 1], named[MAX_CLUSTERS - 1 :]
    final = dict(keep)
    leftovers = list(groups.get(OTHER_FAMILY, [])) + [score for _, scores in merged for score in scores]
    if leftovers:
        final[OTHER_FAMILY] = leftovers
    return [
        {"family": family, "count": len(scores), "avg_score": round(sum(scores) / len(scores), 4)}
        for family, scores in sorted(final.items(), key=lambda item: (item[0] == OTHER_FAMILY, -len(item[1]), item[0]))
    ]
def _resources(db: Session, names: list[str]) -> dict[str, list[LearningResource]]:
    if not names:
        return {}
    rows = (
        db.query(LearningResource)
        .filter(
            LearningResource.is_active.is_(True),
            LearningResource.skill_name.in_(names),
            LearningResource.link_ok.is_not(False),
        )
        .all()
    )
    by_skill: dict[str, list[LearningResource]] = defaultdict(list)
    for row in sorted(rows, key=lambda r: (not r.is_free, *_resource_sort_key(r))):
        if len(by_skill[row.skill_name]) < RESOURCES_PER_SKILL:
            by_skill[row.skill_name].append(row)
    return by_skill
def build_skill_network(
    db: Session,
    profile: ResumeProfile,
    filters: GraphFilters,
    limit: int = DEFAULT_LIMIT,
    embedder: Embedder | None = None,
) -> dict[str, Any]:
    limit = max(1, min(limit, MAX_LIMIT))
    resume_names: dict[str, str] = {}
    for raw in profile.extracted_skills or []:
        name = str(raw).strip()
        if name and name.lower() not in resume_names:
            resume_names[name.lower()] = _CATALOG_CATEGORY.get(name.lower(), (name, None))[0]
    resume_list = list(resume_names.values())
    roles = list(profile.target_roles or [])
    pool = candidate_jobs(db, profile, limit=GRAPH_CANDIDATE_LIMIT, conditions=_conditions(filters))
    scored: list[tuple[float, Job]] = []
    related: set[str] = set()
    for job in pool:
        explanation = explain_match(job, resume_list, roles, profile.seniority, embedder)
        scored.append((explanation["score"], job))
        related.update(item["name"].lower() for item in explanation["skills"] if item["status"] == "related")
    # Skill facts over the whole filtered pool, before the min_score filter and the cap.
    info: dict[str, dict[str, Any]] = {}
    requiring: dict[str, int] = defaultdict(int)
    weight_sum: dict[str, int] = defaultdict(int)
    for _, job in scored:
        for key, item in _job_skills(job).items():
            info.setdefault(key, item)
            requiring[key] += 1
            weight_sum[key] += item["weight"]

    def category(key: str) -> str | None:
        if key in _CATALOG_CATEGORY:
            return _CATALOG_CATEGORY[key][1]
        return info.get(key, {}).get("category")

    resume_categories = {c for c in (category(key) for key in resume_names) if c}
    others = sorted((k for k in info if k not in resume_names), key=lambda k: (-requiring[k], -weight_sum[k], info[k]["name"]))[:MAX_OTHER_SKILLS]
    unlocked: dict[str, int] = {}
    for key in others:
        extra = [*resume_list, info[key]["name"]]
        count = 0
        for score, job in scored:
            if score < UNLOCK_THRESHOLD and key in _job_skills(job):
                if explain_match(job, extra, roles, profile.seniority, embedder)["score"] >= UNLOCK_THRESHOLD:
                    count += 1
        unlocked[key] = count
    resources = _resources(db, [info[k]["name"] for k in others])
    nodes: list[dict[str, Any]] = [{"id": "user", "type": "user", "label": "You"}]
    edges: list[dict[str, Any]] = []
    skill_ids: dict[str, str] = {}
    for key in sorted(resume_names, key=lambda k: resume_names[k].lower()):
        node_id = f"skill:{key}"
        skill_ids[key] = node_id
        nodes.append(
            {"id": node_id, "type": "skill", "label": resume_names[key], "status": "strong", "category": category(key), "jobs_requiring": requiring.get(key, 0)}
        )
        edges.append({"source": "user", "target": node_id, "weight": 1.0})
    for key in others:
        node_id = f"skill:{key}"
        skill_ids[key] = node_id
        name = info[key]["name"]
        cat = category(key)
        partial = key in related or (cat is not None and cat in resume_categories)
        nodes.append(
            {
                "id": node_id,
                "type": "skill",
                "label": name,
                "status": "partial" if partial else "missing",
                "category": cat,
                "jobs_requiring": requiring[key],
                "jobs_unlocked": unlocked[key],
                "resources": [
                    {"id": r.id, "title": r.title, "url": r.url, "provider": r.provider, "type": r.type, "level": r.level, "is_free": r.is_free, "est_hours": r.est_hours}
                    for r in resources.get(name, [])
                ],
            }
        )
        if partial:
            edges.append({"source": "user", "target": node_id, "weight": 0.5})
    visible = [(score, job) for score, job in scored if filters.min_score is None or score >= filters.min_score]
    visible.sort(key=lambda pair: (-pair[0], -pair[1].id))
    shown, rest = visible[:limit], visible[limit:]
    for score, job in shown:
        node_id = f"job:{job.id}"
        nodes.append(
            {
                "id": node_id,
                "type": "job",
                "label": job.title,
                "score": score,
                "job_id": job.id,
                "title": job.title,
                "company": job.company.name if job.company else None,
                "country_code": job.country_code,
                "work_mode": job.work_mode,
                "salary_min": float(job.salary_min_annual) if job.salary_min_annual is not None else None,
                "salary_max": float(job.salary_max_annual) if job.salary_max_annual is not None else None,
                "currency": job.currency,
                "apply_url": job.apply_url,
                "role_family": job.role_family,
            }
        )
        skills = _job_skills(job)
        total = sum(item["weight"] for item in skills.values())
        for key, item in sorted(skills.items()):
            if key in skill_ids:
                edges.append({"source": skill_ids[key], "target": node_id, "weight": round(item["weight"] / total, 4)})
    for cluster in _clusters(rest):
        node_id = f"cluster:{cluster['family']}"
        nodes.append(
            {
                "id": node_id,
                "type": "cluster",
                "label": cluster["family"],
                "score": cluster["avg_score"],
                "count": cluster["count"],
                "avg_score": cluster["avg_score"],
                "role_family": None if cluster["family"] == OTHER_FAMILY else cluster["family"],
            }
        )
        edges.append({"source": "user", "target": node_id, "weight": cluster["avg_score"]})
    return {
        "resume_profile_id": profile.id,
        "nodes": nodes,
        "edges": edges,
        "limit": limit,
        "total_jobs": len(visible),
        "shown_jobs": len(shown),
        "clustered_jobs": len(rest),
    }
