import logging

from app.db.session import SessionLocal
from app.services.ingestion.scheduler import run_scheduled_ingestion as _run_scheduled_ingestion
from app.services.agent_shortlist import run_scheduled as _run_agent_shortlist
from app.services.job_alerts import evaluate_alerts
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
def run_scheduled_ingestion() -> dict:
    db = SessionLocal()
    try:
        return _run_scheduled_ingestion(db)
    except Exception as exc:
        db.rollback()
        logger.error("scheduled ingestion failed: %s", type(exc).__name__)
        raise
    finally:
        db.close()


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
