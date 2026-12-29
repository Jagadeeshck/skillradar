from __future__ import annotations

from pathlib import Path

import httpx

from app.models import Company
from app.services.hr_sources import CompaniesHouseClient, enrich_with_companies_house, import_gender_pay_gap

CSV = Path(__file__).parent / "fixtures" / "pay_gap_sample.csv"


def test_pay_gap_import_matches_by_normalized_name_and_keeps_latest_year(db_session):
    company = Company(name="Acme Widgets", normalized_name="acme widgets")
    other = Company(name="Not In File", normalized_name="not in file")
    db_session.add_all([company, other])
    db_session.commit()
    result = import_gender_pay_gap(db_session, CSV)
    db_session.commit()
    assert result == {"rows": 3, "employers": 2, "matched_companies": 1}
    db_session.refresh(company)
    fact = company.facts["gender_pay_gap"]
    assert fact["reporting_year"] == 2025 and fact["mean_hourly_percent"] == 9.1 and fact["female_bonus_percent"] == 38.0
    assert "Open Government Licence" in fact["source"]
    assert other.facts == {}


def _transport(calls):  # type: ignore[no-untyped-def]
    def handler(request: httpx.Request) -> httpx.Response:
        calls.append(request)
        if request.url.path == "/search/companies":
            return httpx.Response(200, json={"items": [{"title": "ACME WIDGETS LIMITED", "company_number": "01234567"}]})
        return httpx.Response(200, json={"company_number": "01234567", "company_status": "active", "date_of_creation": "1999-01-01", "sic_codes": ["62012"]})

    return httpx.MockTransport(handler)


def test_companies_house_without_key_makes_no_request():
    calls: list[httpx.Request] = []
    client = CompaniesHouseClient(api_key="", client=httpx.Client(transport=_transport(calls)))
    assert client.lookup("Acme Widgets") is None
    assert calls == []


def test_companies_house_lookup_is_cached_into_facts(db_session):
    calls: list[httpx.Request] = []
    client = CompaniesHouseClient(api_key="test-key", client=httpx.Client(transport=_transport(calls)))
    company = Company(name="Acme Widgets", normalized_name="acme widgets")
    db_session.add(company)
    db_session.commit()
    assert enrich_with_companies_house(db_session, company, client) is True
    facts = company.facts["companies_house"]
    assert facts["company_number"] == "01234567" and facts["status"] == "active" and facts["sic_codes"] == ["62012"]
    assert all(call.headers["authorization"].startswith("Basic ") for call in calls)


def test_companies_house_ignores_non_matching_names():
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json={"items": [{"title": "SOMETHING ELSE LTD", "company_number": "1"}]})

    client = CompaniesHouseClient(api_key="k", client=httpx.Client(transport=httpx.MockTransport(handler)))
    assert client.lookup("Acme Widgets") is None


def test_pay_gap_year_parses_the_live_slash_date_format():
    from app.services.hr_sources import _year
    assert _year("2026/04/05 00:00:00") == 2026 and _year("2025/03/27 13:34:41") == 2025
