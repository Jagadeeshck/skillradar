"""Explainable job/resume matching. Rule-based; embeddings only credit related skill names."""

from __future__ import annotations

import logging
import math
from typing import Any, Protocol

from app.ai.base import AIProviderError
from app.core.config import settings
from app.models import Job

logger = logging.getLogger(__name__)

WEIGHTS = {"skills": 0.55, "role": 0.20, "seniority": 0.15, "location": 0.10}
RELATED_THRESHOLD = 0.80
RELATED_CREDIT = 0.5

SENIORITY_RANK = {
    "Graduate": 1,
    "Junior": 2,
    "Mid": 3,
    "Senior": 4,
    "Lead": 5,
    "Principal": 6,
    "Architect": 7,
}

ROLE_EQUIVALENTS = {
    "Search Engineering": "Search/Elasticsearch/OpenSearch",
    "AI/ML Engineering": "MLOps/AI Platform",
    "Software Engineering": "Backend Engineering",
}

_PRIORITY_EFFORT = {"high": "large", "medium": "medium", "low": "small"}
_PRIORITY_ORDER = {"high": 0, "medium": 1, "low": 2}


class Embedder(Protocol):
    def embed(self, texts: list[str]) -> list[list[float]]: ...


def get_embedder() -> Embedder | None:
    if not settings.match_use_embeddings:
        return None
    from app.ai.embeddings import SentenceTransformerEmbeddings

    return SentenceTransformerEmbeddings(settings.ai_embedding_model)


def _skill_weight(is_core: bool, is_required: bool) -> int:
    if is_core:
        return 3
    if is_required:
        return 2
    return 1


def _cosine(a: list[float], b: list[float]) -> float:
    dot = sum(x * y for x, y in zip(a, b, strict=False))
    norm = math.sqrt(sum(x * x for x in a)) * math.sqrt(sum(y * y for y in b))
    return dot / norm if norm else 0.0


def _related_skills(missing: list[str], resume_skills: list[str], embedder: Embedder) -> dict[str, str] | None:
    """Return {missing skill: closest resume skill} for cosine >= threshold, or None if embedding failed."""
    if not missing or not resume_skills:
        return {}
    try:
        # Only skill names are embedded, never resume text.
        vectors = embedder.embed([*missing, *resume_skills])
    except (AIProviderError, ImportError) as exc:
        logger.warning("match embeddings unavailable, using rules: %s", type(exc).__name__)
        return None
    missing_vecs, resume_vecs = vectors[: len(missing)], vectors[len(missing) :]
    related: dict[str, str] = {}
    for name, vec in zip(missing, missing_vecs, strict=False):
        best_score, best_name = 0.0, None
        for resume_name, resume_vec in zip(resume_skills, resume_vecs, strict=False):
            score = _cosine(vec, resume_vec)
            if score > best_score:
                best_score, best_name = score, resume_name
        if best_name is not None and best_score >= RELATED_THRESHOLD:
            related[name] = best_name
    return related


def explain_match(
    job: Job,
    resume_skills: set[str] | list[str],
    target_roles: list[str],
    seniority: str | None,
    embedder: Embedder | None = None,
) -> dict[str, Any]:
    resume_list = sorted(set(resume_skills))
    resume_lower = {name.lower() for name in resume_list}
    rows = [row for row in (job.skills or []) if row.skill]

    statuses: list[dict[str, Any]] = []
    for row in sorted(rows, key=lambda r: r.skill.name.lower()):
        matched = row.skill.name.lower() in resume_lower
        statuses.append(
            {
                "name": row.skill.name,
                "status": "matched" if matched else "missing",
                "is_core": bool(row.is_core),
                "is_required": bool(row.is_required),
                "weight": _skill_weight(bool(row.is_core), bool(row.is_required)),
                "related_to": None,
            }
        )

    mode = "rules"
    if embedder is not None:
        related = _related_skills([s["name"] for s in statuses if s["status"] == "missing"], resume_list, embedder)
        if related is not None:
            mode = "embeddings"
            for item in statuses:
                if item["status"] == "missing" and item["name"] in related:
                    item["status"] = "related"
                    item["related_to"] = related[item["name"]]

    low_confidence = not statuses
    if statuses:
        credit = {"matched": 1.0, "related": RELATED_CREDIT, "missing": 0.0}
        total = sum(s["weight"] for s in statuses)
        skill_score = sum(s["weight"] * credit[s["status"]] for s in statuses) / total
    else:
        skill_score = 0.5

    role_score = _role_match_score(job.role_family, target_roles)
    seniority_score = _seniority_match_score(job.seniority, seniority)
    location_score = _location_match_score(job.remote_policy)
    score = (
        WEIGHTS["skills"] * skill_score
        + WEIGHTS["role"] * role_score
        + WEIGHTS["seniority"] * seniority_score
        + WEIGHTS["location"] * location_score
    )
    score = round(min(max(score, 0.0), 1.0), 4)

    matched_names = {s["name"] for s in statuses if s["status"] == "matched"}
    missing_items = [s for s in statuses if s["status"] == "missing"]
    important = [s for s in missing_items if s["is_core"]] or [s for s in missing_items if s["is_required"]] or missing_items
    missing_skills = sorted(s["name"] for s in important)[:8]

    return {
        "score": score,
        "mode": mode,
        "low_confidence": low_confidence,
        "components": {
            "skills": {"score": round(skill_score, 4), "weight": WEIGHTS["skills"]},
            "role": {"score": role_score, "weight": WEIGHTS["role"]},
            "seniority": {"score": seniority_score, "weight": WEIGHTS["seniority"]},
            "location": {"score": location_score, "weight": WEIGHTS["location"]},
        },
        "skills": statuses,
        "matched_count": len(matched_names),
        "missing_count": len(missing_items),
        "missing_skills": missing_skills,
        "summary": _build_match_summary(job, matched_names, role_score, seniority_score, location_score),
        "role_score": role_score,
        "seniority_score": seniority_score,
    }


