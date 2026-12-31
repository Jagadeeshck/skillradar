"""Read-only freshness and health views over ingestion batches, boards and jobs."""
from __future__ import annotations
import logging
from datetime import datetime, timedelta, timezone
from typing import Any
from sqlalchemy import func
from sqlalchemy.orm import Session
from app.core.config import settings
from app.models import CompanyBoard, IngestionBatch, IngestionRun, Job
from app.services.ingestion.scheduler import catchup_needed
logger = logging.getLogger(__name__)
FRESH_HOURS = 36
def last_successful_ingestion(db: Session) -> datetime | None:
    return db.query(func.max(IngestionBatch.completed_at)).filter(IngestionBatch.status.in_(("completed", "partial"))).scalar()
def provider_states(db: Session, now: datetime) -> list[dict[str, Any]]:
    by_provider: dict[str, list[CompanyBoard]] = {}
    for board in db.query(CompanyBoard).filter(CompanyBoard.review_status == "approved").order_by(CompanyBoard.provider, CompanyBoard.id).all():
        by_provider.setdefault(board.provider, []).append(board)
    result = []
    for provider, boards in sorted(by_provider.items()):
        active = [b for b in boards if b.enabled]
        newest = max((b.last_complete_at for b in boards if b.last_complete_at), default=None)
        if active and all(b.last_status == "failed" for b in active):
            state = "failing"
        elif newest is not None and newest >= now - timedelta(hours=FRESH_HOURS):
            state = "fresh"
        else:
            state = "stale"
        result.append({"provider": provider, "state": state, "last_complete_at": newest, "boards": len(boards)})
    return result
def freshness(db: Session, now: datetime | None = None) -> dict[str, Any]:
    now = now or datetime.now(timezone.utc)
    open_jobs = db.query(func.count(Job.id)).filter(func.lower(Job.status) == "open").scalar() or 0
    return {"last_successful_ingestion_at": last_successful_ingestion(db), "open_jobs": int(open_jobs), "providers": provider_states(db, now)}
def _es_open_count() -> int | None:
    try:
        from app.services.search import JobSearchIndexer
        indexer = JobSearchIndexer()
        return int(indexer.client.count(index=indexer.read_index())["count"])
    except Exception as exc:  # noqa: BLE001
        logger.warning("elasticsearch count unavailable: %s", exc.__class__.__name__)
        return None
def admin_health(db: Session, now: datetime | None = None) -> dict[str, Any]:
    now = now or datetime.now(timezone.utc)
    batches = db.query(IngestionBatch).order_by(IngestionBatch.started_at.desc(), IngestionBatch.id.desc()).limit(20).all()
    skipped: dict[str, str | None] = {}
    for key, reason in db.query(IngestionRun.board_key, IngestionRun.skipped_reason).filter(IngestionRun.board_key.is_not(None)).order_by(IngestionRun.id).all():
        skipped[key] = reason  # newest run per board wins
    boards = [
        {
            "id": b.id, "provider": b.provider, "company_name": b.company_name, "last_run_at": b.last_run_at, "last_complete_at": b.last_complete_at,
            "last_job_count": b.last_job_count, "last_status": b.last_status, "consecutive_failures": b.consecutive_failures, "enabled": b.enabled,
            "skipped_reason": skipped.get(f"{b.provider}:{b.board_id}"),
        }
        for b in db.query(CompanyBoard).order_by(CompanyBoard.provider, CompanyBoard.company_name).all()
    ]
    closed = db.query(func.count(Job.id)).filter(func.lower(Job.status) == "closed").scalar() or 0
    def closed_since(delta: timedelta) -> int:
        return int(db.query(func.count(Job.id)).filter(func.lower(Job.status) == "closed", Job.closed_at >= now - delta).scalar() or 0)
    open_jobs = int(db.query(func.count(Job.id)).filter(func.lower(Job.status) == "open").scalar() or 0)
    return {
        "batches": batches,
        "boards": boards,
        "jobs": {"open": open_jobs, "closed": int(closed), "closed_24h": closed_since(timedelta(hours=24)), "closed_7d": closed_since(timedelta(days=7))},
        "index": {"elasticsearch_open": _es_open_count(), "postgres_open": open_jobs},
        "catchup": {
            "schedule_enabled": bool(settings.ingestion_schedule_enabled),
            "threshold_hours": settings.ingestion_catchup_after_hours,
            "needed": catchup_needed(db, now),
            "last_finished_at": last_successful_ingestion(db),
        },
    }
