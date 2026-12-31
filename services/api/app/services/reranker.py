"""Optional local cross-encoder reranker for the top of the fit list.
It reads a privacy-safe summary of the resume (role family, level, skills with years, recent role titles; no name, employer,
contact details or free text) against each job's title, family, must-haves and the start of its description. It never replaces
the context score: `blend_fit` mixes it in at a small weight and never lifts a capped job. Everything is optional: with
sentence-transformers missing, the setting off, a load failure or a timeout, callers keep the context scores unchanged.
"""
from __future__ import annotations
import logging
import math
from concurrent.futures import ThreadPoolExecutor
from concurrent.futures import TimeoutError as FutureTimeout
from functools import lru_cache
from typing import Protocol
from app.core.config import settings
from app.ai.embeddings import strip_html
from app.models import Job
from app.services.career_taxonomy import load_taxonomy
from app.services.context_common import level_label
from app.services.experience_profile import ExperienceProfile
from app.services.job_understanding import JobProfile
logger = logging.getLogger(__name__)
MAX_LENGTH = 256
DESCRIPTION_CHARS = 600
QUERY_SKILLS, QUERY_TITLES, DOC_SKILLS = 8, 3, 10
MIN_SHOW_FRACTION = 0.5  # the reranker never moves a job that is shown across the minimum-fit line
_pool = ThreadPoolExecutor(max_workers=1, thread_name_prefix="reranker")
class Reranker(Protocol):
    def rerank(self, pairs: list[tuple[str, str]]) -> list[float]: ...
def _sigmoid(value: float) -> float:
    return 1.0 / (1.0 + math.exp(-max(-30.0, min(30.0, value))))
def normalise(scores: list[float]) -> list[float]:
    """Scores into 0..1. A model that already outputs probabilities (all within 0..1) is left alone, raw logits go through a sigmoid."""
    if all(0.0 <= s <= 1.0 for s in scores):
        return [float(s) for s in scores]
    return [_sigmoid(float(s)) for s in scores]
class CrossEncoderReranker:
    def __init__(self, model: object) -> None:
        self._model = model
    def rerank(self, pairs: list[tuple[str, str]]) -> list[float]:
        if not pairs:
            return []
        raw = self._model.predict([list(pair) for pair in pairs], show_progress_bar=False)  # type: ignore[attr-defined]
        return normalise([float(s) for s in raw])
@lru_cache(maxsize=1)
def _load(model_name: str) -> CrossEncoderReranker | None:
    try:
        from sentence_transformers import CrossEncoder
        return CrossEncoderReranker(CrossEncoder(model_name, max_length=MAX_LENGTH))
    except Exception as exc:  # noqa: BLE001  (not installed, no model files, incompatible torch: all mean "no reranker")
        logger.warning("reranker unavailable: %s", type(exc).__name__)
        return None
def get_reranker() -> Reranker | None:
    """The shared reranker, or None when disabled, sentence-transformers is missing or the model cannot load."""
    return _load(settings.reranker_model) if settings.reranker_enabled else None
def build_query(profile: ExperienceProfile, titles: list[str]) -> str:
    """Role family, level, top skills with years of use and recent role titles. `titles` must already be cleaned (no employer)."""
    taxonomy = load_taxonomy()
    family = taxonomy.get(profile.primary_family) if profile.primary_family else None
    parts: list[str] = []
    level = level_label(profile.level, profile.track)
    if family:
        parts.append(f"{level + ' ' if level else ''}{family.label}")
    top = sorted(profile.skills.values(), key=lambda e: (-e.weighted_years, e.name))[:QUERY_SKILLS]
    if top:
        parts.append("skills: " + ", ".join(f"{e.name} {e.years:.0f} years" if e.years >= 1 else e.name for e in top))
    if titles:
        parts.append("recent roles: " + ", ".join(titles[:QUERY_TITLES]))
    return "; ".join(parts)
