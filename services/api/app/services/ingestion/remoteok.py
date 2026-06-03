from __future__ import annotations

from typing import Any

import httpx

from app.services.ingestion.schemas import NormalizedJob
from app.services.ingestion.utils import clean_text, detect_employment_type, parse_date, split_location

REMOTEOK_URL = "https://remoteok.com/api"
HTTP_TIMEOUT_SECONDS = 10.0


class RemoteOKClient:
    """RemoteOK exposes a public API-style feed; use respectfully and do not poll aggressively."""

    source_name = "remoteok"

    def fetch_jobs(self, config: dict[str, Any]) -> list[NormalizedJob]:
        tag = str(config.get("tag") or "").strip().lower()
        url = f"{REMOTEOK_URL}/{tag}" if tag else REMOTEOK_URL
        try:
            response = httpx.get(
                url,
                headers={"User-Agent": "SkillRadar job-feed ingestion (+https://github.com/Jagadeeshck/skillradar)"},
                timeout=HTTP_TIMEOUT_SECONDS,
            )
            response.raise_for_status()
        except httpx.HTTPError as exc:
            raise RuntimeError(f"Could not fetch RemoteOK public API feed: {exc}") from exc

        payload = response.json()
        if not isinstance(payload, list):
            raise RuntimeError("RemoteOK response did not contain a postings list")
        postings = [item for item in payload if isinstance(item, dict) and item.get("id")]
        normalized: list[NormalizedJob] = []
        for item in postings:
            company_name = clean_text(item.get("company") or "RemoteOK")
            location = clean_text(item.get("location")) or "Remote"
            city, country = split_location(location)
            description = clean_text(item.get("description"))
            normalized.append(
                NormalizedJob(
                    source=self.source_name,
                    external_job_id=str(item.get("id")),
                    company_name=company_name,
                    title=clean_text(item.get("position")),
                    description=description,
                    city=city or "Remote",
                    country=country,
                    remote_policy=_remote_policy_for_country(country),
                    employment_type=detect_employment_type(str(item.get("position") or ""), None, description),
                    salary_min=float(item["salary_min"]) if item.get("salary_min") else None,
                    salary_max=float(item["salary_max"]) if item.get("salary_max") else None,
                    currency=str(item.get("salary_currency")) if item.get("salary_currency") else None,
                    posted_date=parse_date(item.get("date")),
                    apply_url=str(item.get("url")) if item.get("url") else None,
                    raw=item,
                )
            )
        return normalized


def _remote_policy_for_country(country: str | None) -> str:
    if country and country.upper() in {"US", "USA"}:
        return "remote_us_only"
    return "remote_worldwide"
