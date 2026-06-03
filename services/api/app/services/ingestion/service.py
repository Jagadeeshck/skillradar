from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

from sqlalchemy.orm import Session

from app.models import Company, IngestionRun, Job
from app.services.classifier import classify_job
from app.services.ingestion.base import JobFeedClient
from app.services.ingestion.greenhouse import GreenhouseClient
from app.services.ingestion.lever import LeverClient
from app.services.ingestion.remoteok import RemoteOKClient
from app.services.ingestion.schemas import NormalizedJob
from app.services.ingestion.utils import content_hash
from app.services.job_classification import apply_classification
from app.services.search import JobSearchIndexer

_CLIENTS: dict[str, type[JobFeedClient]] = {
    "greenhouse": GreenhouseClient,
    "lever": LeverClient,
    "remoteok": RemoteOKClient,
}


def run_ingestion(db: Session, source: str, config: dict[str, Any]) -> IngestionRun:
    normalized_source = source.strip().lower()
    run = IngestionRun(source=normalized_source, status="running", started_at=_utcnow())
    db.add(run)
    db.commit()
    db.refresh(run)

    try:
        client_cls = _CLIENTS.get(normalized_source)
        if client_cls is None:
            supported_sources = ", ".join(sorted(_CLIENTS))
            raise ValueError(f"Unsupported ingestion source '{source}'. Supported sources: {supported_sources}.")
        client = client_cls()
        jobs = client.fetch_jobs(config)
        run.jobs_found = len(jobs)
        indexer = JobSearchIndexer()

        for normalized_job in jobs:
            job, created = _upsert_job(db, normalized_job)
            db.flush()
            apply_classification(db, job, classify_job(job.title, job.description))
            db.flush()
            if created:
                run.jobs_created += 1
            else:
                run.jobs_updated += 1
            _safe_index_job(indexer, job)

        run.status = "completed"
        run.completed_at = _utcnow()
        db.commit()
    except Exception as exc:
        db.rollback()
        run = db.get(IngestionRun, run.id) or run
        run.status = "failed"
        run.completed_at = _utcnow()
        run.error_message = str(exc)[:2000]
        db.add(run)
        db.commit()
    db.refresh(run)
    return run


def _upsert_job(db: Session, normalized_job: NormalizedJob) -> tuple[Job, bool]:
    now = _utcnow()
    digest = content_hash(
        normalized_job.source,
        normalized_job.company_name,
        normalized_job.title,
        normalized_job.description,
    )
    existing = _find_existing_job(db, normalized_job, digest)
    company = _get_or_create_company(db, normalized_job.company_name)
    fields = {
        "company_id": company.id,
        "source": normalized_job.source,
        "external_job_id": normalized_job.external_job_id,
        "title": normalized_job.title,
        "description": normalized_job.description,
        "city": normalized_job.city,
        "country": normalized_job.country,
        "remote_policy": normalized_job.remote_policy,
        "seniority": normalized_job.seniority,
        "employment_type": normalized_job.employment_type,
        "salary_min": normalized_job.salary_min,
        "salary_max": normalized_job.salary_max,
        "currency": normalized_job.currency,
        "posted_date": normalized_job.posted_date,
        "status": "open",
        "apply_url": normalized_job.apply_url,
        "last_seen_at": now,
        "content_hash": digest,
    }
    if existing:
        for field, value in fields.items():
            setattr(existing, field, value)
        if existing.first_seen_at is None:
            existing.first_seen_at = now
        return existing, False

    job = Job(**fields, first_seen_at=now)
    db.add(job)
    return job, True


def _find_existing_job(db: Session, normalized_job: NormalizedJob, digest: str) -> Job | None:
    if normalized_job.external_job_id:
        existing = (
            db.query(Job)
            .filter(Job.source == normalized_job.source, Job.external_job_id == normalized_job.external_job_id)
            .first()
        )
        if existing:
            return existing
    return db.query(Job).filter(Job.content_hash == digest).first()


def _get_or_create_company(db: Session, name: str) -> Company:
    company = db.query(Company).filter(Company.name.ilike(name.strip())).first()
    if company:
        return company
    company = Company(name=name.strip())
    db.add(company)
    db.flush()
    return company


def _safe_index_job(indexer: JobSearchIndexer, job: Job) -> None:
    try:
        indexer.index_job(job)
    except Exception:
        # Search indexing should improve discovery when Elasticsearch is available, but feed persistence must not fail.
        return


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)
