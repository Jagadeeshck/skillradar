from __future__ import annotations
from datetime import datetime, timedelta, timezone
from unittest.mock import Mock
import pytest
from app.services.ingestion.providers.base import ProviderNotConfigured
from app.services.ingestion.schemas import NormalizedJob
def _job(source: str, **overrides) -> NormalizedJob:  # type: ignore[no-untyped-def]
    data = {
        "source": source,
        "external_job_id": f"{source}-1",
        "company_name": "Acme Ltd",
        "title": "Senior Platform Engineer",
        "description": "Python and Kubernetes platform work.",
        "city": "London",
        "country": "United Kingdom",
        "apply_url": f"https://{source}.example.com/1",
    }
    data.update(overrides)
    return NormalizedJob(**data)
@pytest.fixture
def run(db_session, monkeypatch):  # type: ignore[no-untyped-def]
    import app.services.ingestion.service as service
    monkeypatch.setattr(service, "JobSearchIndexer", lambda: Mock(index_job=Mock(return_value=True)))
    def _run(source: str, jobs: list[NormalizedJob], config: dict | None = None):  # type: ignore[no-untyped-def]
        class _Client:
            source_name = source
            def fetch_jobs(self, config):  # type: ignore[no-untyped-def]
                return jobs
        monkeypatch.delitem(service.PROVIDER_REGISTRY, source, raising=False)
        monkeypatch.setitem(service._CLIENTS, source, _Client)
        return service.run_ingestion(db_session, source, config or {})
    return _run
def test_same_job_on_two_sources_merges(db_session, run) -> None:  # type: ignore[no-untyped-def]
    from app.models import Job
    run("adzuna", [_job("adzuna", title="Senior Platform Engineer (m/f/d)")])
    second = run("greenhouse", [_job("greenhouse", company_name="ACME")])
    assert (second.jobs_created, second.jobs_updated) == (0, 1)
    job = db_session.query(Job).one()
    assert job.source == "adzuna"
    assert job.apply_url == "https://greenhouse.example.com/1"
    assert job.duplicate_sources == [{"source": "greenhouse", "external_job_id": "greenhouse-1", "apply_url": "https://greenhouse.example.com/1"}]
def test_adzuna_does_not_replace_ats_apply_url(db_session, run) -> None:  # type: ignore[no-untyped-def]
    from app.models import Job
    run("greenhouse", [_job("greenhouse")])
    run("adzuna", [_job("adzuna")])
    job = db_session.query(Job).one()
    assert job.source == "greenhouse"
    assert job.apply_url == "https://greenhouse.example.com/1"
    assert [item["source"] for item in job.duplicate_sources] == ["adzuna"]
def test_ats_apply_url_survives_aggregator_rerun(db_session, run) -> None:  # type: ignore[no-untyped-def]
    from app.models import Job
    run("adzuna", [_job("adzuna")])
    run("greenhouse", [_job("greenhouse")])
    run("adzuna", [_job("adzuna")])
    job = db_session.query(Job).one()
    assert job.apply_url == "https://greenhouse.example.com/1"
def test_same_source_two_cities_stays_two_rows(db_session, run) -> None:  # type: ignore[no-untyped-def]
    from app.models import Job
    run("greenhouse", [_job("greenhouse"), _job("greenhouse", external_job_id="g-2", city="Manchester")])
    assert db_session.query(Job).count() == 2
    assert {job.duplicate_sources == [] for job in db_session.query(Job)} == {True}
def test_salary_filled_from_duplicate(db_session, run) -> None:  # type: ignore[no-untyped-def]
    from app.models import Job
    run("greenhouse", [_job("greenhouse")])
    run("adzuna", [_job("adzuna", salary_min=60000, salary_max=80000, currency="GBP")])
    job = db_session.query(Job).one()
    assert (float(job.salary_min_annual), float(job.salary_max_annual)) == (60000.0, 80000.0)
    assert job.salary_source == "structured" and job.currency == "GBP"
def test_idempotent_rerun(db_session, run) -> None:  # type: ignore[no-untyped-def]
    from app.models import Job
    for _ in range(2):
        run("adzuna", [_job("adzuna")])
        run("greenhouse", [_job("greenhouse")])
    job = db_session.query(Job).one()
    assert len(job.duplicate_sources) == 1
def test_region_filter_drops_outside_but_keeps_unresolved(db_session, run) -> None:  # type: ignore[no-untyped-def]
    from app.models import Job
    run(
        "greenhouse",
        [
            _job("greenhouse", external_job_id="a", title="Berlin Dev", city="Berlin", country=None),
            _job("greenhouse", external_job_id="b", title="NYC Dev", city="New York", country="US"),
            _job("greenhouse", external_job_id="c", title="Mystery Dev", city="Atlantis", country=None),
        ],
    )
    titles = {job.title: job for job in db_session.query(Job)}
    assert set(titles) == {"Berlin Dev", "Mystery Dev"}
    assert (titles["Berlin Dev"].country_code, titles["Berlin Dev"].region) == ("DE", "eu")
