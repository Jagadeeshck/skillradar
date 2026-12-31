from __future__ import annotations

import time
from datetime import datetime, timedelta, timezone
from typing import Any

from sqlalchemy import func, or_
from sqlalchemy.orm import Session

from app.core.config import settings
from app.models import Company, CompanyBoard, IngestionRun, Job, JobSource
from app.services.apm_observability import capture_observed_span, record_exception, set_custom_context, set_safe_labels, set_transaction_name
from app.services import insights_cache
from app.services.classifier import classify_job
from app.services.companies import get_or_create_company
from app.services.ingestion.base import JobFeedClient
from app.services.ingestion.greenhouse import GreenhouseClient
from app.services.ingestion.lever import LeverClient
from app.services.ingestion.providers import PROVIDER_REGISTRY
from app.services.ingestion.providers._compat import ExistingClientProvider, to_legacy_job
from app.services.ingestion.normalize import (
    dedup_key,
    extract_salary_from_text,
    normalize_employment_type,
    normalize_salary,
    normalize_work_mode,
)
from app.services.ingestion.providers.base import JobSourceProvider, ProviderNotConfigured
from app.services.ingestion.providers.global_banks_watchlist import source_seed_rows
from app.services.ingestion.remoteok import RemoteOKClient
from app.services.ingestion.schemas import NormalizedJob
from app.services.ingestion.utils import content_hash
from app.services.job_classification import apply_classification
from app.services.job_origin import data_origin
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
from app.services.regions import REGIONS, resolve_location
from app.services.search import JOB_INDEX_NAME, JobSearchIndexer
CROSS_SOURCE_WINDOW_DAYS = 45
AGGREGATOR_SOURCES = {"adzuna", "remoteok"}
ATS_SOURCES = {"greenhouse", "lever", "ashby", "smartrecruiters", "workable"}

_CLIENTS: dict[str, type[JobFeedClient]] = {
    "greenhouse": GreenhouseClient,
    "lever": LeverClient,
    "remoteok": RemoteOKClient,
}


def run_ingestion(db: Session, source: str, config: dict[str, Any]) -> IngestionRun:
    started = time.perf_counter()
    normalized_source = source.strip().lower()
    provider_name = str(config.get("provider") or normalized_source).strip().lower()
    board_key = str(config.get("board_key") or "").strip() or None
    run = IngestionRun(source=normalized_source, status="running", started_at=_utcnow(), board_key=board_key)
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
            # Everything the provider listed counts as seen, including postings the region filter drops.
            seen_ids = {job.external_job_id for job in jobs if job.external_job_id}
            fetch_complete = bool(fetch_result.metadata.get("complete", True))
            open_before = _open_board_count(db, board_key) if board_key else 0
            enriched = [(job, _enrich(job)) for job in jobs]
            enriched = [(job, meta) for job, meta in enriched if _region_allowed(job.source, meta)]
            jobs = [job for job, _ in enriched]
            emit_ingestion_dedupe_completed(source=normalized_source, provider=provider.provider_name, mode=mode_value, jobs_found=fetch_result.jobs_found, jobs_parsed=len(jobs))

            indexer = JobSearchIndexer()
            indexed_jobs: list[Job] = []
            events: dict[str, int] = {"reopened": 0}
            closed_ids: list[int] = []
            with capture_observed_span("job.classify.batch", "skillradar.classifier", _labels(source=normalized_source, provider=provider.provider_name, mode=mode_value, jobs_parsed=len(jobs))):
                with capture_observed_span("db.upsert_jobs", "db.sqlalchemy", labels):
                    for normalized_job, meta in enriched:
                        with capture_observed_span("db.job.upsert", "db.sqlalchemy", labels):
                            job, created = _upsert_job(db, normalized_job, meta, board_key=board_key, events=events)
                        db.flush()
                        apply_classification(db, job, classify_job(job.title, job.description))
                        db.flush()
                        if created:
                            run.jobs_created += 1
                        else:
                            run.jobs_updated += 1
                        indexed_jobs.append(job)
                emit_ingestion_persist_completed(source=normalized_source, provider=provider.provider_name, mode=mode_value, jobs_created=run.jobs_created, jobs_updated=run.jobs_updated, jobs_failed=0)

            run.complete = fetch_complete
            run.jobs_reopened = events["reopened"]
            if board_key:
                outcome = reconcile_board(db, normalized_source, board_key, seen_ids, fetch_complete, _utcnow(), open_before=open_before)
                run.skipped_reason = outcome["skipped_reason"]
                closed_ids.extend(outcome["closed_ids"])
                if not outcome["skipped_reason"] and fetch_complete:
                    board = db.query(CompanyBoard).filter(CompanyBoard.provider == provider_name, CompanyBoard.board_id == str(config.get("board_id") or "")).first()
                    if board is not None:
                        board.last_complete_at = _utcnow()
            if indexed_jobs:
                closed_ids.extend(_close_stale_jobs(db, normalized_source, {job.company_id for job in indexed_jobs if job.company_id}))
            run.jobs_closed = len(closed_ids)
            with capture_observed_span("elasticsearch.index_jobs", "db.elasticsearch", _labels(source=normalized_source, provider=provider.provider_name, mode=mode_value, index_name=JOB_INDEX_NAME)):
                index_result = _index_jobs(indexer, indexed_jobs)
            emit_ingestion_index_completed(source=normalized_source, provider=provider.provider_name, mode=mode_value, jobs_found=index_result["indexed"], jobs_failed=index_result["failed"], index_name=JOB_INDEX_NAME)

            with capture_observed_span("ingestion.complete", "skillradar.ingestion", _labels(source=normalized_source, provider=provider.provider_name, mode=mode_value, jobs_created=run.jobs_created, jobs_updated=run.jobs_updated, duration_ms=_duration_ms(started), index_name=JOB_INDEX_NAME)):
                run.status = "completed"
                run.completed_at = _utcnow()
                _update_source_success(db, normalized_source)
                with capture_observed_span("db.ingestion_run.update", "db.sqlalchemy", labels):
                    db.commit()
                _delete_from_index(indexer, closed_ids)
                set_custom_context({"ingestion": {"source": normalized_source, "provider": provider.provider_name, "mode": mode_value, "jobs_found": run.jobs_found, "jobs_created": run.jobs_created, "jobs_updated": run.jobs_updated}})
                emit_ingestion_run_completed(source=normalized_source, provider=provider.provider_name, mode=mode_value, jobs_found=run.jobs_found, jobs_created=run.jobs_created, jobs_updated=run.jobs_updated)
            bump_insights_version()
    except ProviderNotConfigured:
        db.rollback()
        run = db.get(IngestionRun, run.id) or run
        run.status = "skipped"
        run.completed_at = _utcnow()
        run.error_message = "not_configured"
        db.add(run)
        db.commit()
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


