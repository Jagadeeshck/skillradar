"""Optional HR facts for companies: UK gender pay gap open data (CSV import) and Companies House (needs an API key).

Neither source is read at request time. Results are stored in companies.facts and served from there.
The pay gap CSV column names were checked against the live download (2025 file, see docs/company-profiles.md).
"""
from __future__ import annotations

import csv
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import httpx
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import settings
from app.models import Company
from app.services.companies import normalize_company_name

PAY_GAP_SOURCE = "UK Government gender pay gap service, Open Government Licence v3.0"
COMPANIES_HOUSE_BASE_URL = "https://api.company-information.service.gov.uk"
_PAY_GAP_COLUMNS = {
    "mean_hourly_percent": "DiffMeanHourlyPercent",
    "median_hourly_percent": "DiffMedianHourlyPercent",
    "mean_bonus_percent": "DiffMeanBonusPercent",
    "median_bonus_percent": "DiffMedianBonusPercent",
    "male_bonus_percent": "MaleBonusPercent",
    "female_bonus_percent": "FemaleBonusPercent",
}


def _number(value: str | None) -> float | None:
    try:
        return float((value or "").strip())
    except ValueError:
        return None


def _year(value: str | None) -> int | None:
    text = (value or "").strip()
    for fmt in ("%Y/%m/%d %H:%M:%S", "%Y/%m/%d", "%Y-%m-%d %H:%M:%S", "%Y-%m-%d", "%d/%m/%Y %H:%M:%S", "%d/%m/%Y"):
        try:
            return datetime.strptime(text, fmt).year
        except ValueError:
            continue
    return None


def import_gender_pay_gap(db: Session, csv_path: str | Path) -> dict[str, int]:
    """Match CSV employers to companies by normalized name and store the latest reporting year in facts['gender_pay_gap']."""
    latest: dict[str, tuple[int, dict[str, Any]]] = {}
    rows = 0
    with open(csv_path, newline="", encoding="utf-8-sig") as handle:
        for row in csv.DictReader(handle):
            rows += 1
            key = normalize_company_name(row.get("EmployerName"))
            if not key:
                continue
            year = _year(row.get("DueDate")) or _year(row.get("DateSubmitted")) or 0
            if key in latest and latest[key][0] >= year:
                continue
            fact: dict[str, Any] = {name: _number(row.get(column)) for name, column in _PAY_GAP_COLUMNS.items()}
            fact.update({"reporting_year": year or None, "source": PAY_GAP_SOURCE})
            latest[key] = (year, fact)
    matched = 0
    for company in db.scalars(select(Company).where(Company.normalized_name.in_(list(latest)))):
        company.facts = {**(company.facts or {}), "gender_pay_gap": latest[company.normalized_name][1]}
        matched += 1
    db.flush()
    return {"rows": rows, "employers": len(latest), "matched_companies": matched}


class CompaniesHouseClient:
    """Minimal read-only client. Returns None for everything while no API key is configured."""

    def __init__(self, api_key: str | None = None, client: httpx.Client | None = None, base_url: str = COMPANIES_HOUSE_BASE_URL) -> None:
        self.api_key = settings.companies_house_api_key if api_key is None else api_key
        self._client = client or httpx.Client(timeout=10.0, headers={"User-Agent": "SkillRadar-probe/1.0"})
        self.base_url = base_url.rstrip("/")

    def _get(self, path: str, params: dict[str, Any] | None = None) -> dict[str, Any] | None:
        response = self._client.get(f"{self.base_url}{path}", params=params, auth=(self.api_key, ""))
        if response.status_code != 200:
            return None
        return response.json()

    def lookup(self, name: str) -> dict[str, Any] | None:
        if not self.api_key:
            return None
        wanted = normalize_company_name(name)
        found = self._get("/search/companies", {"q": name, "items_per_page": 5})
        for item in (found or {}).get("items", []):
            if normalize_company_name(item.get("title")) == wanted and item.get("company_number"):
                profile = self._get(f"/company/{item['company_number']}")
                if profile is None:
                    return None
                return {
                    "company_number": profile.get("company_number"),
                    "status": profile.get("company_status"),
                    "incorporated": profile.get("date_of_creation"),
                    "sic_codes": profile.get("sic_codes") or [],
                    "fetched_at": datetime.now(UTC).date().isoformat(),
                }
        return None


def enrich_with_companies_house(db: Session, company: Company, client: CompaniesHouseClient) -> bool:
    result = client.lookup(company.name)
    if result is None:
        return False
    company.facts = {**(company.facts or {}), "companies_house": result}
    db.flush()
    return True
