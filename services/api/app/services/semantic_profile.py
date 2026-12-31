"""Semantic seeker profile and resume-aware job fit.

Only skills, titles, seniority and domains are embedded. Names, emails, employers, the file name and free text never are.
"""
from __future__ import annotations

import json
import logging
import re
from dataclasses import dataclass, field
from datetime import UTC, datetime, time
from functools import lru_cache
from pathlib import Path
from typing import Any

from sqlalchemy import func
from sqlalchemy.orm import Session

from app.ai.embeddings import build_profile_text
from app.models import AgentPreferences, Job, JobSkill, ResumeProfile, Skill, User
from app.services.apm_observability import capture_observed_span
from app.services.classifier import SKILL_CATALOG
from app.services.hybrid_search import Embedder, hit_ids, hit_scores, hydrate, real_only, rrf_fuse
from app.services.job_groups import group_duplicates
from app.services.matching import explain_match

logger = logging.getLogger(__name__)

ADJACENCY_FILE = Path(__file__).resolve().parent.parent / "data" / "role_adjacency.json"
ADJACENT_BOOST = 0.08
CANDIDATE_POOL = 100
# Fit calibration: blend rule-based explanation score with semantic similarity, then compress into [FIT_FLOOR, FIT_CAP].
# 1.0 is reserved for full coverage (every core/required skill matched and seniority fits).
EXPLANATION_WEIGHT = 0.75
FIT_FLOOR = 0.35
FIT_CAP = 0.97
FIT_CURVE = 1.5
FULL_COVERAGE_BONUS = 0.03
SIMILARITY_LOW, SIMILARITY_HIGH = 0.4, 0.8  # cosine range mapped to 0..1
_DOMAIN_BY_CATEGORY = {
    "Platform": "platform and devops",
    "Cloud": "cloud infrastructure",
    "Data": "data engineering",
    "Search": "search and relevance",
    "AI/ML": "machine learning",
    "Backend": "backend services",
    "Frontend": "frontend web",
}
# A title is only embedded when it reads like a role, which keeps names and other stray text out of the profile.
_ROLE_WORD = re.compile(
    r"\b(engineer|developer|architect|analyst|scientist|manager|administrator|consultant|specialist|designer|lead|sre|devops|"
    r"tester|sdet|programmer|technician|director|intern|researcher|officer|owner)\b",
    re.IGNORECASE,
)
_TITLE_CUT = re.compile(r"\s+(?:at|@|for|with)\s+|[,|(]|\s[-–—]\s")


@dataclass
class FitItem:
    job: Job
    fit: float
    why: list[str]
    missing: list[str]
    is_adjacent: bool
    adjacent_to: str | None
    match_type: str
    similarity: float | None = None
    locations: list[dict[str, Any]] = field(default_factory=list)


@dataclass
class FitResult:
    mode: str
    reason: str | None
    needs_resume: bool
    items: list[FitItem] = field(default_factory=list)


@lru_cache(maxsize=1)
def role_groups() -> list[dict[str, Any]]:
    return json.loads(ADJACENCY_FILE.read_text(encoding="utf-8"))["groups"]


def clean_title(value: str) -> str:
    """A job title without employer or other trailing context; titles containing an @ or digits are dropped."""
    title = _TITLE_CUT.split(value or "", maxsplit=1)[0].strip()
    ok = title and "@" not in title and not re.search(r"\d", title) and _ROLE_WORD.search(title)
    return title[:80] if ok else ""


def build_semantic_profile(resume: ResumeProfile, prefs: AgentPreferences | None = None) -> dict[str, Any]:
    skills = sorted({skill for skill in resume.extracted_skills or [] if skill})
    titles: list[str] = []
    for raw in [*(resume.titles or []), *(prefs.titles if prefs else [])]:
        title = clean_title(raw)
        if title and title.lower() not in {t.lower() for t in titles}:
            titles.append(title)
    domains = sorted({_DOMAIN_BY_CATEGORY[SKILL_CATALOG[skill][0]] for skill in skills if skill in SKILL_CATALOG and SKILL_CATALOG[skill][0] in _DOMAIN_BY_CATEGORY})
    for family in [*(resume.target_roles or []), *(prefs.role_families if prefs else [])]:
        if family and family not in domains:
            domains.append(family)
    profile = {
        "skills": skills,
        "seniority": resume.seniority,
        "titles": titles[:8],
        "years": resume.years_experience,
        "domains": domains,
        "preferred_countries": list(prefs.countries) if prefs else [],
        "preferred_cities": list(prefs.cities) if prefs else [],
        "work_modes": list(prefs.work_modes) if prefs else [],
    }
    profile["text"] = build_profile_text(skills, profile["titles"], resume.seniority, domains)
    return profile