def bump_insights_version() -> None:
    """Called after a completed run so cached insights refresh (fails open without Redis)."""
    insights_cache.bump_version()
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


def _enrich(job: NormalizedJob) -> dict[str, Any]:
    country_code, region = resolve_location(job.city, job.country, job.location_text)
    salary = None
    salary_source = None
    if job.salary_source != "predicted":
        if job.salary_min is not None or job.salary_max is not None:
            salary = normalize_salary(job.salary_min, job.salary_max, job.currency, job.salary_period)
            salary_source = "structured" if salary else None
        else:
            salary = extract_salary_from_text(job.description)
            salary_source = "text" if salary else None
    return {
        "country_code": country_code,
        "region": region,
        "work_mode": normalize_work_mode(job.remote_policy, job.is_remote, job.title, job.location_text or job.city, job.description),
        "employment_type": normalize_employment_type(job.title, job.commitment or job.employment_type, job.description),
        "salary": salary,
        "salary_source": salary_source,
        "dedup_key": dedup_key(job.company_name, job.title, job.city, country_code),
    }
def _region_allowed(source: str, meta: dict[str, Any]) -> bool:
    # Mock, imported and demo rows are never dropped by region: they are not market data.
    if data_origin(source) != "live":
        return True
    allowed = {item.strip().lower() for item in settings.ingestion_regions.split(",") if item.strip()}
    if not allowed or "all" in allowed:
        return True
    region = meta["region"]
    if meta["country_code"] and region is None:
        return False
    return region is None or (region in allowed and region in REGIONS)
def _salary_fields(meta: dict[str, Any], job: NormalizedJob) -> dict[str, Any]:
    salary = meta["salary"]
    if salary is None:
        return {"salary_min": None, "salary_max": None, "currency": job.currency if job.salary_min is None and job.salary_max is None else None, "salary_min_annual": None, "salary_max_annual": None, "salary_period": None, "salary_source": None}
    return {
        "salary_min": salary.stated_min,
        "salary_max": salary.stated_max,
        "currency": salary.currency or job.currency,
        "salary_min_annual": salary.minimum,
        "salary_max_annual": salary.maximum,
        "salary_period": salary.period,
        "salary_source": meta["salary_source"],
    }
