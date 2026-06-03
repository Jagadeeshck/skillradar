from __future__ import annotations

from typing import Any

import httpx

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

GREENHOUSE_URL = "https://boards-api.greenhouse.io/v1/boards/{board_token}/jobs?content=true"
HTTP_TIMEOUT_SECONDS = 10.0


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
            response = httpx.get(url, timeout=HTTP_TIMEOUT_SECONDS)
            response.raise_for_status()
        except httpx.HTTPError as exc:
            raise RuntimeError(f"Could not fetch Greenhouse jobs for board '{board_token}': {exc}") from exc

        payload = response.json()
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
                    employment_type=detect_employment_type(str(item.get("title") or ""), None, description),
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
