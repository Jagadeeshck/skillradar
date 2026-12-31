from __future__ import annotations

import logging
import time
from datetime import datetime, timezone
from typing import Any

from sqlalchemy.orm import Session

from app.core.config import settings
from app.models import CompanyBoard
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


def _sync_es(db: Session, expired_ids: list[int]) -> None:
    """Delete expired and recently closed jobs from Elasticsearch. Skipped when there is nothing to delete."""
    from app.services.search import JobSearchIndexer
    indexer = JobSearchIndexer()
    for job_id in expired_ids:
        indexer.delete_job(job_id)
    sync_closed_to_es(db, indexer)


def run_scheduled_ingestion(db: Session) -> dict[str, Any]:
    if not _acquire_lock():
        logger.info("scheduled ingestion skipped, another run holds the lock")
        return {"status": "locked", "boards": 0, "failed": 0, "disabled": 0}
    seed_if_empty(db)
    boards = db.query(CompanyBoard).filter(CompanyBoard.enabled.is_(True)).order_by(CompanyBoard.id).all()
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
    else:
        logger.info("adzuna not configured, skipping")
    summary["expired"] = 0
    if summary["boards"] - summary["failed"] > 0:
        # Only after at least one board answered, so a long outage with nothing fetched never expires jobs.
        try:
            expired = expire_dead_boards(db)
            summary["expired"] = len(expired)
            _sync_es(db, expired)
        except Exception as exc:  # noqa: BLE001
            db.rollback()
            logger.warning("freshness cleanup failed: %s", exc.__class__.__name__)
    logger.info("scheduled ingestion finished", extra={"ecs": {"skillradar.boards": summary["boards"], "skillradar.failed": summary["failed"]}})
    return summary