def _upsert_job(db: Session, normalized_job: NormalizedJob, meta: dict[str, Any] | None = None, board_key: str | None = None, events: dict[str, int] | None = None) -> tuple[Job, bool]:
    now = _utcnow()
    meta = meta or _enrich(normalized_job)
    digest = content_hash(normalized_job.source, normalized_job.company_name, normalized_job.title, normalized_job.description)
    existing = _find_existing_job(db, normalized_job, digest)
    if existing is None:
        canonical = _find_cross_source_canonical(db, normalized_job.source, meta["dedup_key"], now)
        if canonical is not None:
            _merge_duplicate(canonical, normalized_job, meta, now)
            return canonical, False
    with capture_observed_span("db.company.get_or_create", "db.sqlalchemy", {"skillradar.source": normalized_job.source}):
        company = _get_or_create_company(db, normalized_job.company_name, normalized_job.source)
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
        "employment_type": meta["employment_type"],
        "posted_date": normalized_job.posted_date,
        "status": "open",
        "apply_url": normalized_job.apply_url,
        "last_seen_at": now,
        "missed_runs": 0,
        "closed_at": None,
        "closed_reason": None,
        "content_hash": digest,
        "country_code": meta["country_code"],
        "region": meta["region"],
        "work_mode": meta["work_mode"],
        "dedup_key": meta["dedup_key"],
        **_salary_fields(meta, normalized_job),
    }
    if existing:
        merged_sources = existing.duplicate_sources or []
        if merged_sources:
            # Keep what duplicates contributed: an ATS apply link and a salary the own source lacks.
            if existing.source in AGGREGATOR_SOURCES and any(item.get("source") in ATS_SOURCES for item in merged_sources):
                fields.pop("apply_url")
            if fields["salary_source"] is None and existing.salary_source is not None:
                for key in ("salary_min", "salary_max", "currency", "salary_min_annual", "salary_max_annual", "salary_period", "salary_source"):
                    fields.pop(key)
        if existing.status != "open":
            existing.closed_date = None
            if events is not None:
                events["reopened"] = events.get("reopened", 0) + 1
        if board_key:
            fields["board_key"] = board_key
        for field, value in fields.items():
            setattr(existing, field, value)
        if existing.first_seen_at is None:
            existing.first_seen_at = now
        return existing, False
    job = Job(**fields, board_key=board_key, first_seen_at=now, duplicate_sources=[])
    db.add(job)
    return job, True
def _find_existing_job(db: Session, normalized_job: NormalizedJob, digest: str) -> Job | None:
    if normalized_job.external_job_id:
        existing = db.query(Job).filter(Job.source == normalized_job.source, Job.external_job_id == normalized_job.external_job_id).first()
        if existing:
            return existing
        # Same text with a different external id is a different posting (for example another city).
        return db.query(Job).filter(Job.content_hash == digest, Job.source == normalized_job.source, Job.external_job_id.is_(None)).first()
    return db.query(Job).filter(Job.content_hash == digest).first()
def _find_cross_source_canonical(db: Session, source: str, key: str, now: datetime) -> Job | None:
    cutoff = now - timedelta(days=CROSS_SOURCE_WINDOW_DAYS)
    return (
        db.query(Job)
        .filter(Job.dedup_key == key, Job.source != source, Job.status == "open", Job.last_seen_at >= cutoff)
        .order_by(Job.first_seen_at.asc().nullslast(), Job.id.asc())
        .first()
    )
def _merge_duplicate(canonical: Job, incoming: NormalizedJob, meta: dict[str, Any], now: datetime) -> None:
    entry = {"source": incoming.source, "external_job_id": incoming.external_job_id, "apply_url": incoming.apply_url}
    sources = list(canonical.duplicate_sources or [])
    known = next((item for item in sources if item.get("source") == entry["source"] and item.get("external_job_id") == entry["external_job_id"]), None)
    if known is None:
        sources.append(entry)
    elif known != entry:
        sources[sources.index(known)] = entry
    canonical.duplicate_sources = sources
    if incoming.apply_url and incoming.source in ATS_SOURCES and canonical.source in AGGREGATOR_SOURCES:
        canonical.apply_url = incoming.apply_url
    if canonical.salary_source is None and meta["salary"] is not None:
        for key, value in _salary_fields(meta, incoming).items():
            setattr(canonical, key, value)
    canonical.last_seen_at = now
def _open_board_count(db: Session, board_key: str) -> int:
    return db.query(Job).filter(Job.board_key == board_key, func.lower(Job.status) == "open").count()
def _mark_closed(job: Job, now: datetime, reason: str) -> None:
    job.status = "closed"
    job.closed_at = now
    job.closed_date = now.date()
    job.closed_reason = reason
