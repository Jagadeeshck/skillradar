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

from sqlalchemy import func, or_
from sqlalchemy.orm import Session

from app.ai.embeddings import build_profile_text
from app.models import AgentPreferences, Job, JobSkill, ResumeProfile, Skill, User
from app.services.apm_observability import capture_observed_span
from app.services.career_preferences import list_preferences
from app.services.career_taxonomy import load_taxonomy
from app.services.classifier import SKILL_CATALOG
from app.services.context_ranker import RelatedSkills, score_job_for_resume
from app.services.experience_profile import ExperienceProfile, build_experience_profile
from app.services.fit_scale import to_percent
from app.services.hybrid_search import Embedder, hit_ids, hit_scores, hydrate, real_only, rrf_fuse
from app.services.job_feedback import load_signal
from app.services.job_groups import group_duplicates
from app.services.job_understanding import build_job_profile
from app.services.matching import explain_match, get_embedder
from app.services.reranker import blend_fit, build_document, build_query, get_reranker, rerank_with_timeout
from app.core.config import settings

logger = logging.getLogger(__name__)

ADJACENCY_FILE = Path(__file__).resolve().parent.parent / "data" / "role_adjacency.json"
ADJACENT_BOOST = 0.08
CANDIDATE_POOL = 100
CONTEXT_POOL = 200  # per retrieval leg for the context scorer; the old pool stays for the legacy baseline
MIN_SHOW = 50  # percent: jobs scoring below this are not returned
STRONG_FIT = 70  # percent
FEW_STRONG = 5
MIN_CORE_OVERLAP = 2  # SQL fallback: a job without a role-family title needs this many shared skills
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
    why_not: list[str] = field(default_factory=list)
    components: dict[str, float] = field(default_factory=dict)
    level: str = "good"
    raw: float = 0.0
    ceiling: float = 1.0
    capped: bool = False


@dataclass
class FitResult:
    mode: str
    reason: str | None
    needs_resume: bool
    items: list[FitItem] = field(default_factory=list)
    strong_count: int = 0
    message: str | None = None
    reranked: bool = False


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


def _skill_overlaphit_ids(db: Session, skills: list[str], limit: int, include_demo: bool = False, min_hits: int = 1) -> list[int]:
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
        .having(func.count(JobSkill.id) >= min_hits)
        .order_by(func.count(JobSkill.id).desc(), JobSkill.job_id.desc())
        .limit(limit)
        .all()
    )
    return [row.job_id for row in rows]


def _family_patterns(exp: ExperienceProfile) -> list[str]:
    """Job title phrases of the candidate's primary and secondary role families."""
    taxonomy = load_taxonomy()
    out: list[str] = []
    for family_id in exp.families():
        family = taxonomy.get(family_id)
        for pattern in (family.job_title_patterns if family else ()):
            if pattern not in out:
                out.append(pattern)
    return out


def _context_lexical_request(exp: ExperienceProfile, window: int) -> dict[str, Any] | None:
    """Lexical leg: core terms of the candidate's main family that her roles evidence, and that family's job titles. Never any-skill OR."""
    taxonomy = load_taxonomy()
    should: list[dict[str, Any]] = []
    primary = taxonomy.get(exp.primary_family) if exp.primary_family else None
    core_names = [t.name for t in primary.core_terms] if primary else []
    evidenced = [name for name in core_names if name in exp.skills] or [name for name in exp.skills if not primary][:8]
    should += [{"term": {"skills": {"value": name, "case_insensitive": True}}} for name in evidenced]
    should += [{"match_phrase": {"title": {"query": pattern, "boost": 2.0}}} for pattern in _family_patterns(exp)]
    if not should:
        return None
    return {"query": {"bool": {"should": should, "minimum_should_match": 1}}, "size": window, "_source": False}


def _family_title_ids(db: Session, patterns: list[str], limit: int, include_demo: bool = False) -> list[int]:
    if not patterns:
        return []
    stmt = db.query(Job.id).filter(func.lower(Job.status) == "open", or_(*[Job.title.ilike(f"%{p}%") for p in patterns]))
    return [row.id for row in real_only(stmt, include_demo).order_by(Job.id.desc()).limit(limit).all()]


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
def _few_strong_message(strong: int) -> str | None:
    if strong >= FEW_STRONG:
        return None
    noun = "job fits" if strong == 1 else "jobs fit"
    return f"Few strong matches: only {strong} {noun} your experience well right now"


def _order(item: FitItem) -> tuple[float, float, float, int]:
    return (-item.fit, -item.raw, -_recency(item.job), item.job.id)
