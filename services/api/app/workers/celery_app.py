from celery import Celery

from app.core.config import settings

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
