from __future__ import annotations

import time
from datetime import datetime, timezone
from typing import Any

from sqlalchemy.orm import Session

from app.models import Company, IngestionRun, Job, JobSource
from app.services.apm_observability import capture_observed_span, record_exception, set_custom_context, set_safe_labels, set_transaction_name
from app.services.classifier import classify_job
from app.services.ingestion.base import JobFeedClient
from app.services.ingestion.greenhouse import GreenhouseClient
from app.services.ingestion.lever import LeverClient
from app.services.ingestion.providers import PROVIDER_REGISTRY
from app.services.ingestion.providers._compat import ExistingClientProvider, to_legacy_job
from app.services.ingestion.providers.base import JobSourceProvider
from app.services.ingestion.providers.global_banks_watchlist import source_seed_rows
from app.services.ingestion.remoteok import RemoteOKClient
from app.services.ingestion.schemas import NormalizedJob
from app.services.ingestion.utils import content_hash
from app.services.job_classification import apply_classification
from app.services.observability import (
    emit_ingestion_dedupe_completed,
    emit_ingestion_index_completed,
    emit_ingestion_parse_completed,
    emit_ingestion_persist_completed,
    emit_ingestion_provider_fetch_completed,
    emit_ingestion_provider_fetch_started,
    emit_ingestion_run_completed,
    emit_ingestion_run_failed,
    emit_ingestion_run_started,
    emit_ingestion_source_failed,
)
from app.services.search import JOB_INDEX_NAME, JobSearchIndexer

_CLIENTS: dict[str, type[JobFeedClient]] = {
    "greenhouse": GreenhouseClient,
    "lever": LeverClient,
    "remoteok": RemoteOKClient,
}


def run_ingestion(db: Session, source: str, config: dict[str, Any]) -> IngestionRun:
    started = time.perf_counter()
    normalized_source = source.strip().lower()
    provider_name = str(config.get("provider") or normalized_source).strip().lower()
    run = IngestionRun(source=normalized_source, status="running", started_at=_utcnow())
    db.add(run)
    db.commit()
    db.refresh(run)

    set_transaction_name("skillradar.ingestion.run")
    emit_ingestion_run_started(source=normalized_source, provider=provider_name, mode=str(config.get("mode") or "default"))
    labels = _labels(source=normalized_source, provider=provider_name, mode=str(config.get("mode") or "default"))
    set_safe_labels(labels)

    try:
        provider = _provider_for(provider_name)
        with capture_observed_span("ingestion.run", "skillradar.ingestion", labels):
            emit_ingestion_provider_fetch_started(source=normalized_source, provider=provider.provider_name, mode=str(config.get("mode") or "default"))
            with capture_observed_span("ingestion.provider.fetch", "external", labels):
                fetch_result = provider.fetch({**config, "source": normalized_source})
            mode_value = fetch_result.mode.value
            labels.update(_labels(source=normalized_source, provider=provider.provider_name, mode=mode_value, jobs_found=fetch_result.jobs_found))
            emit_ingestion_provider_fetch_completed(source=normalized_source, provider=provider.provider_name, mode=mode_value, jobs_found=fetch_result.jobs_found)

            with capture_observed_span("ingestion.provider.parse", "skillradar.ingestion", labels):
                raw_jobs = provider.parse(fetch_result)
            emit_ingestion_parse_completed(source=normalized_source, provider=provider.provider_name, mode=mode_value, jobs_found=fetch_result.jobs_found, jobs_parsed=len(raw_jobs))

            with capture_observed_span("ingestion.normalise", "skillradar.ingestion", labels):
                normalized_postings = provider.normalise(raw_jobs)
                jobs = [to_legacy_job(job) for job in normalized_postings]
            run.jobs_found = len(jobs)

            with capture_observed_span("ingestion.dedupe", "skillradar.ingestion", _labels(source=normalized_source, provider=provider.provider_name, mode=mode_value, jobs_parsed=len(jobs))):
                jobs = _dedupe_normalized_jobs(jobs)
            emit_ingestion_dedupe_completed(source=normalized_source, provider=provider.provider_name, mode=mode_value, jobs_found=fetch_result.jobs_found, jobs_parsed=len(jobs))

            indexer = JobSearchIndexer()
            indexed_jobs: list[Job] = []
            with capture_observed_span("job.classify.batch", "skillradar.classifier", _labels(source=normalized_source, provider=provider.provider_name, mode=mode_value, jobs_parsed=len(jobs))):
                with capture_observed_span("db.upsert_jobs", "db.sqlalchemy", labels):
                    for normalized_job in jobs:
                        with capture_observed_span("db.job.upsert", "db.sqlalchemy", labels):
                            job, created = _upsert_job(db, normalized_job)
                        db.flush()
                        apply_classification(db, job, classify_job(job.title, job.description))
                        db.flush()
                        if created:
                            run.jobs_created += 1
                        else:
                            run.jobs_updated += 1
                        indexed_jobs.append(job)
                emit_ingestion_persist_completed(source=normalized_source, provider=provider.provider_name, mode=mode_value, jobs_created=run.jobs_created, jobs_updated=run.jobs_updated, jobs_failed=0)

            with capture_observed_span("elasticsearch.index_jobs", "db.elasticsearch", _labels(source=normalized_source, provider=provider.provider_name, mode=mode_value, index_name=JOB_INDEX_NAME)):
                index_result = _index_jobs(indexer, indexed_jobs)
            emit_ingestion_index_completed(source=normalized_source, provider=provider.provider_name, mode=mode_value, jobs_found=index_result["indexed"], jobs_failed=index_result["failed"], index_name=JOB_INDEX_NAME)

            with capture_observed_span("ingestion.complete", "skillradar.ingestion", _labels(source=normalized_source, provider=provider.provider_name, mode=mode_value, jobs_created=run.jobs_created, jobs_updated=run.jobs_updated, duration_ms=_duration_ms(started), index_name=JOB_INDEX_NAME)):
                run.status = "completed"
                run.completed_at = _utcnow()
                _update_source_success(db, normalized_source)
                with capture_observed_span("db.ingestion_run.update", "db.sqlalchemy", labels):
                    db.commit()
                set_custom_context({"ingestion": {"source": normalized_source, "provider": provider.provider_name, "mode": mode_value, "jobs_found": run.jobs_found, "jobs_created": run.jobs_created, "jobs_updated": run.jobs_updated}})
                emit_ingestion_run_completed(source=normalized_source, provider=provider.provider_name, mode=mode_value, jobs_found=run.jobs_found, jobs_created=run.jobs_created, jobs_updated=run.jobs_updated)
    except Exception as exc:
        db.rollback()
        record_exception(exc, {"source": normalized_source, "provider": provider_name})
        run = db.get(IngestionRun, run.id) or run
        run.status = "failed"
        run.completed_at = _utcnow()
        run.error_message = _safe_error(exc)
        _update_source_failure(db, normalized_source)
        db.add(run)
        db.commit()
        emit_ingestion_source_failed(source=normalized_source, provider=provider_name, reason=exc.__class__.__name__)
        emit_ingestion_run_failed(source=normalized_source, provider=provider_name, reason=exc.__class__.__name__)
    db.refresh(run)
    return run


