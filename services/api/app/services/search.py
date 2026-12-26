from __future__ import annotations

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
from app.core.config import settings
from app.models import Job
from app.services.observability import emit_elasticsearch_index_failure, emit_elasticsearch_index_success

JOB_INDEX_NAME = "jobs-v1"
JOB_INDEX_MAPPING: dict[str, Any] = {
    "mappings": {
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
        }
    }
}


def get_elasticsearch_client() -> Elasticsearch:
    return Elasticsearch(settings.elasticsearch_url, request_timeout=2, retry_on_timeout=False, max_retries=0)


class JobSearchIndexer:
    def __init__(self, client: Elasticsearch | None = None) -> None:
        self.client = client or get_elasticsearch_client()

    def ensure_index(self) -> bool:
        labels = {"elasticsearch.index": JOB_INDEX_NAME}
        try:
            with capture_observed_span("elasticsearch.index.create", "db.elasticsearch", labels):
                if not self.client.indices.exists(index=JOB_INDEX_NAME):
                    self.client.indices.create(index=JOB_INDEX_NAME, **JOB_INDEX_MAPPING)
            return True
        except (ElasticsearchConnectionError, TransportError, RuntimeError) as exc:
            record_exception(exc, {"elasticsearch.index": JOB_INDEX_NAME})
            return False

    def index_job(self, job: Job) -> bool:
        try:
            with capture_observed_span("elasticsearch.index.job", "db.elasticsearch", {"elasticsearch.index": JOB_INDEX_NAME, "skillradar.jobs_indexed": 1}):
                self.ensure_index()
                self.client.index(index=JOB_INDEX_NAME, id=str(job.id), document=job_to_document(job))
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
            for job in jobs:
                if self.index_job(job):
                    indexed += 1
                else:
                    failed += 1
        return {"indexed": indexed, "failed": failed}

    def search_jobs(self, query: str | None = None, size: int = 25) -> list[dict[str, Any]]:
        labels = {"elasticsearch.index": JOB_INDEX_NAME, "skillradar.search_query_present": bool(query)}
        try:
            with capture_observed_span("elasticsearch.search.jobs", "db.elasticsearch", labels):
                body = {"query": {"multi_match": {"query": query, "fields": ["title^2", "description", "company", "skills"]}}} if query else {"query": {"match_all": {}}}
                response = self.client.search(index=JOB_INDEX_NAME, size=size, **body)
                hits = response.get("hits", {}).get("hits", []) if isinstance(response, dict) else []
                set_safe_labels({"skillradar.search_results_count": len(hits)})
            return [hit.get("_source", {}) for hit in hits]
        except (ElasticsearchConnectionError, TransportError, RuntimeError) as exc:
            emit_elasticsearch_index_failure(source=JOB_INDEX_NAME, error_type=exc.__class__.__name__, operation="search")
            record_exception(exc, {"elasticsearch.index": JOB_INDEX_NAME})
            return []

    def delete_job(self, job_id: int) -> bool:
        try:
            self.client.options(ignore_status=[404]).delete(index=JOB_INDEX_NAME, id=str(job_id))
            return True
        except (ElasticsearchConnectionError, NotFoundError, TransportError, RuntimeError):
            return False


def job_to_document(job: Job) -> dict[str, Any]:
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