def _apply_reranker(items: list[FitItem], experience: ExperienceProfile, job_profiles: dict[int, Any]) -> bool:
    """Blend the local reranker into the top N (already sorted by context score). Returns False, with scores untouched, when it is off or fails."""
    reranker = get_reranker()
    top = items[: max(0, settings.reranker_top_n)]
    if reranker is None or not top:
        return False
    titles = [t for t in (clean_title(role.title) for role in experience.roles) if t]
    query = build_query(experience, list(dict.fromkeys(titles)))
    if not query:
        return False
    pairs = [(query, build_document(item.job, job_profiles[item.job.id])) for item in top]
    scores = rerank_with_timeout(reranker, pairs, settings.reranker_timeout_seconds)
    if scores is None:
        return False
    for item, score in zip(top, scores, strict=True):
        item.fit = blend_fit(item.fit, item.ceiling, item.capped, score, settings.reranker_weight)
    return True
def fit_jobs(db: Session, user: User, limit: int = 20, es: Any = None, embedder: Embedder | None = None, include_demo: bool = False) -> FitResult:
    """Jobs that fit the caller's own latest resume, scored by the context ranker (work history, level, must-haves).
    Reads only that user's rows. Real jobs only unless include_demo. Jobs under MIN_SHOW percent are dropped, never padded in."""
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
    experience = build_experience_profile(resume)  # in memory only, never stored or logged
    states = list_preferences(db, user.id)
    feedback = load_signal(db, user.id)
    if feedback is not None:
        feedback.bind(experience)
    rankings: dict[str, list[int]] = {}
    similarity: dict[int, float] = {}
    mode, reason = "keyword", None
    with capture_observed_span("search.fit_jobs", "skillradar.search", {"skillradar.profile_text_length": len(profile["text"])}):
        if es is not None and embedder is not None and profile["text"]:
            try:
                index = es.read_index()
                vector = embedder.embed([profile["text"]])[0]
                knn = {"field": "embedding", "query_vector": list(vector), "k": CONTEXT_POOL, "num_candidates": CONTEXT_POOL * 3}
                knn_response = es.client.search(index=index, knn=knn, size=CONTEXT_POOL, _source=False)
                semantic = hit_ids(knn_response)
                similarity = {job_id: 2 * score - 1 for job_id, score in hit_scores(knn_response).items()}  # ES kNN score is (1 + cosine) / 2
                request = _context_lexical_request(experience, CONTEXT_POOL)
                lexical = hit_ids(es.client.search(index=index, **request)) if request else []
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
            by_title = _family_title_ids(db, _family_patterns(experience), CONTEXT_POOL, include_demo)
            overlap = _skill_overlaphit_ids(db, profile["skills"], CONTEXT_POOL, include_demo, MIN_CORE_OVERLAP)
            rankings = {"keyword": list(dict.fromkeys([*by_title, *overlap]))}
        fused = rrf_fuse(rankings)
        jobs = hydrate(db, [item for item, _, _ in fused], include_demo)
        taxonomy = load_taxonomy()
        related = RelatedSkills(get_embedder(), experience.listed | frozenset(experience.skills))
        items: list[FitItem] = []
        job_profiles: dict[int, Any] = {}
        for job_id, _, legs in fused:
            job = jobs.get(job_id)
            if job is None:
                continue
            job_profile = build_job_profile(job, taxonomy)
            job_profiles[job_id] = job_profile
            score = score_job_for_resume(experience, job_profile, prefs, states, related, taxonomy, feedback)
            if score.excluded or score.percent < MIN_SHOW:
                continue
            adjacent, adjacent_to = adjacency(profile, job)
            kind = "both" if legs == {"semantic", "keyword"} else "semantic" if legs == {"semantic"} else "keyword"
            items.append(FitItem(
                job, score.fit, score.why_fits or ["Related to your profile."], score.missing, adjacent, adjacent_to, kind, similarity.get(job_id),
                why_not=score.why_not, components=score.components, level=score.level, raw=score.raw, ceiling=score.ceiling, capped=bool(score.caps),
            ))
        items.sort(key=_order)
        reranked = _apply_reranker(items, experience, job_profiles)
        if reranked:
            items.sort(key=_order)
        grouped = group_duplicates(items)
        for item, locations in grouped:
            item.locations = locations
        items = [item for item, _ in grouped]
    strong = sum(1 for item in items if to_percent(item.fit) >= STRONG_FIT)
    logger.info("job fit", extra={"ecs": {"event": {"action": "job_fit"}, "skillradar": {"search_mode": mode, "search_results": len(items), "strong_matches": strong}}})
    return FitResult(mode, reason, False, items[:limit], strong, _few_strong_message(strong), reranked)
