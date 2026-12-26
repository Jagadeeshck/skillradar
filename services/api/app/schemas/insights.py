from __future__ import annotations

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field


class Attribution(BaseModel):
    text: str
    url: str


class DataStatus(BaseModel):
    real_jobs_count: int
    last_ingested_at: datetime | None = None
    attribution: list[Attribution] = Field(default_factory=list)


class InsightsBase(BaseModel):
    data_status: DataStatus


class CountShare(BaseModel):
    name: str
    jobs: int
    share: float


class InsightsOverview(InsightsBase):
    region: str
    country: str | None = None
    open_jobs: int
    new_last_7_days: int
    remote_jobs: int
    contract_jobs: int
    companies_hiring: int
    salary_disclosed_jobs: int
    salary_disclosed_share: float
    top_skills: list[CountShare]
    top_roles: list[CountShare]


class TrendItem(BaseModel):
    name: str
    current_jobs: int
    previous_jobs: int
    current_share: float
    previous_share: float
    change_pp: float | None = None
    relative_growth: float | None = None


class TrendResponse(InsightsBase):
    trend_available: bool
    label: str
    window_days: int
    region: str
    country: str | None = None
    current_jobs_total: int
    previous_jobs_total: int
    items: list[TrendItem]


class InsightJob(BaseModel):
    id: int
    title: str
    company: str | None = None
    city: str | None = None
    country_code: str | None = None
    region: str | None = None
    work_mode: str | None = None
    employment_type: str | None = None
    salary_min_annual: float | None = None
    salary_max_annual: float | None = None
    currency: str | None = None
    apply_url: str | None = None
    posted_date: str | None = None
    skills: list[str] = Field(default_factory=list)
    source: str
    attribution: Attribution | None = None
    hot_score: float | None = None


class InsightJobList(InsightsBase):
    region: str
    country: str | None = None
    items: list[InsightJob]


class SalaryItem(BaseModel):
    group: str
    currency: str
    status: Literal["ok", "insufficient_data"]
    sample_size: int
    p25: float | None = None
    median: float | None = None
    p75: float | None = None


class SalaryResponse(InsightsBase):
    group_by: str
    region: str
    country: str | None = None
    employment_type: str
    min_sample: int
    items: list[SalaryItem]


class TopCompany(BaseModel):
    company: str
    open_jobs: int
    remote_jobs: int


class TopCompaniesResponse(InsightsBase):
    region: str
    country: str | None = None
    items: list[TopCompany]
