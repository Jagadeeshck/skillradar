import logging

from app.db.session import SessionLocal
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
