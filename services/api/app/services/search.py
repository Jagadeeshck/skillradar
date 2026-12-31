from __future__ import annotations

import logging
from datetime import date
from typing import Any

try:
    from elasticsearch import Elasticsearch
    from elasticsearch.exceptions import ConnectionError as ElasticsearchConnectionError
    from elasticsearch.exceptions import NotFoundError, TransportError
except Exception:  # pragma: no cover - keeps local tests importable when optional client is absent
    class Elasticsearch:  # type: ignore[no-redef]
        def __init__(self, *args: Any, **kwargs: Any) -> None:
            raise RuntimeError("elasticsearch package is not installed")

    ElasticsearchConnectionError = RuntimeError  # type: ignore[assignment]
    NotFoundError = RuntimeError  # type: ignore[assignment]
    TransportError = RuntimeError  # type: ignore[assignment]

from app.services.apm_observability import capture_observed_span, record_exception, set_safe_labels
from app.ai.embeddings import build_job_embedding_text
from app.core.config import settings
from app.models import Job
from app.services.observability import emit_elasticsearch_index_failure, emit_elasticsearch_index_success

logger = logging.getLogger(__name__)
JOB_INDEX_V1 = "jobs-v1"
JOB_INDEX_V2 = "jobs-v2"
JOB_ALIAS = "jobs"
JOB_INDEX_NAME = JOB_INDEX_V2  # writes always go to the newest index; reads use the alias (see JobSearchIndexer.read_index)
EMBED_BATCH = 64
_UNSET: Any = object()
JOB_INDEX_MAPPING: dict[str, Any] = {
    "mappings": {
        # Vectors are only needed for kNN, so they are not returned with hits.
        "_source": {"excludes": ["embedding"]},
        "properties": {
            "title": {"type": "text", "fields": {"keyword": {"type": "keyword"}}},
            "description": {"type": "text"},
            "company": {"type": "keyword"},
            "city": {"type": "keyword"},
            "country": {"type": "keyword"},
            "remote_policy": {"type": "keyword"},
            "country_code": {"type": "keyword"},
            "region": {"type": "keyword"},
            "work_mode": {"type": "keyword"},
            "employment_type": {"type": "keyword"},
            "salary_min_annual": {"type": "float"},
            "salary_max_annual": {"type": "float"},
            "role_family": {"type": "keyword"},
            "skills": {"type": "keyword"},
            "skillradar_score": {"type": "integer"},
            "posted_date": {"type": "date"},
            "embedding": {"type": "dense_vector", "dims": settings.search_embedding_dim, "index": True, "similarity": "cosine"},
        }
    }
}


def get_elasticsearch_client() -> Elasticsearch:
    return Elasticsearch(settings.elasticsearch_url, request_timeout=2, retry_on_timeout=False, max_retries=0)


