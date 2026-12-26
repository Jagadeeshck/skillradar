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

GREENHOUSE_URL = "https://boards-api.greenhouse.io/v1/boards/{board_token}/jobs"


class GreenhouseClient:
    source_name = "greenhouse"

    def fetch_jobs(self, config: dict[str, Any]) -> list[NormalizedJob]:
        board_token = str(config.get("board_token") or "").strip()
        company_name = str(config.get("company_name") or board_token).strip()
        if not board_token:
            raise ValueError("Greenhouse ingestion requires config.board_token")
        if not company_name:
            raise ValueError("Greenhouse ingestion requires config.company_name")

        url = GREENHOUSE_URL.format(board_token=board_token)
        try:
            payload = get_json(url, params={"content": "true", "pay_transparency": "true"})
        except IngestionHttpError as exc:
            raise RuntimeError(f"Could not fetch Greenhouse jobs for board '{board_token}': {exc}") from exc
        jobs = payload.get("jobs") if isinstance(payload, dict) else None
        if not isinstance(jobs, list):
            raise RuntimeError("Greenhouse response did not contain a jobs list")

        normalized: list[NormalizedJob] = []
        for item in jobs:
            if not isinstance(item, dict):
                continue
            location = _location_name(item.get("location"))
            description = clean_text(item.get("content") or item.get("description"))
            flags = restricted_contractor_flags(f"{item.get('title') or ''} {location or ''} {description}")
            description = append_flags_to_description(description, flags)
            city, country = split_location(location)
            pay_min, pay_max, pay_currency = _pay_range(item.get("pay_input_ranges"))
            normalized.append(
                NormalizedJob(
                    source=self.source_name,
                    external_job_id=str(item.get("id")) if item.get("id") is not None else None,
                    company_name=company_name,
                    title=clean_text(item.get("title")),
                    description=description,
                    city=city,
                    country=country,
                    remote_policy=detect_remote_policy(str(item.get("title") or ""), location, description),
                    employment_type=detect_employment_type(str(item.get("title") or ""), None, ""),
                    location_text=location,
                    salary_min=pay_min,
                    salary_max=pay_max,
                    currency=pay_currency,
                    salary_period="year" if pay_min is not None or pay_max is not None else None,
                    salary_source="structured" if pay_min is not None or pay_max is not None else None,
                    posted_date=parse_date(item.get("updated_at") or item.get("created_at")),
                    apply_url=str(item.get("absolute_url")) if item.get("absolute_url") else None,
                    raw=item,
                )
            )
        return normalized


def _location_name(value: Any) -> str | None:
    if isinstance(value, dict):
        name = value.get("name")
        return clean_text(name) if name else None
    return clean_text(value) if value else None

def _pay_range(value: Any) -> tuple[float | None, float | None, str | None]:
    """First published pay range (Greenhouse pay_input_ranges, amounts in cents, annual)."""
    if not isinstance(value, list):
        return None, None, None
    for entry in value:
        if not isinstance(entry, dict):
            continue
        low, high = entry.get("min_cents"), entry.get("max_cents")
        if not isinstance(low, (int, float)) and not isinstance(high, (int, float)):
            continue
        currency = entry.get("currency_type")
        return (
            float(low) / 100 if isinstance(low, (int, float)) else None,
            float(high) / 100 if isinstance(high, (int, float)) else None,
            str(currency) if currency else None,
        )
    return None, None, None