def _groups_for(text: str | None, family: str | None) -> dict[str, str | None]:
    """Group name -> the role phrase that matched (None when matched by family only)."""
    lowered = (text or "").lower()
    found: dict[str, str | None] = {}
    for group in role_groups():
        role = next((r for r in sorted(group["roles"], key=len, reverse=True) if r in lowered), None)
        if role or (family and family in group["families"]):
            found[group["name"]] = role
    return found


def adjacency(profile: dict[str, Any], job: Job) -> tuple[bool, str | None]:
    """(is_adjacent, user role it is adjacent to). Same role in the same group is a direct match, not adjacent."""
    job_groups = _groups_for(job.title, job.role_family)
    for title in profile["titles"]:
        for name, role in _groups_for(title, None).items():
            if name in job_groups and role and job_groups[name] != role:
                return True, title
    return False, None


def _why(profile: dict[str, Any], job: Job, explanation: dict[str, Any], adjacent_to: str | None, legs: set[str]) -> list[str]:
    matched = [s["name"] for s in explanation["skills"] if s["status"] == "matched"]
    why: list[str] = []
    if matched:
        why.append("Matches your skills: " + ", ".join(matched[:5]) + ".")
    if adjacent_to:
        why.append(f"adjacent: {adjacent_to}. The role is close to your background.")
    elif job.role_family and job.role_family in profile["domains"]:
        why.append(f"{job.role_family} is one of your domains.")
    if explanation["seniority_score"] >= 0.75 and profile["seniority"]:
        why.append(f"Seniority fits ({profile['seniority']}).")
    if "semantic" in legs:
        why.append("Close in meaning to your overall profile.")
    return why or ["Related to your profile."]


def _skill_overlaphit_ids(db: Session, skills: list[str], limit: int, include_demo: bool = False) -> list[int]:
    if not skills:
        return []
    lowered = [skill.lower() for skill in skills]
    stmt = (
        db.query(JobSkill.job_id, func.count(JobSkill.id).label("hits"))
        .join(Skill, Skill.id == JobSkill.skill_id)
        .join(Job, Job.id == JobSkill.job_id)
        .filter(func.lower(Skill.name).in_(lowered), func.lower(Job.status) == "open")
    )
    rows = (
        real_only(stmt, include_demo)
        .group_by(JobSkill.job_id)
        .order_by(func.count(JobSkill.id).desc(), JobSkill.job_id.desc())
        .limit(limit)
        .all()
    )
    return [row.job_id for row in rows]


def _lexical_request(profile: dict[str, Any], window: int) -> dict[str, Any]:
    should: list[dict[str, Any]] = [{"term": {"skills": {"value": skill, "case_insensitive": True}}} for skill in profile["skills"]]
    should += [{"match": {"title": {"query": title, "boost": 2.0}}} for title in profile["titles"]]
    return {"query": {"bool": {"should": should, "minimum_should_match": 1}}, "size": window, "_source": False}


def calibrate_fit(explanation: dict[str, Any], similarity: float | None, adjacent: bool) -> float:
    """Fit in [FIT_FLOOR, 1.0]. Monotone in the blended score; 1.0 only for full skill coverage with a fitting seniority."""
    base = explanation["score"]
    if similarity is not None:
        sem = min(max((similarity - SIMILARITY_LOW) / (SIMILARITY_HIGH - SIMILARITY_LOW), 0.0), 1.0)
        base = EXPLANATION_WEIGHT * base + (1 - EXPLANATION_WEIGHT) * sem
    fit = FIT_FLOOR + (FIT_CAP - FIT_FLOOR) * min(max(base, 0.0), 1.0) ** FIT_CURVE
    if adjacent:
        fit += ADJACENT_BOOST
    statuses = explanation["skills"]
    needed = [s for s in statuses if s["is_core"] or s["is_required"]] or statuses
    if needed and all(s["status"] == "matched" for s in needed) and explanation["seniority_score"] >= 0.75:
        return round(min(1.0, fit + FULL_COVERAGE_BONUS), 4)
    return round(min(fit, FIT_CAP), 4)