class JobSearchIndexer:
    def __init__(self, client: Elasticsearch | None = None, embedder: Any = _UNSET) -> None:
        self.client = client or get_elasticsearch_client()
        self._embedder = embedder

    @property
    def embedder(self) -> Any:
        if self._embedder is _UNSET:
            from app.services.embeddings_runtime import get_search_embedder

            self._embedder = get_search_embedder()
        return self._embedder

    def read_index(self) -> str:
        """The alias 'jobs' once the reindex swapped it in, else the legacy jobs-v1 index."""
        return JOB_ALIAS if self.client.indices.exists_alias(name=JOB_ALIAS) else JOB_INDEX_V1

    def embed_jobs(self, jobs: list[Job]) -> list[list[float] | None]:
        """One vector per job, or None for every job when there is no embedder or embedding fails (indexing continues without vectors)."""
        embedder = self.embedder
        if embedder is None or not jobs:
            return [None] * len(jobs)
        try:
            vectors = embedder.embed([job_embedding_text(job) for job in jobs])
        except Exception as exc:  # embedding must never block indexing
            logger.warning("job embedding unavailable, indexing without vectors: %s", type(exc).__name__)
            return [None] * len(jobs)
        return [list(vector) for vector in vectors]

    def bulk_index(self, jobs: list[Job]) -> dict[str, int]:
        """Index many jobs with one _bulk request; used by the reindex command."""
        if not jobs:
            return {"indexed": 0, "failed": 0}
        operations: list[dict[str, Any]] = []
        for job, vector in zip(jobs, self.embed_jobs(jobs), strict=True):
            operations.append({"index": {"_index": JOB_INDEX_NAME, "_id": str(job.id)}})
            operations.append(job_to_document(job, vector))
        response = self.client.bulk(operations=operations)
        try:
            items = response["items"]
        except (KeyError, TypeError):
            items = []
        failed = sum(1 for item in items if (item.get("index") or {}).get("error"))
        return {"indexed": len(jobs) - failed, "failed": failed}

    def ensure_index(self) -> bool:
        labels = {"elasticsearch.index": JOB_INDEX_NAME}
        try:
            with capture_observed_span("elasticsearch.index.create", "db.elasticsearch", labels):
                if not self.client.indices.exists(index=JOB_INDEX_NAME):
                    self.client.indices.create(index=JOB_INDEX_NAME, **JOB_INDEX_MAPPING)
                # Fresh install: no legacy jobs-v1 to migrate, so point the read alias at jobs-v2 now.
                # Installs that still have jobs-v1 keep reading it until reindex_jobs verifies counts and swaps.
                if not self.client.indices.exists_alias(name=JOB_ALIAS) and not self.client.indices.exists(index=JOB_INDEX_V1):
                    self.client.indices.update_aliases(actions=[{"add": {"index": JOB_INDEX_NAME, "alias": JOB_ALIAS}}])
            return True
        except (ElasticsearchConnectionError, TransportError, RuntimeError) as exc:
            record_exception(exc, {"elasticsearch.index": JOB_INDEX_NAME})
            return False

    def index_job(self, job: Job, vector: list[float] | None | Any = _UNSET) -> bool:
        if vector is _UNSET:
            vector = self.embed_jobs([job])[0]
        try:
            with capture_observed_span("elasticsearch.index.job", "db.elasticsearch", {"elasticsearch.index": JOB_INDEX_NAME, "skillradar.jobs_indexed": 1}):
                self.ensure_index()
                self.client.index(index=JOB_INDEX_NAME, id=str(job.id), document=job_to_document(job, vector))
            emit_elasticsearch_index_success(
                company=job.company.name if job.company else None,
                role_family=job.role_family,
                skillradar_score=job.skillradar_score,
                skills_count=len(job.skills or []),
                source=JOB_INDEX_NAME,
                jobs_indexed=1,
            )
            return True
        except (ElasticsearchConnectionError, TransportError, RuntimeError) as exc:
            emit_elasticsearch_index_failure(
                company=job.company.name if job.company else None,
                role_family=job.role_family,
                source=JOB_INDEX_NAME,
                error_type=exc.__class__.__name__,
            )
            record_exception(exc, {"elasticsearch.index": JOB_INDEX_NAME})
            return False

    def index_jobs(self, jobs: list[Job]) -> dict[str, int]:
        indexed = 0
        failed = 0
        with capture_observed_span("elasticsearch.index.batch", "db.elasticsearch", {"elasticsearch.index": JOB_INDEX_NAME, "skillradar.jobs_indexed": len(jobs)}):
            for start in range(0, len(jobs), EMBED_BATCH):
                batch = jobs[start : start + EMBED_BATCH]
                for job, vector in zip(batch, self.embed_jobs(batch), strict=True):
                    if self.index_job(job, vector):
                        indexed += 1
                    else:
                        failed += 1
        return {"indexed": indexed, "failed": failed}

    def search_jobs(self, query: str | None = None, size: int = 25) -> list[dict[str, Any]]:
        labels = {"elasticsearch.index": JOB_ALIAS, "skillradar.search_query_present": bool(query)}
        try:
            with capture_observed_span("elasticsearch.search.jobs", "db.elasticsearch", labels):
                body = {"query": {"multi_match": {"query": query, "fields": ["title^2", "description", "company", "skills"]}}} if query else {"query": {"match_all": {}}}
                response = self.client.search(index=self.read_index(), size=size, **body)
                hits = response.get("hits", {}).get("hits", []) if isinstance(response, dict) else []
                set_safe_labels({"skillradar.search_results_count": len(hits)})
            return [hit.get("_source", {}) for hit in hits]
        except (ElasticsearchConnectionError, TransportError, RuntimeError) as exc:
            emit_elasticsearch_index_failure(source=JOB_INDEX_NAME, error_type=exc.__class__.__name__, operation="search")
            record_exception(exc, {"elasticsearch.index": JOB_INDEX_NAME})
            return []

    def delete_job(self, job_id: int) -> bool:
        try:
            client = self.client.options(ignore_status=[404])
            client.delete(index=JOB_INDEX_NAME, id=str(job_id))
            if self.client.indices.exists(index=JOB_INDEX_V1):
                client.delete(index=JOB_INDEX_V1, id=str(job_id))
            return True
        except (ElasticsearchConnectionError, NotFoundError, TransportError, RuntimeError):
            return False


def job_embedding_text(job: Job) -> str:
    skills = [row.skill.name for row in sorted(job.skills or [], key=lambda r: (not r.is_core, r.skill.name if r.skill else "")) if row.skill]
    return build_job_embedding_text(job.title, job.role_family, skills, job.description)
def job_to_document(job: Job, embedding: list[float] | None = None) -> dict[str, Any]:
    document = _base_document(job)
    if embedding is not None:
        document["embedding"] = embedding  # only the vector is stored, never the embedding input text
    return document
def _base_document(job: Job) -> dict[str, Any]:
    return {
        "title": job.title,
        "description": job.description,
        "company": job.company.name if job.company else None,
        "city": job.city,
        "country": job.country,
        "remote_policy": job.remote_policy,
        "country_code": job.country_code,
        "region": job.region,
        "work_mode": job.work_mode,
        "employment_type": job.employment_type,
        "salary_min_annual": float(job.salary_min_annual) if job.salary_min_annual is not None else None,
        "salary_max_annual": float(job.salary_max_annual) if job.salary_max_annual is not None else None,
        "role_family": job.role_family,
        "skills": [job_skill.skill.name for job_skill in job.skills if job_skill.skill],
        "skillradar_score": job.skillradar_score,
        "posted_date": _date_to_iso(job.posted_date),
    }


def _date_to_iso(value: date | None) -> str | None:
    return value.isoformat() if value else None