def build_action_plan(explanation: dict[str, Any]) -> tuple[list[dict[str, Any]], list[str]]:
    """Deterministic template plan: one entry per missing skill, plus role/seniority hints."""
    plan: list[dict[str, Any]] = []
    for item in explanation["skills"]:
        if item["status"] != "missing":
            continue
        priority = "high" if item["is_core"] else "medium" if item["is_required"] else "low"
        name = item["name"]
        reason = {
            "high": f"{name} is a core skill for this job and is not on your resume.",
            "medium": f"{name} is required for this job and is not on your resume.",
            "low": f"{name} is listed for this job and is not on your resume.",
        }[priority]
        plan.append(
            {
                "skill": name,
                "priority": priority,
                "reason": reason,
                "steps": [
                    f"Learn the fundamentals of {name}.",
                    f"Build a small project that uses {name}.",
                    f"Add the project and {name} evidence to your resume.",
                ],
                "effort": _PRIORITY_EFFORT[priority],
            }
        )
    plan.sort(key=lambda p: (_PRIORITY_ORDER[p["priority"]], p["skill"].lower()))
    other = _hint_actions(explanation["role_score"], explanation["seniority_score"])
    return plan, other


def _role_match_score(job_role: str | None, target_roles: list[str]) -> float:
    if not job_role or not target_roles:
        return 0.4
    normalized_job_role = ROLE_EQUIVALENTS.get(job_role, job_role)
    if normalized_job_role in target_roles:
        return 1.0
    if any(normalized_job_role.lower() in role.lower() or role.lower() in normalized_job_role.lower() for role in target_roles):
        return 0.75
    return 0.25


def _seniority_match_score(job_seniority: str | None, resume_seniority: str | None) -> float:
    if not job_seniority or not resume_seniority:
        return 0.6
    job_rank = _infer_seniority_rank(job_seniority)
    resume_rank = SENIORITY_RANK.get(resume_seniority, 3)
    distance = abs(job_rank - resume_rank)
    if distance == 0:
        return 1.0
    if distance == 1:
        return 0.75
    if distance == 2:
        return 0.45
    return 0.2


def _infer_seniority_rank(value: str) -> int:
    lowered = value.lower()
    for level, rank in SENIORITY_RANK.items():
        if level.lower() in lowered:
            return rank
    if "staff" in lowered:
        return SENIORITY_RANK["Principal"]
    return SENIORITY_RANK["Mid"]


def _location_match_score(remote_policy: str | None) -> float:
    if not remote_policy:
        return 0.6
    lowered = remote_policy.lower()
    if "remote" in lowered or "hybrid" in lowered:
        return 1.0
    return 0.55


def _build_match_summary(job: Job, overlap: set[str], role_score: float, seniority_score: float, location_score: float) -> str:
    skill_text = ", ".join(sorted(overlap)[:6]) if overlap else "limited direct skill overlap"
    role_text = "role family aligns" if role_score >= 0.75 else "role family may be adjacent"
    seniority_text = "seniority aligns" if seniority_score >= 0.75 else "seniority may need review"
    location_text = "remote/location compatible" if location_score >= 0.9 else "location compatibility is uncertain"
    return f"{job.title}: {skill_text}; {role_text}; {seniority_text}; {location_text}."


def _hint_actions(role_score: float, seniority_score: float) -> list[str]:
    actions: list[str] = []
    if role_score < 0.75:
        actions.append("Tailor the resume summary toward this role family before applying.")
    if seniority_score < 0.75:
        actions.append("Check the job seniority expectations and highlight scope, ownership, and impact accordingly.")
    return actions


def _build_recommended_actions(missing_skills: list[str], role_score: float, seniority_score: float) -> list[str]:
    actions: list[str] = []
    if missing_skills:
        actions.append(f"Prioritise evidence or upskilling for: {', '.join(missing_skills[:4])}.")
    actions.extend(_hint_actions(role_score, seniority_score))
    if not actions:
        actions.append("Apply with a tailored cover note referencing the strongest matching skills.")
    return actions


def score_recommendation(
    job: Job,
    resume_skills: set[str] | list[str],
    target_roles: list[str],
    seniority: str | None,
    embedder: Embedder | None = None,
    scorer: Any = None,
) -> dict[str, Any]:
    """Shape used by POST /recommendations/jobs. With a context_ranker.ResumeScorer, match_score is the context fit (no floor)."""
    explanation = explain_match(job, resume_skills, target_roles, seniority, embedder)
    if scorer is not None:
        context = scorer.score(job)
        notes = [*context.why_fits[:2], *context.why_not[:1]]
        return {
            "job": job,
            "match_score": context.fit,
            "match_summary": "; ".join(notes)[:500] if notes else explanation["summary"],
            "missing_skills": context.missing,
            "recommended_actions": _build_recommended_actions(context.missing, explanation["role_score"], explanation["seniority_score"]),
        }
    return {
        "job": job,
        "match_score": explanation["score"],
        "match_summary": explanation["summary"],
        "missing_skills": explanation["missing_skills"],
        "recommended_actions": _build_recommended_actions(
            explanation["missing_skills"], explanation["role_score"], explanation["seniority_score"]
        ),
    }