def score_job_fit(profile: dict[str, Any], resume: ResumeProfile, job: Job, similarity: float | None) -> tuple[float, dict[str, Any], bool, str | None]:
    """The production per-job scoring step: (fit in [FIT_FLOOR, 1.0], explanation, is_adjacent, adjacent_to). Shared with legacy_ranker."""
    explanation = explain_match(job, profile["skills"], list(resume.target_roles or []), resume.seniority)
    adjacent, adjacent_to = adjacency(profile, job)
    return calibrate_fit(explanation, similarity, adjacent), explanation, adjacent, adjacent_to
def _recency(job: Job) -> float:
    if job.posted_date:
        return datetime.combine(job.posted_date, time.min, tzinfo=UTC).timestamp()
    created = job.created_at
    if created is None:
        return 0.0
    return (created if created.tzinfo else created.replace(tzinfo=UTC)).timestamp()
def fit_jobs(db: Session, user: User, limit: int = 20, es: Any = None, embedder: Embedder | None = None, include_demo: bool = False) -> FitResult:
    """Jobs that fit the caller's own latest resume. Reads only that user's rows. Real jobs only unless include_demo."""
    resume = (
        db.query(ResumeProfile)
        .filter(ResumeProfile.owner_user_id == user.id)
        .order_by(ResumeProfile.created_at.desc(), ResumeProfile.id.desc())
        .first()
    )
    if resume is None:
        return FitResult("keyword", "needs_resume", True)
    prefs = db.query(AgentPreferences).filter(AgentPreferences.user_id == user.id).first()
    profile = build_semantic_profile(resume, prefs)
    rankings: dict[str, list[int]] = {}
    similarity: dict[int, float] = {}
    mode, reason = "keyword", None
    with capture_observed_span("search.fit_jobs", "skillradar.search", {"skillradar.profile_text_length": len(profile["text"])}):
        if es is not None and embedder is not None and profile["text"]:
            try:
                index = es.read_index()
                vector = embedder.embed([profile["text"]])[0]
                knn = {"field": "embedding", "query_vector": list(vector), "k": CANDIDATE_POOL, "num_candidates": CANDIDATE_POOL * 3}
                knn_response = es.client.search(index=index, knn=knn, size=CANDIDATE_POOL, _source=False)
                semantic = hit_ids(knn_response)
                similarity = {job_id: 2 * score - 1 for job_id, score in hit_scores(knn_response).items()}  # ES kNN score is (1 + cosine) / 2
                lexical = hit_ids(es.client.search(index=index, **_lexical_request(profile, CANDIDATE_POOL)))
                if semantic:
                    rankings = {"semantic": semantic, "keyword": lexical}
                    mode = "hybrid"
                else:
                    reason = "index_has_no_vectors"
            except Exception as exc:
                logger.warning("fit retrieval unavailable: %s", type(exc).__name__)
                reason = "semantic_failed"
        elif embedder is None:
            reason = "semantic_unavailable"
        if mode == "keyword":
            rankings = {"keyword": _skill_overlaphit_ids(db, profile["skills"], CANDIDATE_POOL, include_demo)}
        fused = rrf_fuse(rankings)
        jobs = hydrate(db, [item for item, _, _ in fused], include_demo)
        items: list[FitItem] = []
        for job_id, _, legs in fused:
            job = jobs.get(job_id)
            if job is None:
                continue
            fit, explanation, adjacent, adjacent_to = score_job_fit(profile, resume, job, similarity.get(job_id))
            kind = "both" if legs == {"semantic", "keyword"} else "semantic" if legs == {"semantic"} else "keyword"
            items.append(FitItem(job, fit, _why(profile, job, explanation, adjacent_to, legs), explanation["missing_skills"], adjacent, adjacent_to, kind, similarity.get(job_id)))
        items.sort(key=lambda item: (-item.fit, -(item.similarity if item.similarity is not None else -1.0), -_recency(item.job), item.job.id))
        grouped = group_duplicates(items)
        for item, locations in grouped:
            item.locations = locations
        items = [item for item, _ in grouped]
    logger.info("job fit", extra={"ecs": {"event": {"action": "job_fit"}, "skillradar": {"search_mode": mode, "search_results": len(items)}}})
    return FitResult(mode, reason, False, items[:limit])
