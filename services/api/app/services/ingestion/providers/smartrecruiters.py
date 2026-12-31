from __future__ import annotations

import logging
from typing import Any

from app.core.config import settings
from app.services.ingestion.http import IngestionHttpError, get_json
from app.services.ingestion.providers._http_ats import HttpAtsProvider
from app.services.ingestion.providers.base import NormalizedJobPosting, ProviderMode
from app.services.ingestion.utils import clean_text, parse_date
from app.services.regions import COUNTRY_TO_REGION

logger = logging.getLogger(__name__)
LIST_URL = "https://api.smartrecruiters.com/v1/companies/{board_id}/postings"
DETAIL_URL = "https://api.smartrecruiters.com/v1/companies/{board_id}/postings/{posting_id}"
PAGE_SIZE = 100
DEFAULT_MAX_POSTINGS = 100


class SmartRecruitersProvider(HttpAtsProvider):
    provider_name = "smartrecruiters"

    def fetch_items(self, board_id: str, config: dict[str, Any]) -> list[dict[str, Any]]:
        max_postings = max(1, min(int(config.get("max_postings") or DEFAULT_MAX_POSTINGS), 500))
        listed: list[dict[str, Any]] = []
        offset = 0
        total_found = 0
        while len(listed) < max_postings:
            payload = get_json(LIST_URL.format(board_id=board_id), params={"limit": PAGE_SIZE, "offset": offset})
            content = payload.get("content") if isinstance(payload, dict) else None
            if not isinstance(content, list):
                raise RuntimeError("Response did not contain the expected list")
            listed.extend(item for item in content if isinstance(item, dict) and _region_ok(item))
            total_found = int(payload.get("totalFound") or 0)
            offset += PAGE_SIZE
            if len(content) < PAGE_SIZE:
                # A short page before totalFound means the listing stopped early.
                if offset - PAGE_SIZE + len(content) < total_found:
                    self.fetch_complete = False
                break
            if offset >= total_found:
                break
        else:
            # The loop ended on the max_postings cap while more pages exist.
            self.fetch_complete = False
        if len(listed) > max_postings:
            self.fetch_complete = False
        items: list[dict[str, Any]] = []
        for entry in listed[:max_postings]:
            posting_id = str(entry.get("id") or "")
            if not posting_id:
                continue
            try:
                detail = get_json(DETAIL_URL.format(board_id=board_id, posting_id=posting_id))
            except IngestionHttpError as exc:
                logger.warning("smartrecruiters detail fetch failed: %s", exc.__class__.__name__)
                detail = None
            items.append({**entry, **(detail if isinstance(detail, dict) else {})})
        return items

    def normalise_item(self, source: str, mode: ProviderMode, company_name: str, item: dict[str, Any]) -> NormalizedJobPosting | None:
        title = clean_text(item.get("name"))
        if not title:
            return None
        location = item.get("location") if isinstance(item.get("location"), dict) else {}
        city = clean_text(location.get("city")) or None
        country = clean_text(location.get("country")).upper() or None
        employment = item.get("typeOfEmployment") if isinstance(item.get("typeOfEmployment"), dict) else {}
        company = item.get("company") if isinstance(item.get("company"), dict) else {}
        posting_id = str(item.get("id") or "")
        apply_url = item.get("applyUrl") or item.get("postingUrl")
        if not apply_url and company.get("identifier") and posting_id:
            apply_url = f"https://jobs.smartrecruiters.com/{company['identifier']}/{posting_id}"
        return NormalizedJobPosting(
            source=source,
            provider=self.provider_name,
            mode=mode,
            external_job_id=posting_id or None,
            company_name=company_name or clean_text(company.get("name")) or "Unknown Company",
            title=title,
            description=_description(item) or title,
            city=city,
            country=country,
            remote_policy="hybrid" if location.get("hybrid") else None,
            commitment=clean_text(employment.get("id")) or None,
            location_text=clean_text(location.get("fullLocation")) or None,
            is_remote=bool(location.get("remote")),
            posted_date=parse_date(item.get("releasedDate")),
            apply_url=str(apply_url) if apply_url else None,
            raw=item,
        )


def _description(item: dict[str, Any]) -> str:
    job_ad = item.get("jobAd") if isinstance(item.get("jobAd"), dict) else {}
    sections = job_ad.get("sections") if isinstance(job_ad.get("sections"), dict) else {}
    parts = [clean_text(section.get("text")) for section in sections.values() if isinstance(section, dict)]
    return " ".join(part for part in parts if part)


def _region_ok(entry: dict[str, Any]) -> bool:
    """Skip detail calls for postings clearly outside the ingested regions."""
    allowed = {item.strip().lower() for item in settings.ingestion_regions.split(",") if item.strip()}
    if not allowed or "all" in allowed:
        return True
    location = entry.get("location") if isinstance(entry.get("location"), dict) else {}
    country = str(location.get("country") or "").upper()
    if not country:
        return True
    return COUNTRY_TO_REGION.get(country) in allowed

