"""Interview preparation content: topics, technical questions, STAR prompts, company summary and checklist.
Built from the job and company rows we hold, the bundled question bank and the user's own CV content. Company facts
come only from Company and Job rows. No network access and no model is needed.
"""
from __future__ import annotations
import json
from collections import Counter
from functools import lru_cache
from pathlib import Path
from typing import Any
from sqlalchemy import func
from sqlalchemy.orm import Session, selectinload
from app.core.config import settings
from app.models import Company, Job, JobSkill, Skill
BANK_PATH = Path(__file__).resolve().parent.parent / "data" / "interview_bank.json"
MAX_TOPICS = 8
MAX_TECHNICAL = 12
PER_SKILL = 2
MAX_COMPANY_SKILLS = 5
MAX_LOCATIONS = 5
MAX_COMPANY_JOBS = 500
JOB_CHECKLIST = (
    ("research_company", "Research the company: what it does, who its customers are and recent news"),
    ("review_job", "Re-read the job description and match each requirement to an example from your work"),
    ("star_stories", "Prepare 3 STAR stories (situation, task, action, result) from your own experience"),
    ("questions_to_ask", "Prepare questions to ask the interviewer about the team, the work and the next steps"),
    ("logistics", "Check logistics: time, place or video link, who you meet, documents to bring"),
)
ROLE_CHECKLIST = (
    ("review_role", "Review what the role usually asks for and match each skill to an example from your work"),
    JOB_CHECKLIST[2],
    JOB_CHECKLIST[3],
    JOB_CHECKLIST[4],
)
def _weight(is_core: bool, is_required: bool) -> int:
    return 3 if is_core else 2 if is_required else 1
@lru_cache(maxsize=1)
def load_bank() -> dict[str, Any]:
    return json.loads(BANK_PATH.read_text(encoding="utf-8"))
@lru_cache(maxsize=1)
def question_index() -> dict[str, dict[str, Any]]:
    """Every bank question by key, with kind 'technical' or 'behavioural'."""
    bank = load_bank()
    index: dict[str, dict[str, Any]] = {}
    for item in [*bank["technical"], *bank["generic"]]:
        index[item["key"]] = {**item, "kind": "technical"}
    for item in bank["behavioural"]:
        index[item["key"]] = {**item, "kind": "behavioural"}
    return index
def _technical_item(item: dict[str, Any], skill: str | None) -> dict[str, Any]:
    return {
        "key": item["key"],
        "skill": skill,
        "question": item["question"],
        "expected_points": [points[0] for points in item["expected_points"]],
    }
def select_technical(topics: list[dict[str, Any]], role_family: str | None) -> list[dict[str, Any]]:
    bank = load_bank()
    by_skill: dict[str, list[dict[str, Any]]] = {}
    for item in bank["technical"]:
        by_skill.setdefault(item["skill"], []).append(item)
    chosen: list[dict[str, Any]] = []
    for topic in topics:
        for item in by_skill.get(topic["skill"], [])[:PER_SKILL]:
            if len(chosen) < MAX_TECHNICAL:
                chosen.append(_technical_item(item, topic["skill"]))
    for item in bank["generic"]:
        if role_family and item["role_family"] == role_family and len(chosen) < MAX_TECHNICAL + 2:
            chosen.append(_technical_item(item, None))
    return chosen
def _entry_text(entry: dict[str, Any]) -> str:
    return " ".join([str(entry.get("title") or ""), *[str(b) for b in entry.get("bullets") or []]]).lower()
def behavioural_prompts(content: dict[str, Any]) -> list[dict[str, Any]]:
    """Each competency paired with the experience entry whose own words overlap its keywords most."""
    experience = [e for e in content.get("experience") or [] if e.get("title") or e.get("employer")]
    texts = [_entry_text(e) for e in experience]
    result = []
    for index, item in enumerate(load_bank()["behavioural"]):
        chosen: dict[str, Any] | None = None
        if experience:
            scores = [sum(1 for stem in item["keywords"] if stem in text) for text in texts]
            best = max(scores)
            position = scores.index(best) if best > 0 else index % len(experience)
            chosen = experience[position]
        prompt = item["prompt"]
        reference = None
        if chosen is not None:
            reference = {"title": chosen.get("title"), "employer": chosen.get("employer")}
            where = " at ".join(str(x) for x in (chosen.get("title"), chosen.get("employer")) if x)
            prompt += f" Think about your time as {where}."
        result.append({"key": item["key"], "competency": item["competency"], "prompt": prompt, "experience": reference})
    return result
