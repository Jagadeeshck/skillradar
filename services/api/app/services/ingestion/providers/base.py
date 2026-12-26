from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from datetime import date
from enum import StrEnum
from typing import Any


class ProviderNotConfigured(Exception):
    """Raised by a provider whose credentials or settings are missing. The run is recorded as skipped."""


class ProviderMode(StrEnum):
    direct_public_api = "direct_public_api"
    public_ats_feed = "public_ats_feed"
    company_career_page = "company_career_page"
    manual_export = "manual_export"
    approved_partner_api = "approved_partner_api"
    approved_feed = "approved_feed"
    user_uploaded_csv = "user_uploaded_csv"
    user_uploaded_json = "user_uploaded_json"
    mock = "mock"


@dataclass(slots=True)
class SourceFetchResult:
    source: str
    provider: str
    mode: ProviderMode
    payload: Any
    jobs_found: int = 0
    metadata: dict[str, Any] = field(default_factory=dict)


@dataclass(slots=True)
class RawJobPosting:
    source: str
    provider: str
    mode: ProviderMode
    raw: dict[str, Any]


@dataclass(slots=True)
class NormalizedJobPosting:
    source: str
    provider: str
    mode: ProviderMode
    company_name: str
    title: str
    description: str
    external_job_id: str | None = None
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


class JobSourceProvider(ABC):
    provider_name: str
    supported_modes: set[ProviderMode]

    @abstractmethod
    def fetch(self, config: dict[str, Any]) -> SourceFetchResult: ...

    @abstractmethod
    def parse(self, fetch_result: SourceFetchResult) -> list[RawJobPosting]: ...

    @abstractmethod
    def normalise(self, raw_jobs: list[RawJobPosting]) -> list[NormalizedJobPosting]: ...

    def _mode(self, config: dict[str, Any], default: ProviderMode) -> ProviderMode:
        requested = ProviderMode(str(config.get("mode") or default))
        if requested not in self.supported_modes:
            supported = ", ".join(sorted(mode.value for mode in self.supported_modes))
            raise ValueError(f"Provider {self.provider_name} does not support mode {requested.value}. Supported modes: {supported}.")
        return requested
