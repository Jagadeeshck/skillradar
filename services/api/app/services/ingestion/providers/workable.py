from __future__ import annotations

from typing import Any

from app.services.ingestion.providers._http_ats import HttpAtsProvider, get_list
from app.services.ingestion.providers.base import NormalizedJobPosting, ProviderMode
from app.services.ingestion.utils import clean_text, parse_date

WORKABLE_URL = "https://apply.workable.com/api/v1/widget/accounts/{board_id}"


class WorkableProvider(HttpAtsProvider):
    provider_name = "workable"

    def fetch_items(self, board_id: str, config: dict[str, Any]) -> list[dict[str, Any]]:
        return get_list(WORKABLE_URL.format(board_id=board_id), {"details": "true"}, "jobs")

    def normalise_item(self, source: str, mode: ProviderMode, company_name: str, item: dict[str, Any]) -> NormalizedJobPosting | None:
        title = clean_text(item.get("title"))
        if not title:
            return None
        city = clean_text(item.get("city")) or None
        country = clean_text(item.get("country")) or None
        telecommuting = item.get("telecommuting")
        description = clean_text(item.get("description")) or title
        return NormalizedJobPosting(
            source=source,
            provider=self.provider_name,
            mode=mode,
            external_job_id=str(item.get("shortcode") or item.get("id")) if item.get("shortcode") or item.get("id") else None,
            company_name=company_name or "Unknown Company",
            title=title,
            description=description,
            city=city,
            country=country,
            commitment=clean_text(item.get("employment_type")) or None,
            location_text=", ".join(part for part in (city, country) if part) or None,
            is_remote=bool(telecommuting) and str(telecommuting).lower() != "false",
            posted_date=parse_date(item.get("published_on") or item.get("created_at")),
            apply_url=str(item.get("application_url") or item.get("url")) if item.get("application_url") or item.get("url") else None,
            raw=item,
        )
