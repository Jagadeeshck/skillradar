from __future__ import annotations

import re
from typing import Any

from app.services.ingestion.providers._http_ats import HttpAtsProvider, get_list
from app.services.ingestion.providers.base import NormalizedJobPosting, ProviderMode
from app.services.ingestion.utils import clean_text, parse_date, split_location

ASHBY_URL = "https://api.ashbyhq.com/posting-api/job-board/{board_id}"
_INTERVAL_RE = re.compile(r"(YEAR|MONTH|WEEK|DAY|HOUR)", re.I)
_EMPLOYMENT = {"fulltime": "permanent", "parttime": "part time", "intern": "internship", "contract": "contract", "temporary": "temporary"}


class AshbyProvider(HttpAtsProvider):
    provider_name = "ashby"

    def fetch_items(self, board_id: str, config: dict[str, Any]) -> list[dict[str, Any]]:
        items = get_list(ASHBY_URL.format(board_id=board_id), {"includeCompensation": "true"}, "jobs")
        return [item for item in items if item.get("isListed") is not False]

    def normalise_item(self, source: str, mode: ProviderMode, company_name: str, item: dict[str, Any]) -> NormalizedJobPosting | None:
        title = clean_text(item.get("title"))
        if not title:
            return None
        location = clean_text(item.get("location")) or None
        country = _address_country(item.get("address"))
        city, location_country = split_location(location)
        workplace = str(item.get("workplaceType") or "").lower()
        salary_min, salary_max, currency, period = _salary(item.get("compensation"))
        has_salary = salary_min is not None or salary_max is not None
        description = clean_text(item.get("descriptionPlain") or item.get("descriptionHtml")) or title
        return NormalizedJobPosting(
            source=source,
            provider=self.provider_name,
            mode=mode,
            external_job_id=str(item["id"]) if item.get("id") else None,
            company_name=company_name or "Unknown Company",
            title=title,
            description=description,
            city=city,
            country=country or location_country,
            remote_policy={"hybrid": "hybrid", "onsite": "onsite"}.get(workplace),
            employment_type=None,
            commitment=_EMPLOYMENT.get(str(item.get("employmentType") or "").lower()),
            location_text=location,
            is_remote=workplace == "remote",
            salary_min=salary_min,
            salary_max=salary_max,
            currency=currency,
            salary_period=period,
            salary_source="structured" if has_salary else None,
            posted_date=parse_date(item.get("publishedAt")),
            apply_url=str(item.get("applyUrl") or item.get("jobUrl")) if item.get("applyUrl") or item.get("jobUrl") else None,
            raw=item,
        )


def _address_country(address: Any) -> str | None:
    postal = address.get("postalAddress") if isinstance(address, dict) else None
    value = postal.get("addressCountry") if isinstance(postal, dict) else None
    return clean_text(value) or None


def _salary(compensation: Any) -> tuple[float | None, float | None, str | None, str | None]:
    components = compensation.get("summaryComponents") if isinstance(compensation, dict) else None
    for component in components or []:
        if not isinstance(component, dict) or component.get("compensationType") != "Salary":
            continue
        low, high = component.get("minValue"), component.get("maxValue")
        if low is None and high is None:
            continue
        match = _INTERVAL_RE.search(str(component.get("interval") or ""))
        return (
            float(low) if low is not None else None,
            float(high) if high is not None else None,
            str(component.get("currencyCode") or "") or None,
            match.group(1).lower() if match else "year",
        )
    return None, None, None, None
