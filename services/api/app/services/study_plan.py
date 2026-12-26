"""Study plans: a deterministic rules planner, optionally refined by an LLM that only sees skill names and catalog ids/titles."""
from __future__ import annotations

import json
import logging
import math
from dataclasses import dataclass
from typing import Any

from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.ai.base import LLMProvider
from app.ai.redact import redact_text
from app.models import Job, LearningResource, ResumeProfile
from app.services.insights import ROLE_FAMILIES
from app.services.matching import explain_match
from app.services.skill_demand import compute_skill_demand

logger = logging.getLogger("skillradar.ai")

MAX_GAP_SKILLS = 12
MAX_OFFERED_PER_SKILL = 4
RESOURCES_PER_SKILL = 2
DEFAULT_SKILL_HOURS = 6
MAX_SUGGESTIONS = 10
TYPE_RANK = {"docs": 0, "course": 1, "practice": 2, "certification": 3, "tutorial": 4, "video": 5, "book": 6}
LEVEL_RANK = {"beginner": 0, "intermediate": 1, "advanced": 2}


class JobNotFoundError(LookupError):
    pass


class UnknownRoleError(ValueError):
    pass


class LLMSuggestion(BaseModel):
    skill: str = Field(max_length=150)
    title: str = Field(max_length=300)


class LLMWeek(BaseModel):
    week: int
    focus: list[str] = []
    resource_ids: list[int] = []
    suggestions: list[LLMSuggestion] = []


class LLMPlanOutput(BaseModel):
    weeks: list[LLMWeek]


@dataclass(frozen=True)
class PlanInputs:
    target_job_ids: list[int] | None
    target_role: str | None
    weeks: int
    hours_per_week: int
    free_only: bool
    use_ai: bool


# ---------------------------------------------------------------- gap skills
def resolve_gap(db: Session, profile: ResumeProfile, inputs: PlanInputs) -> tuple[list[str], str]:
    """Return (gap skills in priority order, plan title)."""
    resume_skills = list(profile.extracted_skills or [])
    roles = list(profile.target_roles or [])
    if inputs.target_job_ids:
        jobs: list[Job] = []
        for job_id in dict.fromkeys(inputs.target_job_ids):
            job = db.get(Job, job_id)
            if job is None:
                raise JobNotFoundError(job_id)
            jobs.append(job)
        weights: dict[str, int] = {}
        for job in jobs:
            for item in explain_match(job, resume_skills, roles, profile.seniority)["skills"]:
                if item["status"] == "missing":
                    weights[item["name"]] = weights.get(item["name"], 0) + item["weight"]
        ordered = sorted(weights, key=lambda name: (-weights[name], name))
        title = "Study plan for " + ", ".join(job.title for job in jobs[:3])
    else:
        if inputs.target_role is not None and inputs.target_role not in ROLE_FAMILIES:
            raise UnknownRoleError(inputs.target_role)
        role_list = [inputs.target_role] if inputs.target_role else None
        ordered = [item["skill"] for item in compute_skill_demand(db, profile, top_n=50, roles=role_list)["gap"]]
        title = f"Study plan for {inputs.target_role}" if inputs.target_role else "Study plan for your matching jobs"
    return ordered[:MAX_GAP_SKILLS], title[:255]


# ---------------------------------------------------------------- rules planner
def _resource_sort_key(resource: LearningResource) -> tuple[int, int, int]:
    return (TYPE_RANK.get(resource.type, 9), LEVEL_RANK.get(resource.level, 9), resource.id)


def _item(resource: LearningResource) -> dict[str, Any]:
    return {
        "skill": resource.skill_name,
        "resource_id": resource.id,
        "title": resource.title,
        "url": resource.url,
        "provider": resource.provider,
        "type": resource.type,
        "level": resource.level,
        "is_free": resource.is_free,
        "est_hours": resource.est_hours,
        "is_suggestion": False,
    }


def load_catalog(db: Session, skills: list[str], free_only: bool) -> dict[str, list[LearningResource]]:
    if not skills:
        return {}
    query = db.query(LearningResource).filter(LearningResource.is_active.is_(True), LearningResource.skill_name.in_(skills))
    if free_only:
        query = query.filter(LearningResource.is_free.is_(True))
    by_skill: dict[str, list[LearningResource]] = {name: [] for name in skills}
    for resource in query.all():
        by_skill[resource.skill_name].append(resource)
    for rows in by_skill.values():
        rows.sort(key=_resource_sort_key)
    return by_skill


def rules_plan(gap: list[str], catalog: dict[str, list[LearningResource]], weeks: int, hours_per_week: int) -> dict[str, Any]:
    covered = [name for name in gap if catalog.get(name)]
    uncovered = [name for name in gap if not catalog.get(name)]
    capacity = weeks * hours_per_week
    cursor = 0
    schedule: dict[int, dict[str, Any]] = {}
    deferred: list[str] = []
    for name in covered:
        picks = catalog[name][:RESOURCES_PER_SKILL]
        hours = picks[0].est_hours or DEFAULT_SKILL_HOURS
        if cursor >= capacity:
            deferred.append(name)
            continue
        end = min(cursor + hours, capacity)
        first_week = cursor // hours_per_week + 1
        last_week = math.ceil(end / hours_per_week)
        for week in range(first_week, last_week + 1):
            entry = schedule.setdefault(week, {"week": week, "focus": [], "hours": 0, "items": []})
            entry["focus"].append(name)
            lo, hi = max(cursor, (week - 1) * hours_per_week), min(end, week * hours_per_week)
            entry["hours"] += int(hi - lo)
            if week == first_week:
                entry["items"].extend(_item(resource) for resource in picks)
        cursor = end
    return {
        "weeks": [schedule[week] for week in sorted(schedule)],
        "gap_skills": gap,
        "uncovered_skills": uncovered,
        "deferred_skills": deferred,
    }


