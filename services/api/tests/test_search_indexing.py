from __future__ import annotations

from unittest.mock import Mock

import app.services.search as search
from app.models import Company, Job, JobSkill, Skill
from app.services.search import JOB_INDEX_NAME, JobSearchIndexer, job_to_document


def _job_with_skills() -> Job:
    company = Company(name="Elastic Demo Co")
    job = Job(
        id=42,
        company=company,
        title="Search Platform Engineer",
        description="Build Elasticsearch services with Java and Kubernetes.",
        city="London",
        country="UK",
        remote_policy="hybrid",
        role_family="Search Engineering",
        skillradar_score=88,
    )
    elastic = Skill(id=1, name="Elasticsearch", category="Search")
    java = Skill(id=2, name="Java", category="Language")
    job.skills = [
        JobSkill(skill=elastic, confidence=0.95, is_core=True),
        JobSkill(skill=java, confidence=0.82, is_core=False),
    ]
    return job


def test_job_to_document_contains_expected_search_fields_only() -> None:
    document = job_to_document(_job_with_skills())

    assert document["company"] == "Elastic Demo Co"
    assert set(document["skills"]) == {"Elasticsearch", "Java"}
    assert document["role_family"] == "Search Engineering"
    assert document["skillradar_score"] == 88
    assert "resume" not in " ".join(document.keys()).lower()
    assert "extracted_text" not in document


def test_index_job_success_uses_jobs_index_and_document(monkeypatch) -> None:  # type: ignore[no-untyped-def]
    job = _job_with_skills()
    client = Mock()
    client.indices.exists.return_value = True
    success_event = Mock()
    monkeypatch.setattr(search, "emit_elasticsearch_index_success", success_event)

    # embedder=None: no vector, so the test does not depend on whether sentence-transformers is installed.
    result = JobSearchIndexer(client=client, embedder=None).index_job(job)

    assert result is True
    client.index.assert_called_once_with(index=JOB_INDEX_NAME, id="42", document=job_to_document(job))
    success_event.assert_called_once()


def test_index_job_failure_emits_business_event_and_does_not_crash(monkeypatch) -> None:  # type: ignore[no-untyped-def]
    job = _job_with_skills()
    client = Mock()
    client.indices.exists.return_value = True
    client.index.side_effect = RuntimeError("elasticsearch down")
    failure_event = Mock()
    monkeypatch.setattr(search, "ElasticsearchConnectionError", RuntimeError)
    monkeypatch.setattr(search, "emit_elasticsearch_index_failure", failure_event)

    result = JobSearchIndexer(client=client).index_job(job)

    assert result is False
    failure_event.assert_called_once()
    assert failure_event.call_args.kwargs["source"] == JOB_INDEX_NAME
    assert failure_event.call_args.kwargs["error_type"] == "RuntimeError"
