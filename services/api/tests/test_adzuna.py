from __future__ import annotations

import logging
from unittest.mock import Mock

import pytest
from ats_helpers import load_fixture, patch_http

from app.models import IngestionRun, Job
from app.services.ingestion.providers import PROVIDER_REGISTRY
from app.services.ingestion.providers.base import ProviderNotConfigured
from app.services.ingestion.service import run_ingestion

SECRET = "super-secret-adzuna-key-123"


@pytest.fixture
def adzuna_keys(monkeypatch):  # type: ignore[no-untyped-def]
    monkeypatch.setattr("app.services.ingestion.providers.adzuna.settings.adzuna_app_id", "app-id-1")
    monkeypatch.setattr("app.services.ingestion.providers.adzuna.settings.adzuna_app_key", SECRET)
    monkeypatch.setattr("app.services.ingestion.providers.adzuna._sleep", lambda seconds: None)


def _mock_indexer(monkeypatch) -> None:  # type: ignore[no-untyped-def]
    monkeypatch.setattr("app.services.ingestion.service.JobSearchIndexer", lambda: Mock(index_job=Mock(return_value=True), index_jobs=Mock(return_value={"indexed": 0, "failed": 0})))


def test_fetch_without_keys_raises_not_configured(monkeypatch) -> None:
    monkeypatch.setattr("app.services.ingestion.providers.adzuna.settings.adzuna_app_id", "")
    monkeypatch.setattr("app.services.ingestion.providers.adzuna.settings.adzuna_app_key", "")
    with pytest.raises(ProviderNotConfigured):
        PROVIDER_REGISTRY["adzuna"]().fetch({})


def test_run_without_keys_is_skipped_and_logs_no_credentials(db_session, monkeypatch, caplog) -> None:
    monkeypatch.setattr("app.services.ingestion.providers.adzuna.settings.adzuna_app_id", "")
    monkeypatch.setattr("app.services.ingestion.providers.adzuna.settings.adzuna_app_key", "")
    with caplog.at_level(logging.DEBUG):
        run = run_ingestion(db_session, "adzuna", {"provider": "adzuna"})
    assert run.status == "skipped" and run.error_message == "not_configured"
    assert db_session.query(Job).count() == 0
    assert SECRET not in caplog.text


def test_parsing_discards_predicted_salary_and_maps_fields(adzuna_keys, monkeypatch) -> None:
    calls = patch_http(monkeypatch, lambda url, params: load_fixture("adzuna_gb.json"))
    provider = PROVIDER_REGISTRY["adzuna"]()
    result = provider.fetch({"source": "adzuna", "countries": ["gb"], "max_pages": 1})
    assert calls[0]["url"].endswith("/jobs/gb/search/1")
    assert calls[0]["params"]["results_per_page"] == 50 and calls[0]["params"]["category"] == "it-jobs"
    jobs = provider.normalise(provider.parse(result))
    assert len(jobs) == 3
    real, predicted, no_salary = jobs
    assert (real.salary_min, real.salary_max, real.currency, real.salary_period, real.salary_source) == (70000.0, 85000.0, "GBP", "year", "structured")
    assert real.commitment == "permanent" and real.company_name == "Example Analytics Ltd" and real.country == "GB"
    assert real.apply_url == "https://www.adzuna.co.uk/jobs/land/ad/4812345601" and real.posted_date is not None
    assert predicted.salary_min is None and predicted.salary_max is None and predicted.salary_source == "predicted"
    assert predicted.commitment == "contract"
    assert no_salary.salary_min is None and no_salary.commitment == "part_time"


def test_paging_sleeps_between_calls(adzuna_keys, monkeypatch) -> None:
    page = load_fixture("adzuna_gb.json")
    page["results"] = page["results"] * 17  # 51 results forces a second page
    patch_http(monkeypatch, lambda url, params: page if url.endswith("/1") else {"results": []})
    sleeps: list[float] = []
    monkeypatch.setattr("app.services.ingestion.providers.adzuna._sleep", sleeps.append)
    result = PROVIDER_REGISTRY["adzuna"]().fetch({"source": "adzuna", "countries": ["gb", "de"], "max_pages": 2})
    assert result.jobs_found == 102
    assert sleeps and all(value >= 2.5 for value in sleeps)


def test_end_to_end_stores_live_adzuna_job_without_predicted_salary(db_session, adzuna_keys, monkeypatch) -> None:
    patch_http(monkeypatch, lambda url, params: load_fixture("adzuna_gb.json"))
    _mock_indexer(monkeypatch)
    run = run_ingestion(db_session, "adzuna", {"provider": "adzuna", "countries": ["gb"], "max_pages": 1})
    assert run.status == "completed" and run.jobs_found == 3
    by_title = {job.title: job for job in db_session.query(Job).all()}
    assert by_title["Senior Data Engineer"].salary_min_annual == 70000
    assert by_title["DevOps Contractor"].salary_min is None and by_title["DevOps Contractor"].employment_type == "contract"


def test_http_error_never_contains_key(db_session, adzuna_keys, monkeypatch, caplog) -> None:
    from ats_helpers import FakeResponse

    patch_http(monkeypatch, lambda url, params: FakeResponse({}, status_code=403))
    with caplog.at_level(logging.DEBUG):
        run = run_ingestion(db_session, "adzuna", {"provider": "adzuna", "countries": ["gb"], "max_pages": 1})
    assert run.status == "failed"
    stored = db_session.query(IngestionRun).one()
    assert SECRET not in (stored.error_message or "") and "app-id-1" not in (stored.error_message or "")
    assert SECRET not in caplog.text