def company_summary(db: Session, company: Company | None) -> dict[str, Any] | None:
    """Facts from the Company row and its open Job rows. Salary range only for a sample of min_salary_sample or more."""
    if company is None:
        return None
    jobs = (
        db.query(Job)
        .options(selectinload(Job.skills).selectinload(JobSkill.skill))
        .filter(Job.company_id == company.id, Job.status == "open")
        .order_by(Job.id.desc())
        .limit(MAX_COMPANY_JOBS)
        .all()
    )
    skills: Counter[str] = Counter()
    locations: Counter[str] = Counter()
    modes: Counter[str] = Counter()
    for job in jobs:
        skills.update({row.skill.name for row in job.skills if row.skill})
        place = ", ".join(x for x in (job.city, job.country) if x)
        if place:
            locations[place] += 1
        if job.work_mode:
            modes[job.work_mode] += 1
    priced = [j for j in jobs if (j.salary_min_annual is not None or j.salary_max_annual is not None) and j.currency]
    salary = None
    if priced:
        currency = Counter(j.currency for j in priced).most_common(1)[0][0]
        sample = [j for j in priced if j.currency == currency]
        if len(sample) >= settings.min_salary_sample:
            lows = [float(j.salary_min_annual) for j in sample if j.salary_min_annual is not None]
            highs = [float(j.salary_max_annual) for j in sample if j.salary_max_annual is not None]
            salary = {"min": min(lows) if lows else None, "max": max(highs) if highs else None, "currency": currency, "sample": len(sample)}
    return {
        "name": company.name,
        "website": company.website,
        "industry": company.industry,
        "hq_country": company.hq_country,
        "company_size": company.company_size,
        "open_jobs": len(jobs),
        "top_skills": [{"skill": name, "count": count} for name, count in sorted(skills.items(), key=lambda kv: (-kv[1], kv[0]))[:MAX_COMPANY_SKILLS]],
        "locations": [{"location": name, "count": count} for name, count in sorted(locations.items(), key=lambda kv: (-kv[1], kv[0]))[:MAX_LOCATIONS]],
        "work_modes": dict(sorted(modes.items())),
        "salary": salary,
    }
def _role_topics(db: Session, role: str) -> list[tuple[int, str]]:
    rows = (
        db.query(Skill.name, func.count(JobSkill.id))
        .join(JobSkill, JobSkill.skill_id == Skill.id)
        .join(Job, Job.id == JobSkill.job_id)
        .filter(Job.role_family == role, Job.status == "open")
        .group_by(Skill.name)
        .all()
    )
    return sorted(((int(count), name) for name, count in rows), key=lambda pair: (-pair[0], pair[1]))
def build_topics(db: Session, content: dict[str, Any], job: Job | None, role: str | None) -> list[dict[str, Any]]:
    have = {str(s).strip().lower() for s in content.get("skills") or []}
    if job is not None:
        ranked = sorted(
            {(_weight(bool(r.is_core), bool(r.is_required)), r.skill.name) for r in job.skills if r.skill},
            key=lambda pair: (-pair[0], pair[1]),
        )
    else:
        ranked = _role_topics(db, role or "")
        if not ranked:
            ranked = [(1, str(s)) for s in content.get("skills") or []]
    seen: set[str] = set()
    topics = []
    for weight, name in ranked:
        if name.lower() in seen:
            continue
        seen.add(name.lower())
        topics.append({"skill": name, "weight": weight, "user_has": name.lower() in have})
    return topics[:MAX_TOPICS]
def build_prep(db: Session, content: dict[str, Any], job: Job | None = None, target_role: str | None = None) -> tuple[str, dict[str, Any]]:
    """Return (title, content) for a job-based prep, or a role-based one when job is None."""
    topics = build_topics(db, content, job, target_role)
    role_family = job.role_family if job is not None else target_role
    checklist = JOB_CHECKLIST if job is not None else ROLE_CHECKLIST
    if job is not None:
        company = job.company.name if job.company else None
        title = f"Interview prep: {job.title}" + (f" at {company}" if company else "")
    else:
        title = f"Interview prep: {target_role}"
    prep = {
        "topics": topics,
        "technical": select_technical(topics, role_family),
        "behavioural": behavioural_prompts(content),
        "company_summary": company_summary(db, job.company) if job is not None else None,
        "checklist": [{"key": key, "label": label, "done": False} for key, label in checklist],
    }
    return title[:255], prep
