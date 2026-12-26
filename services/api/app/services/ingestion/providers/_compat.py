from __future__ import annotations

from typing import Any

from app.services.ingestion.schemas import NormalizedJob
from app.services.ingestion.providers.base import JobSourceProvider, NormalizedJobPosting, ProviderMode, RawJobPosting, SourceFetchResult


class ExistingClientProvider(JobSourceProvider):
    client_cls: type
    default_mode = ProviderMode.public_ats_feed
    supported_modes = {ProviderMode.public_ats_feed, ProviderMode.direct_public_api}

    def fetch(self, config: dict[str, Any]) -> SourceFetchResult:
        mode = self._mode(config, self.default_mode)
        jobs = self.client_cls().fetch_jobs(config)
        payload = [job.model_dump() for job in jobs]
        return SourceFetchResult(source=self.provider_name, provider=self.provider_name, mode=mode, payload=payload, jobs_found=len(payload))

    def parse(self, fetch_result: SourceFetchResult) -> list[RawJobPosting]:
        return [RawJobPosting(source=fetch_result.source, provider=self.provider_name, mode=fetch_result.mode, raw=item) for item in fetch_result.payload if isinstance(item, dict)]

    def normalise(self, raw_jobs: list[RawJobPosting]) -> list[NormalizedJobPosting]:
        normalised: list[NormalizedJobPosting] = []
        for raw_job in raw_jobs:
            item = raw_job.raw
            normalised.append(NormalizedJobPosting(provider=self.provider_name, mode=raw_job.mode, **item))
        return normalised


def to_legacy_job(job: NormalizedJobPosting) -> NormalizedJob:
    return NormalizedJob(
        source=job.source,
        external_job_id=job.external_job_id,
        company_name=job.company_name,
        title=job.title,
        description=job.description,
        city=job.city,
        country=job.country,
        remote_policy=job.remote_policy,
        seniority=job.seniority,
        employment_type=job.employment_type,
        salary_min=job.salary_min,
        salary_max=job.salary_max,
        currency=job.currency,
        salary_period=job.salary_period,
        salary_source=job.salary_source,
        commitment=job.commitment,
        location_text=job.location_text,
        is_remote=job.is_remote,
        posted_date=job.posted_date,
        apply_url=job.apply_url,
        raw=job.raw,
    )
