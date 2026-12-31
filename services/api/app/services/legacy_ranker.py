"""The ranking production used before the matching-quality work, callable without a database or Elasticsearch.
It is the evaluation baseline. Scoring is semantic_profile.score_job_fit, the same helper fit_jobs calls, so there is one implementation.
Candidate retrieval mirrors the production fallback: jobs sharing at least one skill with the resume, ordered by overlap count
(_skill_overlaphit_ids, in memory). With an embedder a semantic leg (top cosine over profile text vs job text) is fused by RRF,
as fit_jobs does with the Elasticsearch kNN leg.
"""
from __future__ import annotations
import math
from app.ai.embeddings import build_job_embedding_text
from app.models import Job, ResumeProfile
from app.services.hybrid_search import Embedder, rrf_fuse
from app.services.semantic_profile import CANDIDATE_POOL, _recency, build_semantic_profile, score_job_fit
def _cosine(a: list[float], b: list[float]) -> float:
    dot = sum(x * y for x, y in zip(a, b, strict=False))
    norm = math.sqrt(sum(x * x for x in a)) * math.sqrt(sum(y * y for y in b))
    return dot / norm if norm else 0.0
def skill_overlap_ranking(skills: list[str], jobs: list[Job], limit: int = CANDIDATE_POOL) -> list[int]:
    """In-memory equivalent of semantic_profile._skill_overlaphit_ids: any shared skill qualifies, most shared first, newest id first on ties."""
    lowered = {skill.lower() for skill in skills}
    hits: list[tuple[int, int]] = []
    for job in jobs:
        count = sum(1 for row in job.skills if row.skill and row.skill.name.lower() in lowered)
        if count:
            hits.append((count, job.id))
    hits.sort(key=lambda pair: (-pair[0], -pair[1]))
    return [job_id for _, job_id in hits[:limit]]
def legacy_rank(resume: ResumeProfile, jobs: list[Job], embedder: Embedder | None = None) -> list[tuple[Job, float]]:
    """Jobs best first with the production fit fraction (0.35..1.0), the order fit_jobs returns."""
    profile = build_semantic_profile(resume)
    by_id = {job.id: job for job in jobs}
    rankings: dict[str, list[int]] = {"keyword": skill_overlap_ranking(profile["skills"], jobs)}
    similarity: dict[int, float] = {}
    if embedder is not None and profile["text"] and jobs:
        vectors = embedder.embed([profile["text"], *[build_job_embedding_text(j.title, j.role_family, [r.skill.name for r in j.skills if r.skill], j.description) for j in jobs]])
        similarity = {job.id: _cosine(vectors[0], vec) for job, vec in zip(jobs, vectors[1:], strict=True)}
        rankings = {"semantic": sorted(similarity, key=lambda i: (-similarity[i], i))[:CANDIDATE_POOL], "keyword": rankings["keyword"]}
    scored: list[tuple[float, float, float, int, Job]] = []
    for job_id, _, _ in rrf_fuse(rankings):
        job = by_id[job_id]
        fit = score_job_fit(profile, resume, job, similarity.get(job_id))[0]
        scored.append((fit, similarity.get(job_id, -1.0), _recency(job), job.id, job))
    scored.sort(key=lambda item: (-item[0], -item[1], -item[2], item[3]))
    return [(item[4], item[0]) for item in scored]
