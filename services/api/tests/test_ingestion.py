from __future__ import annotations

from datetime import date
from typing import Any
from unittest.mock import Mock

import pytest

from app.services.ingestion.schemas import NormalizedJob


class _MockResponse:
    def __init__(self, payload: Any) -> None:
        self._payload = payload

    def raise_for_status(self) -> None:
        return None

    def json(self) -> Any:
        return self._payload


def test_greenhouse_parser_normalizes_public_board_json(monkeypatch: pytest.MonkeyPatch) -> None:
    from app.services.ingestion.greenhouse import GreenhouseClient

    monkeypatch.setattr(
        "app.services.ingestion.http.httpx.get",
        lambda url, **kwargs: _MockResponse(
            {
                "jobs": [
                    {
                        "id": 123,
                        "title": "Remote Platform Contractor",
                        "content": "<p>Build Kubernetes and AWS platforms. No C2C.</p>",
                        "location": {"name": "Remote, US"},
                        "absolute_url": "https://boards.greenhouse.io/acme/jobs/123",
                        "updated_at": "2026-05-01T12:00:00Z",
                    }
                ]
            }
        ),
    )

    jobs = GreenhouseClient().fetch_jobs({"board_token": "acme", "company_name": "Acme"})

    assert len(jobs) == 1
    assert jobs[0].source == "greenhouse"
    assert jobs[0].external_job_id == "123"
    assert jobs[0].company_name == "Acme"
    assert jobs[0].city == "Remote"
    assert jobs[0].country == "US"
    assert jobs[0].remote_policy == "remote_us_only"
    assert jobs[0].employment_type == "contract"
    assert jobs[0].posted_date == date(2026, 5, 1)
    assert "SkillRadar contractor fit flags: no C2C." in jobs[0].description


def test_lever_parser_normalizes_public_postings_json(monkeypatch: pytest.MonkeyPatch) -> None:
    from app.services.ingestion.lever import LeverClient

    monkeypatch.setattr(
        "app.services.ingestion.http.httpx.get",
        lambda url, **kwargs: _MockResponse(
            [
                {
                    "id": "abc-123",
                    "text": "Senior Search Engineer",
                    "descriptionPlain": "Required Java and Elasticsearch experience for remote worldwide contract work.",
                    "categories": {"location": "Remote", "team": "Engineering", "commitment": "Contract"},
                    "hostedUrl": "https://jobs.lever.co/acme/abc-123",
                    "createdAt": 1770000000000,
                }
            ]
        ),
    )

    jobs = LeverClient().fetch_jobs({"company": "acme", "company_name": "Acme"})

    assert len(jobs) == 1
    assert jobs[0].source == "lever"
    assert jobs[0].external_job_id == "abc-123"
    assert jobs[0].remote_policy == "remote_worldwide"
    assert jobs[0].seniority == "Engineering"
    assert jobs[0].employment_type == "contract"
    assert jobs[0].apply_url == "https://jobs.lever.co/acme/abc-123"


class _StaticClient:
    source_name = "testfeed"
    calls = 0

    def fetch_jobs(self, config: dict[str, Any]) -> list[NormalizedJob]:
        self.__class__.calls += 1
        title = "Senior Platform Engineer" if self.__class__.calls == 1 else "Senior Platform Engineer Updated"
        return [
            NormalizedJob(
                source="testfeed",
                external_job_id="job-1",
                company_name="Acme Feed",
                title=title,
                description="Required Python, Kubernetes and AWS experience for remote contract work.",
                city="Remote",
                country="US",
                remote_policy="remote_us_only",
                employment_type="contract",
                apply_url="https://example.com/jobs/job-1",
            )
        ]


def test_ingestion_deduplicates_by_source_external_id_and_completes(db_session, monkeypatch: pytest.MonkeyPatch) -> None:  # type: ignore[no-untyped-def]
    from app.models import Job
    import app.services.ingestion.service as service

    _StaticClient.calls = 0
    index_mock = Mock(index_job=Mock(return_value=True))
    monkeypatch.setitem(service._CLIENTS, "testfeed", _StaticClient)
    monkeypatch.setattr("app.services.ingestion.service.JobSearchIndexer", lambda: index_mock)

    first_run = service.run_ingestion(db_session, "testfeed", {})
    second_run = service.run_ingestion(db_session, "testfeed", {})

    assert first_run.status == "completed"
    assert first_run.jobs_found == 1
    assert first_run.jobs_created == 1
    assert second_run.status == "completed"
    assert second_run.jobs_created == 0
    assert second_run.jobs_updated == 1
    assert db_session.query(Job).count() == 1
    job = db_session.query(Job).one()
    assert job.title == "Senior Platform Engineer Updated"
    assert job.role_family == "Platform Engineering"
    assert job.skillradar_score > 0
    assert len(job.skills) >= 3
    assert index_mock.index_job.call_count == 2