def build_document(job: Job, job_profile: JobProfile) -> str:
    taxonomy = load_taxonomy()
    families = [taxonomy.get(f).label for f in job_profile.families if taxonomy.get(f)]
    parts = [job.title or "", ", ".join(families), "must have: " + ", ".join(job_profile.must[:DOC_SKILLS]) if job_profile.must else "", strip_html(job.description)[:DESCRIPTION_CHARS]]
    return ". ".join(p for p in parts if p)
def rerank_with_timeout(reranker: Reranker, pairs: list[tuple[str, str]], timeout: float) -> list[float] | None:
    """Scores for the pairs, or None on timeout, an exception or a wrong-length answer (the caller then keeps the context scores)."""
    future = _pool.submit(reranker.rerank, pairs)
    try:
        scores = future.result(timeout=timeout)
    except FutureTimeout:
        future.cancel()
        logger.warning("reranker timed out after %.1fs", timeout)
        return None
    except Exception as exc:  # noqa: BLE001
        logger.warning("reranker failed: %s", type(exc).__name__)
        return None
    return list(scores) if len(scores) == len(pairs) else None
def blend_fit(fit: float, ceiling: float, capped: bool, score: float, weight: float) -> float:
    """(1 - w) * context + w * reranker. A capped job is never lifted, nothing goes above its ceiling, and a job shown at 50% or more stays there."""
    blended = (1.0 - weight) * fit + weight * min(max(score, 0.0), 1.0)
    blended = min(blended, fit) if capped else min(blended, max(ceiling, fit))
    if fit >= MIN_SHOW_FRACTION:
        blended = max(blended, MIN_SHOW_FRACTION)
    return round(max(0.0, min(blended, 1.0)), 4)
def warm_up() -> None:
    """Load the reranker and the search embedder so the first search is not slow. Run in a background thread."""
    from app.services.embeddings_runtime import get_search_embedder
    get_reranker()
    embedder = get_search_embedder()
    if embedder is not None:
        try:
            embedder.embed(["warm up"])
        except Exception as exc:  # noqa: BLE001
            logger.warning("embedder warm-up failed: %s", type(exc).__name__)
class LexicalOverlapReranker:
    """Deterministic stand-in for tests and `eval_matching --rerank` without --model: share of query words found in the document.
    It validates the blending pipeline only and says nothing about the real model."""
    def rerank(self, pairs: list[tuple[str, str]]) -> list[float]:
        out = []
        for query, document in pairs:
            words = {w for w in query.lower().replace(",", " ").replace(";", " ").split() if len(w) > 2}
            doc = set(document.lower().replace(",", " ").replace(".", " ").split())
            out.append(len(words & doc) / len(words) if words else 0.0)
        return out
def context_rerank(resume, jobs, reranker: Reranker, embedder=None, top_n: int | None = None, weight: float | None = None):  # type: ignore[no-untyped-def]
    """Evaluation entry point (ranker signature of matching_eval): context ranking, then the reranker blended into the top N."""
    from app.services.context_ranker import rank_jobs, resume_context
    from app.services.job_understanding import build_job_profile
    from app.services.semantic_profile import clean_title
    top_n = settings.reranker_top_n if top_n is None else top_n
    weight = settings.reranker_weight if weight is None else weight
    profile = resume_context(resume)
    ranked = rank_jobs(profile, jobs, embedder)
    top = ranked[:top_n]
    titles = list(dict.fromkeys(t for t in (clean_title(role.title) for role in profile.roles) if t))
    query = build_query(profile, titles)
    taxonomy = load_taxonomy()
    scores = reranker.rerank([(query, build_document(job, build_job_profile(job, taxonomy))) for job, _ in top]) if top and query else []
    if len(scores) != len(top):
        return [(job, score.fit) for job, score in ranked]
    blended = [(job, blend_fit(score.fit, score.ceiling, bool(score.caps), s, weight), score.raw) for (job, score), s in zip(top, scores, strict=True)]
    rest = [(job, score.fit, score.raw) for job, score in ranked[top_n:]]
    merged = sorted([*blended, *rest], key=lambda row: (-row[1], -row[2], row[0].id))
    return [(job, fit) for job, fit, _ in merged]
