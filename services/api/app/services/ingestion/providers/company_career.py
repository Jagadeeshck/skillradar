from __future__ import annotations

from typing import Any

from app.services.ingestion.providers.base import JobSourceProvider, NormalizedJobPosting, ProviderMode, RawJobPosting, SourceFetchResult


class CompanyCareerProvider(JobSourceProvider):
    provider_name = "company_career"
    supported_modes = {ProviderMode.company_career_page, ProviderMode.approved_feed, ProviderMode.manual_export}

    def fetch(self, config: dict[str, Any]) -> SourceFetchResult:
        # Generic extraction is allowed only for explicitly configured company career URLs owned/approved by the source.
        mode = self._mode(config, ProviderMode.company_career_page)
        if not config.get("allowed"):
            raise ValueError("Company career ingestion requires config.allowed=true for the configured URL.")
        jobs = config.get("jobs") or []
        return SourceFetchResult(source=str(config.get("source") or self.provider_name), provider=self.provider_name, mode=mode, payload=jobs, jobs_found=len(jobs) if isinstance(jobs, list) else 0, metadata={"base_url": config.get("base_url")})

    def parse(self, fetch_result: SourceFetchResult) -> list[RawJobPosting]:
        payload = fetch_result.payload if isinstance(fetch_result.payload, list) else []
        return [RawJobPosting(source=fetch_result.source, provider=self.provider_name, mode=fetch_result.mode, raw=item) for item in payload if isinstance(item, dict)]

    def normalise(self, raw_jobs: list[RawJobPosting]) -> list[NormalizedJobPosting]:
        from app.services.ingestion.providers.csv_import import StructuredListProvider

        helper = StructuredListProvider()
        return helper.normalise(raw_jobs)
