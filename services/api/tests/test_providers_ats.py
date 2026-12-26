from __future__ import annotations

from ats_helpers import load_fixture, patch_http

from app.services.ingestion.greenhouse import GreenhouseClient
from app.services.ingestion.normalize import normalize_employment_type, normalize_salary, normalize_work_mode
from app.services.ingestion.providers import PROVIDER_REGISTRY
from app.services.ingestion.providers.base import ProviderMode


def _run(provider_name: str, config: dict):  # type: ignore[no-untyped-def]
    provider = PROVIDER_REGISTRY[provider_name]()
    result = provider.fetch({"source": provider_name, **config})
    return provider.normalise(provider.parse(result))


def test_ashby_maps_workplace_salary_and_dates(monkeypatch) -> None:
    calls = patch_http(monkeypatch, lambda url, params: load_fixture("ashby_board.json"))
    jobs = _run("ashby", {"board_id": "snyk", "company_name": "Snyk"})
    assert calls[0]["url"].endswith("/job-board/snyk") and calls[0]["params"] == {"includeCompensation": "true"}
    assert len(jobs) == 3
    remote = jobs[0]
    assert remote.company_name == "Snyk" and remote.mode == ProviderMode.public_ats_feed
    assert remote.is_remote is True and remote.commitment == "permanent"
    assert (remote.salary_min, remote.salary_max, remote.currency, remote.salary_period) == (97000.0, 121000.0, "EUR", "year")
    assert remote.posted_date is not None and remote.apply_url
    annual = normalize_salary(remote.salary_min, remote.salary_max, remote.currency, remote.salary_period)
    assert annual is not None and annual.currency == "EUR"
    onsite = jobs[1]
    assert onsite.remote_policy == "onsite" and onsite.is_remote is False
    hybrid = jobs[2]
    assert hybrid.remote_policy == "hybrid" and hybrid.salary_min is None
    assert normalize_work_mode(hybrid.remote_policy, hybrid.is_remote, hybrid.title, hybrid.location_text, "") == "hybrid"


def test_ashby_structured_mode_still_works() -> None:
    provider = PROVIDER_REGISTRY["ashby"]()
    result = provider.fetch({"source": "ashby", "mode": "approved_feed", "jobs": [{"id": "1", "title": "Data Engineer", "company_name": "Acme", "description": "SQL"}]})
    jobs = provider.normalise(provider.parse(result))
    assert [job.title for job in jobs] == ["Data Engineer"]


def test_ashby_rejects_invalid_board_id(monkeypatch) -> None:
    import pytest

    patch_http(monkeypatch, lambda url, params: {})
    with pytest.raises(ValueError):
        _run("ashby", {"board_id": "../etc"})


def test_workable_widget_mapping(monkeypatch) -> None:
    calls = patch_http(monkeypatch, lambda url, params: load_fixture("workable_widget.json"))
    jobs = _run("workable", {"board_id": "huggingface", "company_name": "Hugging Face"})
    assert calls[0]["params"] == {"details": "true"}
    assert len(jobs) == 3
    first = jobs[0]
    assert first.is_remote is True and first.country == "France" and first.city == "Paris"
    assert first.apply_url and first.apply_url.endswith("/apply")
    assert first.external_job_id and first.posted_date is not None
    assert normalize_employment_type(first.title, first.commitment, "") == "permanent"


def test_smartrecruiters_list_then_detail(monkeypatch) -> None:
    detail = load_fixture("smartrecruiters_detail.json")
    listing = load_fixture("smartrecruiters_list.json")

    def router(url: str, params: dict):  # type: ignore[no-untyped-def]
        if url.endswith("/postings"):
            return listing
        posting_id = url.rsplit("/", 1)[-1]
        return {**detail, "id": posting_id} if posting_id == detail["id"] else {**listing["content"][0], "id": posting_id}

    calls = patch_http(monkeypatch, router)
    jobs = _run("smartrecruiters", {"board_id": "Canva", "company_name": "Canva", "max_postings": 2})
    assert len([call for call in calls if call["url"].endswith("/postings")]) == 1
    assert len([call for call in calls if not call["url"].endswith("/postings")]) == 2
    first = jobs[0]
    assert first.external_job_id == detail["id"] and first.country == "GB" and first.city == "London"
    assert first.remote_policy == "hybrid" and first.is_remote is False
    assert first.commitment == "permanent" and first.posted_date is not None
    assert len(first.description) > len(first.title)


def test_smartrecruiters_skips_postings_outside_regions(monkeypatch) -> None:
    listing = load_fixture("smartrecruiters_list.json")
    listing["content"][0]["location"]["country"] = "au"
    calls = patch_http(monkeypatch, lambda url, params: listing if url.endswith("/postings") else {**listing["content"][1]})
    jobs = _run("smartrecruiters", {"board_id": "Canva", "company_name": "Canva"})
    assert len(jobs) == 2
    assert len([call for call in calls if not call["url"].endswith("/postings")]) == 2


def test_greenhouse_pay_input_ranges_become_structured_salary(monkeypatch) -> None:
    calls = patch_http(monkeypatch, lambda url, params: load_fixture("greenhouse_board.json"))
    jobs = GreenhouseClient().fetch_jobs({"board_token": "elastic", "company_name": "Elastic"})
    assert calls[0]["params"]["pay_transparency"] == "true"
    with_pay = jobs[0]
    assert (with_pay.salary_min, with_pay.currency, with_pay.salary_period, with_pay.salary_source) == (50900.0, "EUR", "year", "structured")
    assert with_pay.salary_max and with_pay.salary_max > with_pay.salary_min
    assert jobs[2].salary_min is None and jobs[2].salary_source is None


def test_lever_fixture_parses_without_salary(monkeypatch) -> None:
    from app.services.ingestion.lever import LeverClient

    patch_http(monkeypatch, lambda url, params: load_fixture("lever_postings.json"))
    jobs = LeverClient().fetch_jobs({"company": "zopa", "company_name": "Zopa"})
    assert len(jobs) == 3 and all(job.salary_min is None for job in jobs)
    assert jobs[0].location_text == "London"


def test_end_to_end_ashby_run_stores_salary(db_session, monkeypatch) -> None:
    from unittest.mock import Mock

    from app.models import Job
    from app.services.ingestion.service import run_ingestion

    patch_http(monkeypatch, lambda url, params: load_fixture("ashby_board.json"))
    monkeypatch.setattr("app.services.ingestion.service.JobSearchIndexer", lambda: Mock(index_job=Mock(return_value=True), index_jobs=Mock(return_value={"indexed": 0, "failed": 0})))
    run = run_ingestion(db_session, "ashby", {"provider": "ashby", "board_id": "snyk", "company_name": "Snyk"})
    assert run.status == "completed" and run.jobs_found == 3
    salaried = db_session.query(Job).filter(Job.salary_min_annual.isnot(None)).all()
    assert len(salaried) >= 1 and salaried[0].salary_source == "structured" and salaried[0].currency in {"EUR", "GBP"}