def test_enrichment_sets_fields(db_session, run) -> None:  # type: ignore[no-untyped-def]
    from app.models import Job
    run("greenhouse", [_job("greenhouse", description="Hybrid role. £60,000 - £80,000 per year. This is a fixed-term contract position.")])
    job = db_session.query(Job).one()
    assert (job.country_code, job.region, job.work_mode, job.employment_type) == ("GB", "uk", "hybrid", "contract")
    assert (job.salary_source, job.salary_period, float(job.salary_min_annual)) == ("text", "year", 60000.0)
    assert len(job.dedup_key) == 64
def test_not_configured_provider_is_skipped(db_session, monkeypatch) -> None:  # type: ignore[no-untyped-def]
    import app.services.ingestion.service as service
    from app.models import JobSource
    class _Client:
        def fetch_jobs(self, config):  # type: ignore[no-untyped-def]
            raise ProviderNotConfigured("missing keys")
    monkeypatch.delitem(service.PROVIDER_REGISTRY, "adzuna", raising=False)
    monkeypatch.setitem(service._CLIENTS, "adzuna", _Client)
    db_session.add(JobSource(name="adzuna", provider="adzuna", mode="direct_public_api"))
    db_session.commit()
    run = service.run_ingestion(db_session, "adzuna", {})
    assert (run.status, run.error_message) == ("skipped", "not_configured")
    assert db_session.query(JobSource).one().last_failure_at is None
def test_jobs_without_a_board_key_use_the_legacy_stale_sweep(db_session, run) -> None:  # type: ignore[no-untyped-def]
    from app.models import Job
    run("adzuna", [_job("adzuna"), _job("adzuna", external_job_id="a-2", title="Data Engineer")])
    old = db_session.query(Job).filter(Job.title == "Data Engineer").one()
    old.last_seen_at = datetime.now(timezone.utc) - timedelta(days=20)
    db_session.commit()
    result = run("adzuna", [_job("adzuna")])
    db_session.expire_all()
    closed = db_session.query(Job).filter(Job.title == "Data Engineer").one()
    assert (closed.status, closed.closed_reason, result.jobs_closed) == ("closed", "removed", 1)
    assert closed.closed_at is not None
def test_board_job_is_not_closed_by_the_14_day_sweep_alone(db_session, run) -> None:  # type: ignore[no-untyped-def]
    from app.models import Job
    config = {"board_key": "greenhouse:acme"}
    run("greenhouse", [_job("greenhouse"), _job("greenhouse", external_job_id="g-2", title="Data Engineer")], config)
    old = db_session.query(Job).filter(Job.title == "Data Engineer").one()
    old.last_seen_at = datetime.now(timezone.utc) - timedelta(days=20)
    db_session.commit()
    run("greenhouse", [_job("greenhouse")], config)  # first miss: counted, not closed
    db_session.expire_all()
    assert {job.title: job.status for job in db_session.query(Job)} == {"Senior Platform Engineer": "open", "Data Engineer": "open"}
def test_empty_run_does_not_close_jobs(db_session, run) -> None:  # type: ignore[no-untyped-def]
    from app.models import Job
    run("greenhouse", [_job("greenhouse")])
    job = db_session.query(Job).one()
    job.last_seen_at = datetime.now(timezone.utc) - timedelta(days=30)
    db_session.commit()
    run("greenhouse", [])
    db_session.expire_all()
    assert db_session.query(Job).one().status == "open"
def test_http_helper_errors_hide_query_string_and_retry(monkeypatch: pytest.MonkeyPatch) -> None:
    import httpx
    from app.services.ingestion import http as ingestion_http
    calls = {"count": 0}
    class _Response:
        status_code = 503
        headers = {"Retry-After": "0"}
        def raise_for_status(self) -> None:
            raise httpx.HTTPStatusError("boom https://api.example.com/x?app_key=SECRET", request=Mock(), response=Mock())
    def _get(url, **kwargs):  # type: ignore[no-untyped-def]
        calls["count"] += 1
        assert kwargs["headers"]["User-Agent"]
        return _Response()
    monkeypatch.setattr(ingestion_http.httpx, "get", _get)
    monkeypatch.setattr(ingestion_http, "_sleep", lambda seconds: None)
    with pytest.raises(ingestion_http.IngestionHttpError) as excinfo:
        ingestion_http.get_json("https://api.example.com/x", params={"app_key": "SECRET"})
    assert calls["count"] == 3
    assert "SECRET" not in str(excinfo.value) and "app_key" not in str(excinfo.value)