# ---------------------------------------------------------------- AI refinement
def _offered(catalog: dict[str, list[LearningResource]]) -> dict[int, LearningResource]:
    return {r.id: r for rows in catalog.values() for r in rows[:MAX_OFFERED_PER_SKILL]}


def build_prompt(gap: list[str], offered: dict[int, LearningResource], weeks: int, hours_per_week: int) -> str:
    lines = [f"- id={r.id} skill={r.skill_name} title={r.title}" for r in offered.values()]
    body = (
        f"Group these skills and learning resources into a {weeks}-week study plan with about {hours_per_week} hours per week. "
        "Respond with JSON only: {\"weeks\": [{\"week\": 1, \"focus\": [skill names], \"resource_ids\": [ids from the list], "
        "\"suggestions\": [{\"skill\": name, \"title\": text}]}]}. Use only ids from the list. "
        f"Skills to learn, most important first: {', '.join(gap)}.\nRESOURCES:\n" + "\n".join(lines)
    )
    return redact_text(body)


def _validate_ai(raw: dict[str, Any], gap: list[str], offered: dict[int, LearningResource], weeks: int, hours_per_week: int, base: dict[str, Any]) -> dict[str, Any]:
    output = LLMPlanOutput.model_validate(raw)
    gap_set = set(gap)
    by_week: dict[int, dict[str, Any]] = {}
    used: set[int] = set()
    suggestion_count = 0
    for entry in output.weeks:
        if not 1 <= entry.week <= weeks:
            continue
        slot = by_week.setdefault(entry.week, {"week": entry.week, "focus": [], "hours": hours_per_week, "items": []})
        for name in entry.focus:
            if name in gap_set and name not in slot["focus"]:
                slot["focus"].append(name)
        for resource_id in entry.resource_ids:
            resource = offered.get(resource_id)
            if resource is None or resource_id in used:
                continue
            used.add(resource_id)
            slot["items"].append(_item(resource))
            if resource.skill_name not in slot["focus"]:
                slot["focus"].append(resource.skill_name)
        for suggestion in entry.suggestions:
            if suggestion.skill not in gap_set or not suggestion.title.strip() or suggestion_count >= MAX_SUGGESTIONS:
                continue
            suggestion_count += 1
            slot["items"].append(
                {"skill": suggestion.skill, "resource_id": None, "title": suggestion.title.strip()[:300], "url": None, "provider": None,
                 "type": None, "level": None, "is_free": None, "est_hours": None, "is_suggestion": True}
            )
    if not used:
        raise ValueError("no catalog resource in AI plan")
    planned = [by_week[w] for w in sorted(by_week) if by_week[w]["items"]]
    scheduled = {name for week in planned for name in week["focus"]}
    return {
        "weeks": planned,
        "gap_skills": gap,
        "uncovered_skills": base["uncovered_skills"],
        "deferred_skills": [name for name in base["gap_skills"] if name not in scheduled and name not in base["uncovered_skills"]],
    }


def _try_ai(provider: LLMProvider, prompt: str, gap: list[str], offered: dict[int, LearningResource], inputs: PlanInputs, base: dict[str, Any]) -> dict[str, Any] | None:
    try:
        raw = provider.complete_json(prompt, LLMPlanOutput.model_json_schema())
        return _validate_ai(raw, gap, offered, inputs.weeks, inputs.hours_per_week, base)
    except Exception as exc:  # timeouts, HTTP errors, invalid JSON or schema: fall back to the rules plan
        logger.warning("ai study plan degraded", extra={"parser": getattr(provider, "name", "unknown"), "error_class": type(exc).__name__})
        return None


def build_study_plan(
    db: Session,
    profile: ResumeProfile,
    inputs: PlanInputs,
    llm: LLMProvider | None = None,
    fallback: LLMProvider | None = None,
) -> tuple[str, dict[str, Any], str]:
    """Return (title, plan body, mode). The rules plan is always computed and is the fallback."""
    gap, title = resolve_gap(db, profile, inputs)
    catalog = load_catalog(db, gap, inputs.free_only)
    base = rules_plan(gap, catalog, inputs.weeks, inputs.hours_per_week)
    if inputs.use_ai and any(catalog.values()):
        offered = _offered(catalog)
        prompt = build_prompt([n for n in gap if catalog.get(n)], offered, inputs.weeks, inputs.hours_per_week)
        for provider in (llm, fallback):
            if provider is None:
                continue
            refined = _try_ai(provider, prompt, gap, offered, inputs, base)
            if refined is not None:
                return title, refined, "ai"
    return title, base, "rules"


def stored_inputs(inputs: PlanInputs) -> dict[str, Any]:
    return json.loads(json.dumps({
        "target_job_ids": inputs.target_job_ids,
        "target_role": inputs.target_role,
        "weeks": inputs.weeks,
        "hours_per_week": inputs.hours_per_week,
        "free_only": inputs.free_only,
        "use_ai": inputs.use_ai,
    }))
