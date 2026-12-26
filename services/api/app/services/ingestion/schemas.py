from __future__ import annotations

from datetime import date
from typing import Any

from pydantic import BaseModel, ConfigDict, Field, field_validator


class NormalizedJob(BaseModel):
    source: str
    external_job_id: str | None = None
    company_name: str
    title: str
    description: str
    city: str | None = None
    country: str | None = None
    remote_policy: str | None = None
    seniority: str | None = None
    employment_type: str | None = None
    salary_min: float | None = None
    salary_max: float | None = None
    currency: str | None = None
    salary_period: str | None = None
    salary_source: str | None = None
    commitment: str | None = None
    location_text: str | None = None
    is_remote: bool | None = None
    posted_date: date | None = None
    apply_url: str | None = None
    raw: dict[str, Any] | None = None

    model_config = ConfigDict(str_strip_whitespace=True)

    @field_validator("source", "company_name", "title", "description")
    @classmethod
    def required_text_cannot_be_empty(cls, value: str) -> str:
        if not value or not value.strip():
            raise ValueError("must not be empty")
        return value.strip()
