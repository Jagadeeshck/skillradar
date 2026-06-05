from __future__ import annotations

import logging
from unittest.mock import Mock


def test_provider_registry_contains_safe_restricted_board_modes() -> None:
    from app.services.ingestion.providers import PROVIDER_REGISTRY
    from app.services.ingestion.providers.base import ProviderMode

    assert "mock_linkedin" in PROVIDER_REGISTRY
    assert "mock_indeed" in PROVIDER_REGISTRY
    for name in ("mock_linkedin", "mock_indeed"):
        provider = PROVIDER_REGISTRY[name]()
        assert ProviderMode.mock in provider.supported_modes
        assert ProviderMode.approved_feed in provider.supported_modes
        assert ProviderMode.approved_partner_api in provider.supported_modes


def test_mock_linkedin_provider_returns_mock_only_jobs() -> None:
    from app.services.ingestion.providers.mock_linkedin import MockLinkedInProvider

    result = MockLinkedInProvider().fetch({"mode": "mock"})

    assert result.mode.value == "mock"
    assert result.metadata["compliance_status"] == "mock_only"
    assert result.jobs_found > 0


def test_mock_indeed_provider_returns_mock_only_jobs() -> None:
    from app.services.ingestion.providers.mock_indeed import MockIndeedProvider

    result = MockIndeedProvider().fetch({"mode": "mock"})

    assert result.mode.value == "mock"
    assert result.metadata["compliance_status"] == "mock_only"
    assert result.jobs_found > 0


def test_mock_ingestion_run_creates_and_indexes_jobs(db_session, monkeypatch) -> None:  # type: ignore[no-untyped-def]
    from app.models import Job
    from app.services.ingestion.service import run_ingestion

    indexer = Mock(index_jobs=Mock(return_value={"indexed": 2, "failed": 0}))
    monkeypatch.setattr("app.services.ingestion.service.JobSearchIndexer", lambda: indexer)

    run = run_ingestion(db_session, "mock_linkedin", {"mode": "mock"})

    assert run.status == "completed"
    assert run.jobs_created == 2
    assert db_session.query(Job).count() == 2
    indexer.index_jobs.assert_called_once()


def test_ingestion_run_emits_business_events(db_session, monkeypatch, caplog) -> None:  # type: ignore[no-untyped-def]
    from app.services.ingestion.service import run_ingestion

    monkeypatch.setattr("app.services.ingestion.service.JobSearchIndexer", lambda: Mock(index_jobs=Mock(return_value={"indexed": 2, "failed": 0})))
    caplog.set_level(logging.INFO, logger="skillradar.business")

    run_ingestion(db_session, "mock_indeed", {"mode": "mock"})

    actions = [getattr(record, "ecs", {}).get("event.action") for record in caplog.records]
    assert "ingestion.provider_fetch.completed" in actions
    assert "ingestion.persist.completed" in actions
    assert "ingestion.index.completed" in actions


def test_apm_helper_does_not_fail_when_apm_unavailable() -> None:
    from app.services.apm_observability import capture_observed_span, record_exception, set_custom_context, set_safe_labels, set_transaction_name

    set_transaction_name("test.transaction")
    set_custom_context({"safe": "value", "resume_text": "do not leak"})
    set_safe_labels({"skillradar.source": "test", "description": "do not leak"})
    with capture_observed_span("test.span", "app", {"token": "secret"}):
        pass
    record_exception(RuntimeError("boom"), {"job_description": "do not leak"})


def test_elasticsearch_batch_indexing_handles_failure_gracefully(monkeypatch) -> None:  # type: ignore[no-untyped-def]
    from app.models import Company, Job
    from app.services.search import JobSearchIndexer

    client = Mock()
    client.indices.exists.return_value = True
    client.index.side_effect = RuntimeError("down")
    monkeypatch.setattr("app.services.search.ElasticsearchConnectionError", RuntimeError)

    result = JobSearchIndexer(client=client).index_jobs([Job(id=99, company=Company(name="BatchCo"), title="Engineer", description="Python", source="test")])

    assert result == {"indexed": 0, "failed": 1}


def test_resume_observability_sanitizes_sensitive_labels() -> None:
    from app.services.apm_observability import _safe_labels  # type: ignore[attr-defined]

    labels = _safe_labels({"resume_text": "Jane private resume", "skillradar.skills_count": 4, "job_description": "full JD"})

    assert "resume_text" not in labels
    assert "job_description" not in labels
    assert labels["skillradar.skills_count"] == 4