def test_elasticsearch_indexing_failure_does_not_fail_ingestion(db_session, monkeypatch: pytest.MonkeyPatch) -> None:  # type: ignore[no-untyped-def]
    import app.services.ingestion.service as service

    class RaisingIndexer:
        def index_job(self, job):  # type: ignore[no-untyped-def]
            raise RuntimeError("elasticsearch unavailable")

    _StaticClient.calls = 0
    monkeypatch.setitem(service._CLIENTS, "testfeed", _StaticClient)
    monkeypatch.setattr("app.services.ingestion.service.JobSearchIndexer", lambda: RaisingIndexer())

    run = service.run_ingestion(db_session, "testfeed", {})

    assert run.status == "completed"
    assert run.jobs_created == 1
    assert run.error_message is None


def test_ingestion_runs_api_returns_status(admin_client, monkeypatch: pytest.MonkeyPatch) -> None:  # type: ignore[no-untyped-def]
    import app.services.ingestion.service as service

    _StaticClient.calls = 0
    monkeypatch.setitem(service._CLIENTS, "testfeed", _StaticClient)
    monkeypatch.setattr("app.services.ingestion.service.JobSearchIndexer", lambda: Mock(index_job=Mock(return_value=True)))

    created = admin_client.post("/ingestion/runs", json={"source": "testfeed", "config": {}})
    listed = admin_client.get("/ingestion/runs")

    assert created.status_code == 201
    assert created.json()["status"] == "completed"
    assert created.json()["jobs_created"] == 1
    assert listed.status_code == 200
    assert listed.json()[0]["id"] == created.json()["id"]


def test_mock_ingestion_creates_jobs_and_jobs_api_returns_them(admin_client, monkeypatch: pytest.MonkeyPatch) -> None:  # type: ignore[no-untyped-def]
    monkeypatch.setattr("app.services.ingestion.service.JobSearchIndexer", lambda: Mock(index_job=Mock(return_value=True)))

    created = admin_client.post("/ingestion/runs", json={"source": "mock_linkedin", "config": {"provider": "mock_linkedin", "mode": "mock", "limit": 10}})
    listed_runs = admin_client.get("/ingestion/runs")
    listed_jobs = admin_client.get("/jobs?keyword=Mock")

    assert created.status_code == 201
    assert created.json()["status"] == "completed"
    assert created.json()["jobs_created"] >= 1
    assert listed_runs.status_code == 200
    assert listed_runs.json()[0]["id"] == created.json()["id"]
    assert listed_jobs.status_code == 200
    assert any(job["source"] == "mock_linkedin" for job in listed_jobs.json())
    assert {job["data_origin"] for job in listed_jobs.json() if job["source"] == "mock_linkedin"} == {"mock"}
    assert all("region" in job and "work_mode" in job and "salary_min_annual" in job for job in listed_jobs.json())


def test_global_banks_poc_creates_classified_indexed_jobs(admin_client, monkeypatch: pytest.MonkeyPatch) -> None:  # type: ignore[no-untyped-def]
    index_mock = Mock(index_job=Mock(return_value=True))
    monkeypatch.setattr("app.services.ingestion.service.JobSearchIndexer", lambda: index_mock)

    created = admin_client.post("/ingestion/runs/global-banks-poc")
    jobs = admin_client.get("/jobs?skill=Kubernetes")
    stats = admin_client.get("/dashboard/stats")

    assert created.status_code == 201
    assert created.json()["status"] == "completed"
    assert created.json()["jobs_created"] >= 1
    assert jobs.status_code == 200
    assert any(job["source"] == "global_banks_watchlist" for job in jobs.json())
    assert stats.status_code == 200
    assert stats.json()["total_jobs"] >= created.json()["jobs_created"]
    assert index_mock.index_job.call_count >= created.json()["jobs_created"]
