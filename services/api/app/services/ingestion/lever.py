from __future__ import annotations

from typing import Any


from app.services.ingestion.http import IngestionHttpError, get_json
from app.services.ingestion.schemas import NormalizedJob
from app.services.ingestion.utils import (
    append_flags_to_description,
    clean_text,
    detect_employment_type,
    detect_remote_policy,
    parse_date,
    restricted_contractor_flags,
    split_location,
)

LEVER_URL = "https://api.lever.co/v0/postings/{company}"


class LeverClient:
    source_name = "lever"

    def fetch_jobs(self, config: dict[str, Any]) -> list[NormalizedJob]:
        company = str(config.get("company") or config.get("company_slug") or "").strip()
        company_name = str(config.get("company_name") or company).strip()
        if not company:
            raise ValueError("Lever ingestion requires config.company")
        if not company_name:
            raise ValueError("Lever ingestion requires config.company_name")

        url = LEVER_URL.format(company=company)
        try:
            payload = get_json(url, params={"mode": "json"})
        except IngestionHttpError as exc:
            raise RuntimeError(f"Could not fetch Lever jobs for company '{company}': {exc}") from exc
        if not isinstance(payload, list):
            raise RuntimeError("Lever response did not contain a postings list")

        normalized: list[NormalizedJob] = []
        for item in payload:
            if not isinstance(item, dict):
                continue
            categories = item.get("categories") if isinstance(item.get("categories"), dict) else {}
            location = clean_text(categories.get("location")) if categories else None
            commitment = clean_text(categories.get("commitment")) if categories else None
            description = clean_text(item.get("descriptionPlain") or item.get("description") or item.get("additionalPlain"))
            flags = restricted_contractor_flags(f"{item.get('text') or ''} {location or ''} {commitment or ''} {description}")
            description = append_flags_to_description(description, flags)
            city, country = split_location(location)
            normalized.append(
                NormalizedJob(
                    source=self.source_name,
                    external_job_id=str(item.get("id")) if item.get("id") is not None else None,
                    company_name=company_name,
                    title=clean_text(item.get("text")),
                    description=description,
                    city=city,
                    country=country,
                    remote_policy=detect_remote_policy(str(item.get("text") or ""), location, description),
                    seniority=clean_text(categories.get("team")) if categories and categories.get("team") else None,
                    employment_type=detect_employment_type(str(item.get("text") or ""), commitment, ""),
                    commitment=commitment,
                    location_text=location,
                    posted_date=parse_date(item.get("createdAt")),
                    apply_url=str(item.get("hostedUrl") or item.get("applyUrl")) if item.get("hostedUrl") or item.get("applyUrl") else None,
                    raw=item,
                )
            )
        return normalized
