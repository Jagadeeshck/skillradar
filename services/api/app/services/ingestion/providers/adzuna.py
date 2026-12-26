from __future__ import annotations

import time
from typing import Any

from app.core.config import settings
from app.services.ingestion.http import IngestionHttpError, get_json
from app.services.ingestion.providers.base import JobSourceProvider, NormalizedJobPosting, ProviderMode, ProviderNotConfigured, RawJobPosting, SourceFetchResult
from app.services.ingestion.utils import clean_text, parse_date, split_location

ADZUNA_URL = "https://api.adzuna.com/v1/api/jobs/{country}/search/{page}"
RESULTS_PER_PAGE = 50
MIN_SECONDS_BETWEEN_CALLS = 2.5


def _sleep(seconds: float) -> None:
    time.sleep(seconds)


def is_configured() -> bool:
    return bool(settings.adzuna_app_id.strip() and settings.adzuna_app_key.strip())


class AdzunaProvider(JobSourceProvider):
    """Adzuna search API (free tier, key required). Keys are only sent as query params and never logged or put in errors."""

    provider_name = "adzuna"
    supported_modes = {ProviderMode.approved_partner_api, ProviderMode.direct_public_api}

    def fetch(self, config: dict[str, Any]) -> SourceFetchResult:
        if not is_configured():
            raise ProviderNotConfigured("adzuna")
        mode = self._mode(config, ProviderMode.approved_partner_api)
        countries = config.get("countries") or [item.strip().lower() for item in settings.adzuna_countries.split(",") if item.strip()]
        max_pages = max(1, int(config.get("max_pages") or settings.adzuna_max_pages))
        category = str(config.get("category") or settings.adzuna_category)
        items: list[dict[str, Any]] = []
        first = True
        for country in countries:
            country = str(country).lower()
            for page in range(1, max_pages + 1):
                if not first:
                    _sleep(MIN_SECONDS_BETWEEN_CALLS)
                first = False
                params = {
                    "app_id": settings.adzuna_app_id,
                    "app_key": settings.adzuna_app_key,
                    "results_per_page": RESULTS_PER_PAGE,
                    "category": category,
                    "content-type": "application/json",
                }
                try:
                    payload = get_json(ADZUNA_URL.format(country=country, page=page), params=params)
                except IngestionHttpError as exc:
                    raise RuntimeError(f"Could not fetch Adzuna jobs: {exc}") from None
                results = payload.get("results") if isinstance(payload, dict) else None
                if not isinstance(results, list):
                    raise RuntimeError("Adzuna response did not contain a results list")
                items.extend({**item, "_country": country} for item in results if isinstance(item, dict))
                if len(results) < RESULTS_PER_PAGE:
                    break
        return SourceFetchResult(source=str(config.get("source") or self.provider_name), provider=self.provider_name, mode=mode, payload=items, jobs_found=len(items))

    def parse(self, fetch_result: SourceFetchResult) -> list[RawJobPosting]:
        return [RawJobPosting(source=fetch_result.source, provider=self.provider_name, mode=fetch_result.mode, raw=item) for item in fetch_result.payload if isinstance(item, dict)]

    def normalise(self, raw_jobs: list[RawJobPosting]) -> list[NormalizedJobPosting]:
        jobs: list[NormalizedJobPosting] = []
        for raw_job in raw_jobs:
            item = raw_job.raw
            title = clean_text(item.get("title"))
            if not title:
                continue
            company = item.get("company") if isinstance(item.get("company"), dict) else {}
            location = item.get("location") if isinstance(item.get("location"), dict) else {}
            location_text = clean_text(location.get("display_name")) or None
            city, _ = split_location(location_text)
            predicted = str(item.get("salary_is_predicted") or "0") == "1"
            low = None if predicted else _number(item.get("salary_min"))
            high = None if predicted else _number(item.get("salary_max"))
            has_salary = low is not None or high is not None
            jobs.append(
                NormalizedJobPosting(
                    source=raw_job.source,
                    provider=self.provider_name,
                    mode=raw_job.mode,
                    external_job_id=str(item["id"]) if item.get("id") else None,
                    company_name=clean_text(company.get("display_name")) or "Unknown Company",
                    title=title,
                    description=clean_text(item.get("description")) or title,
                    city=city,
                    country=str(item.get("_country") or "").upper() or None,
                    commitment=clean_text(item.get("contract_type") or item.get("contract_time")) or None,
                    location_text=location_text,
                    salary_min=low,
                    salary_max=high,
                    currency=_currency(item.get("_country")) if has_salary else None,
                    salary_period="year" if has_salary else None,
                    salary_source="structured" if has_salary else ("predicted" if predicted else None),
                    posted_date=parse_date(item.get("created")),
                    apply_url=str(item["redirect_url"]) if item.get("redirect_url") else None,
                    raw={key: value for key, value in item.items() if key != "_country"},
                )
            )
        return jobs


def _number(value: Any) -> float | None:
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    return number if number > 0 else None


def _currency(country: Any) -> str | None:
    return {"gb": "GBP", "pl": "PLN", "ch": "CHF"}.get(str(country or "").lower(), "EUR" if str(country or "").lower() in {"de", "nl", "fr", "es", "at", "be", "it"} else None)
