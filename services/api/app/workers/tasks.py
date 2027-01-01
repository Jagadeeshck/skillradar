import logging

from app.db.session import SessionLocal
from app.services.ingestion.scheduler import run_scheduled_ingestion as _run_scheduled_ingestion
from app.services.agent_shortlist import run_scheduled as _run_agent_shortlist
from app.services.agent_nudges import run_scheduled as _run_agent_nudges
from app.services.job_alerts import evaluate_alerts
from app.services.company_boards import apply_registry_websites
from app.services.logo_fetch import backfill_logos as _backfill_logos
from app.services.push import check_receipts as _check_push_receipts
from app.services.push import deliver_pushes as _deliver_pushes
from app.workers.celery_app import celery_app

logger = logging.getLogger(__name__)


@celery_app.task(name="skillradar.run_job_alerts")
def run_job_alerts() -> int:
    db = SessionLocal()
    try:
        return evaluate_alerts(db)
    except Exception as exc:
        db.rollback()
        logger.error("job alert run failed: %s", type(exc).__name__)
        raise
    finally:
        db.close()


@celery_app.task(name="skillradar.run_scheduled_ingestion")
def run_scheduled_ingestion(trigger: str = "scheduled") -> dict:
    db = SessionLocal()
    try:
        return _run_scheduled_ingestion(db, trigger=trigger if trigger in ("scheduled", "catchup", "manual") else "scheduled")
    except Exception as exc:
        db.rollback()
        logger.error("scheduled ingestion failed: %s", type(exc).__name__)
        raise
    finally:
        db.close()


@celery_app.task(name="skillradar.ingestion_catchup_check")
def ingestion_catchup_check() -> bool:
    from app.workers.celery_app import catchup_if_schema_ready
    return catchup_if_schema_ready()
@celery_app.task(name="skillradar.run_agent_shortlist")
def run_agent_shortlist() -> dict:
    db = SessionLocal()
    try:
        return _run_agent_shortlist(db)
    except Exception as exc:
        db.rollback()
        logger.error("agent shortlist run failed: %s", type(exc).__name__)
        raise
    finally:
        db.close()


@celery_app.task(name="skillradar.run_agent_nudges")
def run_agent_nudges() -> dict:
    db = SessionLocal()
    try:
        return _run_agent_nudges(db)
    except Exception as exc:
        db.rollback()
        logger.error("agent nudges run failed: %s", type(exc).__name__)
        raise
    finally:
        db.close()


@celery_app.task(name="skillradar.deliver_pushes")
def deliver_pushes() -> dict:
    db = SessionLocal()
    try:
        return _deliver_pushes(db)
    except Exception as exc:
        db.rollback()
        logger.error("push delivery failed: %s", type(exc).__name__)
        raise
    finally:
        db.close()


@celery_app.task(name="skillradar.check_push_receipts")
def check_push_receipts() -> dict:
    db = SessionLocal()
    try:
        return _check_push_receipts(db)
    except Exception as exc:
        db.rollback()
        logger.error("push receipt check failed: %s", type(exc).__name__)
        raise
    finally:
        db.close()


@celery_app.task(name="skillradar.backfill_company_logos")
def backfill_company_logos(limit: int = 25, force: bool = False) -> dict:
    """Fetch logos from company websites for companies that are due. Failures back off, so reruns are cheap."""
    db = SessionLocal()
    try:
        apply_registry_websites(db)
        return _backfill_logos(db, limit=limit, force=force)
    except Exception as exc:
        db.rollback()
        logger.error("company logo backfill failed: %s", type(exc).__name__)
        raise
    finally:
        db.close()
