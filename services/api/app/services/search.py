from __future__ import annotations

from datetime import date
from typing import Any

from elasticsearch import Elasticsearch
from elasticsearch.exceptions import ConnectionError as ElasticsearchConnectionError
from elasticsearch.exceptions import NotFoundError, TransportError

from app.core.config import settings
from app.models import Job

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
        try:
            if not self.client.indices.exists(index=JOB_INDEX_NAME):
                self.client.indices.create(index=JOB_INDEX_NAME, **JOB_INDEX_MAPPING)
            return True
        except (ElasticsearchConnectionError, TransportError):
            return False

    def index_job(self, job: Job) -> bool:
        try:
            self.ensure_index()
            self.client.index(index=JOB_INDEX_NAME, id=str(job.id), document=job_to_document(job))
            return True
        except (ElasticsearchConnectionError, TransportError):
            return False

    def delete_job(self, job_id: int) -> bool:
        try:
            self.client.options(ignore_status=[404]).delete(index=JOB_INDEX_NAME, id=str(job_id))
            return True
        except (ElasticsearchConnectionError, NotFoundError, TransportError):
            return False


def job_to_document(job: Job) -> dict[str, Any]:
    return {
        "title": job.title,
        "description": job.description,
        "company": job.company.name if job.company else None,
        "city": job.city,
        "country": job.country,
        "remote_policy": job.remote_policy,
        "role_family": job.role_family,
        "skills": [job_skill.skill.name for job_skill in job.skills if job_skill.skill],
        "skillradar_score": job.skillradar_score,
        "posted_date": _date_to_iso(job.posted_date),
    }


def _date_to_iso(value: date | None) -> str | None:
    return value.isoformat() if value else None
