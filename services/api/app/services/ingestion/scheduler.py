from __future__ import annotations

import logging
import time
from datetime import datetime, timedelta, timezone
from typing import Any

from sqlalchemy import func
from sqlalchemy.orm import Session

from app.core.config import settings
from app.models import CompanyBoard, IngestionBatch
from app.services.apm_observability import stable_hash
from app.services.cache import get_redis_client
from app.services.company_boards import ingestion_config, seed_if_empty
from app.services.ingestion.providers.adzuna import is_configured as adzuna_configured
from app.services.ingestion.service import expire_dead_boards, run_ingestion, sync_closed_to_es

logger = logging.getLogger(__name__)
LOCK_KEY = "skillradar:scheduled_ingestion:lock"
MAX_CONSECUTIVE_FAILURES = 5
MIN_INTERVAL_MINUTES = 15


def interval_minutes() -> int:
    return max(int(settings.ingestion_interval_minutes), MIN_INTERVAL_MINUTES)


def _sleep(seconds: float) -> None:
    time.sleep(seconds)


def _acquire_lock() -> bool:
    try:
        client = get_redis_client()
        return bool(client.set(LOCK_KEY, "1", nx=True, ex=interval_minutes() * 60))
    except Exception as exc:  # noqa: BLE001
        # Without Redis there is no overlap protection; run anyway so a Redis outage does not stop ingestion.
        logger.warning("scheduled ingestion lock unavailable: %s", exc.__class__.__name__)
        return True


def _sync_es(db: Session, expired_ids: list[int]) -> int:
    """Delete expired and recently closed jobs from Elasticsearch. Skipped when there is nothing to delete."""
    from app.services.search import JobSearchIndexer
    indexer = JobSearchIndexer()
    for job_id in expired_ids:
        indexer.delete_job(job_id)
    return len(expired_ids) + sync_closed_to_es(db, indexer)


def catchup_needed(db: Session, now: datetime | None = None, hours: int | None = None) -> bool:
    """True when no finished (completed or partial) batch exists or the newest one is older than the threshold."""
    now = now or datetime.now(timezone.utc)
    hours = settings.ingestion_catchup_after_hours if hours is None else hours
    last = db.query(func.max(IngestionBatch.completed_at)).filter(IngestionBatch.status.in_(("completed", "partial"))).scalar()
    return last is None or last < now - timedelta(hours=hours)
def _batch_status(summary: dict[str, Any]) -> str:
    if summary["boards"] and summary["failed"] >= summary["boards"]:
        return "failed"
    return "partial" if summary["failed"] else "completed"
def run_scheduled_ingestion(db: Session, trigger: str = "scheduled") -> dict[str, Any]:
    now = datetime.now(timezone.utc)
    if not _acquire_lock():
        logger.info("scheduled ingestion skipped, another run holds the lock")
        db.add(IngestionBatch(trigger=trigger, started_at=now, completed_at=now, status="locked"))
        db.commit()
        return {"status": "locked", "boards": 0, "failed": 0, "disabled": 0}
    batch = IngestionBatch(trigger=trigger, started_at=now, status="running")
    db.add(batch)
    db.commit()
    batch_id = batch.id
    try:
        return _run_batch(db, batch_id)
    except Exception:
        db.rollback()
        failed = db.get(IngestionBatch, batch_id)
        if failed is not None:
            failed.status, failed.completed_at = "failed", datetime.now(timezone.utc)
            db.commit()
        raise
def _run_batch(db: Session, batch_id: int) -> dict[str, Any]:
    totals = {"boards_skipped": 0, "boards_suspicious": 0, "jobs_seen": 0, "jobs_created": 0, "jobs_updated": 0, "jobs_closed": 0, "jobs_reopened": 0, "es_deleted": 0}
    seed_if_empty(db)
    boards = db.query(CompanyBoard).filter(CompanyBoard.enabled.is_(True), CompanyBoard.review_status == "approved").order_by(CompanyBoard.id).all()
    summary: dict[str, Any] = {"status": "completed", "boards": 0, "failed": 0, "disabled": 0, "jobs_found": 0, "adzuna": "skipped"}
    delay = max(0.0, float(settings.ingestion_request_delay_seconds))
    for index, board in enumerate(boards):
        if index and delay:
            _sleep(delay)
        board_id = board.id
        board_hash = stable_hash(f"{board.provider}:{board.board_id}")
        try:
            config = ingestion_config(board)
            run = run_ingestion(db, board.provider, config)
            ok = run.status == "completed"
            found = run.jobs_found or 0
            reason = getattr(run, "skipped_reason", None)
            if not isinstance(reason, str):
                reason = None
            if reason == "incomplete_fetch":
                totals["boards_skipped"] += 1
            elif reason:
                totals["boards_suspicious"] += 1
            totals["jobs_seen"] += found
            for name, attr in (("jobs_created", "jobs_created"), ("jobs_updated", "jobs_updated"), ("jobs_closed", "jobs_closed"), ("jobs_reopened", "jobs_reopened")):
                value = getattr(run, attr, 0)
                totals[name] += value if isinstance(value, int) else 0
        except Exception as exc:  # noqa: BLE001
            db.rollback()
            ok, found = False, 0
            logger.error("board run crashed: %s", exc.__class__.__name__, extra={"ecs": {"skillradar.board_hash": board_hash}})
        board = db.get(CompanyBoard, board_id)
        if board is None:
            continue
        board.last_run_at = datetime.now(timezone.utc)
        board.last_job_count = found
        board.last_status = "completed" if ok else "failed"
        summary["boards"] += 1
        summary["jobs_found"] += found
        if ok:
            board.consecutive_failures = 0
        else:
            summary["failed"] += 1
            board.consecutive_failures = (board.consecutive_failures or 0) + 1
            if board.consecutive_failures >= MAX_CONSECUTIVE_FAILURES:
                board.enabled = False
                summary["disabled"] += 1
                logger.warning("board auto-disabled after repeated failures", extra={"ecs": {"skillradar.board_hash": board_hash}})
        db.commit()
    if adzuna_configured():
        if boards and delay:
            _sleep(delay)
        run = run_ingestion(db, "adzuna", {"provider": "adzuna"})
        summary["adzuna"] = run.status
        for name, attr in (("jobs_created", "jobs_created"), ("jobs_updated", "jobs_updated"), ("jobs_closed", "jobs_closed")):
            value = getattr(run, attr, 0)
            totals[name] += value if isinstance(value, int) else 0
    else:
        logger.info("adzuna not configured, skipping")
    summary["expired"] = 0
    if summary["boards"] - summary["failed"] > 0:
        # Only after at least one board answered, so a long outage with nothing fetched never expires jobs.
        try:
            expired = expire_dead_boards(db)
            summary["expired"] = len(expired)
            totals["jobs_closed"] += len(expired)
            totals["es_deleted"] = _sync_es(db, expired)
        except Exception as exc:  # noqa: BLE001
            db.rollback()
            logger.warning("freshness cleanup failed: %s", exc.__class__.__name__)
    batch = db.get(IngestionBatch, batch_id)
    if batch is not None:
        batch.boards_total = summary["boards"]
        batch.boards_failed = summary["failed"]
        batch.boards_ok = summary["boards"] - summary["failed"]
        for name, value in totals.items():
            setattr(batch, name, value)
        batch.status = _batch_status(summary)
        batch.completed_at = datetime.now(timezone.utc)
        db.commit()
    logger.info("scheduled ingestion finished", extra={"ecs": {"skillradar.boards": summary["boards"], "skillradar.failed": summary["failed"]}})
    return summary