def reconcile_board(db: Session, source: str, board_key: str, seen_ids: set[str], complete: bool, now: datetime, open_before: int | None = None) -> dict[str, Any]:
    """Close jobs of one board that stopped appearing. Closing is deliberately slow and capped.

    Runs only after a complete, plausibly sized fetch. A job closes after JOB_CLOSE_AFTER_MISSES consecutive such fetches
    without it, once it was last seen longer ago than JOB_CLOSE_GRACE_HOURS. A duplicate source that refreshes
    last_seen_at keeps the canonical job open through the grace check.
    """
    outcome: dict[str, Any] = {"closed_ids": [], "skipped_reason": None}
    if open_before is None:
        open_before = _open_board_count(db, board_key)
    if not complete:
        outcome["skipped_reason"] = "incomplete_fetch"
        return outcome
    if not seen_ids:
        outcome["skipped_reason"] = "empty_fetch"
        return outcome
    if len(seen_ids) < max(1, settings.job_close_min_fetch_fraction * open_before):
        outcome["skipped_reason"] = "small_fetch"
        return outcome
    base = db.query(Job).filter(Job.board_key == board_key, Job.external_job_id.is_not(None))
    seen = list(seen_ids)
    for start in range(0, len(seen), 500):
        base.filter(Job.external_job_id.in_(seen[start:start + 500]), Job.missed_runs != 0).update({Job.missed_runs: 0}, synchronize_session=False)
    unseen = [job for job in base.filter(func.lower(Job.status) == "open").order_by(Job.last_seen_at.asc().nullsfirst(), Job.id.asc()).all() if job.external_job_id not in seen_ids]
    grace_cutoff = now - timedelta(hours=settings.job_close_grace_hours)
    cap = max(3, int(settings.job_close_max_fraction * open_before))
    for job in unseen:
        job.missed_runs = (job.missed_runs or 0) + 1
        due = job.missed_runs >= settings.job_close_after_misses and (job.last_seen_at is None or job.last_seen_at < grace_cutoff)
        if due and len(outcome["closed_ids"]) < cap:
            _mark_closed(job, now, "removed")
            outcome["closed_ids"].append(job.id)
    return outcome
def expire_dead_boards(db: Session, now: datetime | None = None) -> list[int]:
    """Close open jobs of disabled or failing boards that nothing has refreshed for JOB_EXPIRE_AFTER_DAYS. Returns closed ids."""
    now = now or _utcnow()
    cutoff = now - timedelta(days=settings.job_expire_after_days)
    dead = [
        f"{board.provider}:{board.board_id}"
        for board in db.query(CompanyBoard).all()
        if not board.enabled or board.last_status == "failed"
    ]
    if not dead:
        return []
    jobs = db.query(Job).filter(Job.board_key.in_(dead), func.lower(Job.status) == "open", Job.last_seen_at < cutoff).all()
    for job in jobs:
        _mark_closed(job, now, "expired")
    db.commit()
    return [job.id for job in jobs]
def sync_closed_to_es(db: Session, indexer: JobSearchIndexer, days: int = 7, now: datetime | None = None) -> int:
    """Delete recently closed jobs from Elasticsearch again, in case an earlier delete failed. Returns how many ids were sent."""
    cutoff = (now or _utcnow()) - timedelta(days=days)
    ids = [row[0] for row in db.query(Job.id).filter(func.lower(Job.status) == "closed", Job.closed_at >= cutoff).all()]
    _delete_from_index(indexer, ids)
    return len(ids)
def _delete_from_index(indexer: JobSearchIndexer, job_ids: list[int]) -> None:
    for job_id in job_ids:
        try:
            indexer.delete_job(job_id)
        except Exception:  # noqa: BLE001 - the retry sync at the end of a scheduled pass covers failures
            continue
def _close_stale_jobs(db: Session, source: str, company_ids: set[int]) -> list[int]:
    """Legacy sweep for jobs that cannot be reconciled per board (no board key or no external id, e.g. aggregators)."""
    if not company_ids:
        return []
    now = _utcnow()
    cutoff = now - timedelta(days=settings.job_stale_after_days)
    stale = (
        db.query(Job)
        .filter(Job.source == source, Job.company_id.in_(company_ids), Job.status == "open", Job.last_seen_at < cutoff)
        .filter(or_(Job.board_key.is_(None), Job.external_job_id.is_(None)))
        .all()
    )
    for job in stale:
        _mark_closed(job, now, "removed")
    return [job.id for job in stale]
def _get_or_create_company(db: Session, name: str, source: str | None = None) -> Company:
    return get_or_create_company(db, name, data_origin(source))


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