def seed_global_banks_sources(db: Session) -> list[JobSource]:
    sources: list[JobSource] = []
    for row in source_seed_rows():
        existing = db.query(JobSource).filter(JobSource.name.ilike(str(row["name"]))).first()
        source = existing or JobSource(name=str(row["name"]), provider=str(row["provider"]), mode=str(row["mode"]))
        for key, value in row.items():
            setattr(source, key, value)
        db.add(source)
        sources.append(source)
    db.commit()
    return sources


def _index_jobs(indexer: JobSearchIndexer, jobs: list[Job]) -> dict[str, int]:
    # dir() lists class methods and explicitly configured attributes, without auto-creating them on mocks.
    if "index_jobs" in dir(indexer) and callable(getattr(indexer, "index_jobs", None)):
        return indexer.index_jobs(jobs)
    return _index_jobs_compat(indexer, jobs)


def _index_jobs_compat(indexer: JobSearchIndexer, jobs: list[Job]) -> dict[str, int]:
    indexed = 0
    failed = 0
    for job in jobs:
        try:
            if indexer.index_job(job):
                indexed += 1
            else:
                failed += 1
        except Exception:
            failed += 1
    return {"indexed": indexed, "failed": failed}


def _provider_for(provider_name: str) -> JobSourceProvider:
    provider_cls = PROVIDER_REGISTRY.get(provider_name)
    if provider_cls:
        return provider_cls()
    client_cls = _CLIENTS.get(provider_name)
    if client_cls is None:
        supported_sources = ", ".join(sorted(set(PROVIDER_REGISTRY) | set(_CLIENTS)))
        raise ValueError(f"Unsupported ingestion source '{provider_name}'. Supported sources: {supported_sources}.")

    class _Provider(ExistingClientProvider):
        pass

    _Provider.provider_name = provider_name
    _Provider.client_cls = client_cls
    return _Provider()


def _dedupe_normalized_jobs(jobs: list[NormalizedJob]) -> list[NormalizedJob]:
    seen: set[tuple[str, str | None, str, str]] = set()
    deduped: list[NormalizedJob] = []
    for job in jobs:
        key = (job.source, job.external_job_id, job.company_name.lower(), job.title.lower())
        if key in seen:
            continue
        seen.add(key)
        deduped.append(job)
    return deduped


def _upsert_job(db: Session, normalized_job: NormalizedJob) -> tuple[Job, bool]:
    now = _utcnow()
    digest = content_hash(normalized_job.source, normalized_job.company_name, normalized_job.title, normalized_job.description)
    existing = _find_existing_job(db, normalized_job, digest)
    with capture_observed_span("db.company.get_or_create", "db.sqlalchemy", {"skillradar.source": normalized_job.source}):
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
        existing = db.query(Job).filter(Job.source == normalized_job.source, Job.external_job_id == normalized_job.external_job_id).first()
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
        return


def _update_source_success(db: Session, source_name: str) -> None:
    source = db.query(JobSource).filter(JobSource.name.ilike(source_name)).first()
    if source:
        source.last_run_at = _utcnow()
        source.last_success_at = _utcnow()


def _update_source_failure(db: Session, source_name: str) -> None:
    source = db.query(JobSource).filter(JobSource.name.ilike(source_name)).first()
    if source:
        source.last_run_at = _utcnow()
        source.last_failure_at = _utcnow()


def _labels(**values: Any) -> dict[str, Any]:
    mapping = {
        "source": "skillradar.source",
        "provider": "skillradar.provider",
        "mode": "skillradar.mode",
        "jobs_found": "skillradar.jobs_found",
        "jobs_parsed": "skillradar.jobs_parsed",
        "jobs_created": "skillradar.jobs_created",
        "jobs_updated": "skillradar.jobs_updated",
        "jobs_failed": "skillradar.jobs_failed",
        "duration_ms": "skillradar.duration_ms",
        "index_name": "skillradar.index_name",
    }
    return {mapping[key]: value for key, value in values.items() if value is not None and key in mapping}


def _duration_ms(started: float) -> int:
    return int((time.perf_counter() - started) * 1000)


def _safe_error(exc: Exception) -> str:
    return exc.__class__.__name__[:2000]


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)
