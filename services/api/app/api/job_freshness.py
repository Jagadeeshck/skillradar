"""Job data freshness. Registered before routes.router: /jobs/freshness must win over /jobs/{job_id}."""
from __future__ import annotations
from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session
from app.core.apm import set_transaction_name
from app.core.auth import require_role
from app.core.rate_limit import public_rate_limit
from app.db.session import get_db
from app.schemas.ingestion_health import IngestionHealthResponse, JobFreshnessResponse
from app.services.ingestion import health
router = APIRouter(tags=["job-freshness"])
@router.get("/jobs/freshness", response_model=JobFreshnessResponse, dependencies=[Depends(public_rate_limit)])
def get_job_freshness(db: Session = Depends(get_db)) -> dict:
    set_transaction_name("skillradar.jobs.freshness")
    return health.freshness(db)
@router.get("/admin/ingestion/health", response_model=IngestionHealthResponse, dependencies=[Depends(require_role("admin"))])
def get_ingestion_health(db: Session = Depends(get_db)) -> dict:
    set_transaction_name("skillradar.admin.ingestion_health")
    return health.admin_health(db)
