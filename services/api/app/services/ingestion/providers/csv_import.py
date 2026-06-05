from __future__ import annotations

import csv
import io
from typing import Any

from app.services.ingestion.providers.base import JobSourceProvider, NormalizedJobPosting, ProviderMode, RawJobPosting, SourceFetchResult
from app.services.ingestion.utils import clean_text, parse_date


class StructuredListProvider(JobSourceProvider):
    provider_name = "structured"
    supported_modes = {ProviderMode.user_uploaded_csv, ProviderMode.user_uploaded_json, ProviderMode.mock, ProviderMode.approved_feed}

    def fetch(self, config: dict[str, Any]) -> SourceFetchResult:
        mode = self._mode(config, ProviderMode.approved_feed)
        payload = config.get("jobs") or []
        return SourceFetchResult(source=str(config.get("source") or self.provider_name), provider=self.provider_name, mode=mode, payload=payload, jobs_found=len(payload) if isinstance(payload, list) else 0)

    def parse(self, fetch_result: SourceFetchResult) -> list[RawJobPosting]:
        payload = fetch_result.payload if isinstance(fetch_result.payload, list) else []
        return [RawJobPosting(source=fetch_result.source, provider=self.provider_name, mode=fetch_result.mode, raw=item) for item in payload if isinstance(item, dict)]

    def normalise(self, raw_jobs: list[RawJobPosting]) -> list[NormalizedJobPosting]:
        jobs: list[NormalizedJobPosting] = []
        for raw_job in raw_jobs:
            item = raw_job.raw
            jobs.append(
                NormalizedJobPosting(
                    source=raw_job.source,
                    provider=self.provider_name,
                    mode=raw_job.mode,
                    external_job_id=str(item.get("external_job_id") or item.get("id")) if item.get("external_job_id") or item.get("id") else None,
                    company_name=clean_text(item.get("company_name") or item.get("company") or "Unknown Company"),
                    title=clean_text(item.get("title")),
                    description=clean_text(item.get("description") or item.get("summary") or "Structured job import."),
                    city=clean_text(item.get("city")) if item.get("city") else None,
                    country=clean_text(item.get("country")) if item.get("country") else None,
                    remote_policy=clean_text(item.get("remote_policy")) if item.get("remote_policy") else None,
                    seniority=clean_text(item.get("seniority")) if item.get("seniority") else None,
                    employment_type=clean_text(item.get("employment_type")) if item.get("employment_type") else None,
                    salary_min=float(item["salary_min"]) if item.get("salary_min") else None,
                    salary_max=float(item["salary_max"]) if item.get("salary_max") else None,
                    currency=clean_text(item.get("currency")) if item.get("currency") else None,
                    posted_date=parse_date(item.get("posted_date")),
                    apply_url=str(item.get("apply_url")) if item.get("apply_url") else None,
                    raw=item,
                )
            )
        return jobs


class CsvImportProvider(StructuredListProvider):
    provider_name = "csv_import"
    supported_modes = {ProviderMode.user_uploaded_csv, ProviderMode.manual_export}

    def fetch(self, config: dict[str, Any]) -> SourceFetchResult:
        mode = self._mode(config, ProviderMode.user_uploaded_csv)
        content = str(config.get("csv") or "")
        rows = list(csv.DictReader(io.StringIO(content))) if content else list(config.get("jobs") or [])
        return SourceFetchResult(source=str(config.get("source") or self.provider_name), provider=self.provider_name, mode=mode, payload=rows, jobs_found=len(rows))
