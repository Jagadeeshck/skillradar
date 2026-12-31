from __future__ import annotations
from datetime import datetime
from typing import Literal
from pydantic import BaseModel, ConfigDict
class ProviderFreshness(BaseModel):
    provider: str
    state: Literal["fresh", "stale", "failing"]
    last_complete_at: datetime | None = None
    boards: int
class JobFreshnessResponse(BaseModel):
    last_successful_ingestion_at: datetime | None = None
    open_jobs: int
    providers: list[ProviderFreshness]
class IngestionBatchRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    trigger: str
    started_at: datetime
    completed_at: datetime | None = None
    status: str
    boards_total: int
    boards_ok: int
    boards_failed: int
    boards_skipped: int
    boards_suspicious: int
    jobs_seen: int
    jobs_created: int
    jobs_updated: int
    jobs_closed: int
    jobs_reopened: int
    es_deleted: int
class BoardHealth(BaseModel):
    id: int
    provider: str
    company_name: str
    last_run_at: datetime | None = None
    last_complete_at: datetime | None = None
    last_job_count: int | None = None
    last_status: str | None = None
    consecutive_failures: int
    enabled: bool
    skipped_reason: str | None = None
class JobCounts(BaseModel):
    open: int
    closed: int
    closed_24h: int
    closed_7d: int
class IndexCounts(BaseModel):
    elasticsearch_open: int | None = None
    postgres_open: int
class CatchupState(BaseModel):
    schedule_enabled: bool
    threshold_hours: int
    needed: bool
    last_finished_at: datetime | None = None
class IngestionHealthResponse(BaseModel):
    batches: list[IngestionBatchRead]
    boards: list[BoardHealth]
    jobs: JobCounts
    index: IndexCounts
    catchup: CatchupState
