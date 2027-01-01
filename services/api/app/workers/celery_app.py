import logging
import threading
from datetime import datetime, timezone
from celery import Celery
from celery.signals import worker_ready

from app.core.config import settings

CATCHUP_CHECK_INTERVAL_SECONDS = 3600.0
celery_app = Celery("skillradar", broker=settings.redis_url, backend=settings.redis_url)
celery_app.conf.imports = ("app.workers.tasks",)
celery_app.conf.beat_schedule = {
    "run-job-alerts": {
        "task": "skillradar.run_job_alerts",
        "schedule": float(max(settings.job_alerts_interval_minutes, 1) * 60),
    },
    "run-agent-shortlist": {
        "task": "skillradar.run_agent_shortlist",
        "schedule": float(max(settings.agent_shortlist_interval_minutes, 1) * 60),
    },
    "run-agent-nudges": {
        "task": "skillradar.run_agent_nudges",
        "schedule": float(max(settings.agent_nudge_interval_minutes, 1) * 60),
    },
    "backfill-company-logos": {"task": "skillradar.backfill_company_logos", "schedule": 86400.0},
    "deliver-pushes": {"task": "skillradar.deliver_pushes", "schedule": 60.0},
    "check-push-receipts": {"task": "skillradar.check_push_receipts", "schedule": 300.0},
}
if settings.ingestion_schedule_enabled:
    celery_app.conf.beat_schedule["run-scheduled-ingestion"] = {
        "task": "skillradar.run_scheduled_ingestion",
        "schedule": float(max(settings.ingestion_interval_minutes, 15) * 60),
    }
    # Retries a catch-up that the start-up check missed (schema not ready, Redis or Postgres down at boot).
    celery_app.conf.beat_schedule["ingestion-catchup-check"] = {
        "task": "skillradar.ingestion_catchup_check",
        "schedule": CATCHUP_CHECK_INTERVAL_SECONDS,
    }

logger = logging.getLogger(__name__)
CATCHUP_COUNTDOWN_SECONDS = 90
def enqueue_catchup_if_needed(**_kwargs: object) -> bool:
    """On worker start, queue one catch-up ingestion pass when the last finished pass is too old. Never raises."""
    try:
        if not settings.ingestion_schedule_enabled:
            return False
        from app.db.session import SessionLocal
        from app.services.ingestion.scheduler import catchup_needed
        from app.workers.tasks import run_scheduled_ingestion
        db = SessionLocal()
        try:
            needed = catchup_needed(db, datetime.now(timezone.utc), hours=settings.ingestion_catchup_after_hours)
        finally:
            db.close()
        if needed:
            run_scheduled_ingestion.apply_async(kwargs={"trigger": "catchup"}, countdown=CATCHUP_COUNTDOWN_SECONDS)
        return needed
    except Exception as exc:  # noqa: BLE001
        logger.warning("ingestion catch-up check failed: %s", exc.__class__.__name__)
        return False
def catchup_after_schema_wait(**_kwargs: object) -> bool:
    """Wait (bounded) for the API to finish migrating, then run the catch-up check. Never migrates, never raises."""
    try:
        if not settings.ingestion_schedule_enabled:
            return False
        from app.db.schema_wait import wait_for_schema
        from app.db.session import engine
        if not wait_for_schema(engine):
            logger.warning("ingestion catch-up skipped, schema not ready; the hourly check will retry")
            return False
    except Exception as exc:  # noqa: BLE001
        logger.warning("ingestion catch-up schema wait failed: %s", exc.__class__.__name__)
        return False
    return enqueue_catchup_if_needed()
def catchup_if_schema_ready() -> bool:
    """Hourly beat fallback: one non-waiting schema check, then the catch-up check."""
    try:
        from app.db.schema_wait import schema_at_head
        from app.db.session import engine
        if not schema_at_head(engine):
            logger.warning("ingestion catch-up check skipped, schema behind code head; will retry next hour")
            return False
    except Exception as exc:  # noqa: BLE001
        logger.warning("ingestion catch-up check skipped, schema check failed: %s", exc.__class__.__name__)
        return False
    return enqueue_catchup_if_needed()
def _start_catchup_thread(**kwargs: object) -> None:
    # A thread keeps the wait from blocking the worker's startup; the daemon flag lets the worker exit during the wait.
    threading.Thread(target=catchup_after_schema_wait, kwargs=kwargs, name="ingestion-catchup", daemon=True).start()
worker_ready.connect(_start_catchup_thread)
