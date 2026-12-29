from __future__ import annotations

import logging

import pytest
from search_helpers import FakeES, make_indexer
from seeker_helpers import make_job

from app.ai.embeddings import HashingFakeEmbeddings
from app.services.hybrid_search import SearchUnavailable, hybrid_search, keyword_fallback, parse_query, rrf_fuse


@pytest.mark.parametrize(
    ("query", "text", "expected"),
    [
        ("remote Kubernetes roles in Berlin paying over 70k", "Kubernetes roles", {"work_mode": "remote", "city": "Berlin", "min_salary": 70000.0}),
        ("contract python developer London £70,000", "python developer", {"employment_type": "contract", "city": "London", "min_salary": 70000.0}),
        ("hybrid data engineer in Germany salary 85k+", "data engineer", {"work_mode": "hybrid", "country_code": "DE", "min_salary": 85000.0}),
        ("permanent SRE jobs in Dublin", "SRE jobs", {"employment_type": "permanent", "city": "Dublin"}),
        ("onsite devops engineer", "devops engineer", {"work_mode": "onsite"}),
        ("backend engineer 5 years experience", "backend engineer 5 years experience", {}),
        ("reading comprehension engineer", "reading comprehension engineer", {}),
        ("data engineer in Reading", "data engineer", {"city": "Reading"}),
        ("k8s platform", "k8s platform", {}),
        ("", "", {}),
    ],
)
def test_parse_query_table(query, text, expected):
    parsed = parse_query(query)
    assert parsed.text == text
    found = parsed.filters.as_dict()
    assert {k: v for k, v in found.items() if k not in ("skills", "role_family")} == expected


def test_parse_query_extracts_skills_and_role_family_as_soft_hints():
    filters = parse_query("remote Kubernetes roles in Berlin paying over 70k").filters
    assert filters.skills == ["Kubernetes"]
    assert filters.role_family == "Platform Engineering"


def test_rrf_scores_and_leg_membership():
    fused = rrf_fuse({"keyword": [1, 2, 3], "semantic": [3, 1, 4]}, k=60)
    order = [item for item, _, _ in fused]
    assert order[:2] == [1, 3]
    assert dict((i, legs) for i, _, legs in fused)[4] == {"semantic"}
    assert fused[0][1] == pytest.approx(1 / 61 + 1 / 62)


def _jobs(db):
    return [make_job(db, title=f"Engineer {n}", company=f"Co{n}", skills=[("Kubernetes", True, True)]) for n in range(4)]


def test_hybrid_mode_fuses_both_legs_and_keeps_es_order(db_session):
    jobs = _jobs(db_session)
    a, b, c, _ = (job.id for job in jobs)
    es = FakeES(bm25=[a, b], knn=[b, c])
    embedder = HashingFakeEmbeddings()
    result = hybrid_search(db_session, make_indexer(es, embedder), embedder, "Kubernetes roles", None, 10, 0)
    assert result.mode == "hybrid"
    assert [hit.job.id for hit in result.hits] == [b, a, c]
    assert {hit.job.id: hit.match_type for hit in result.hits} == {a: "keyword", b: "both", c: "semantic"}
    assert [hit.rank for hit in result.hits] == [1, 2, 3]
    knn = next(s["knn"] for s in es.searches if "knn" in s)
    assert knn["field"] == "embedding"
    assert embedder.inputs == ["Kubernetes roles"]


def test_filters_are_applied_to_both_legs(db_session):
    es = FakeES(bm25=[1], knn=[1])
    embedder = HashingFakeEmbeddings()
    hybrid_search(db_session, make_indexer(es, embedder), embedder, "remote Kubernetes roles in Berlin paying over 70k", None, 10, 0)
    bm25 = next(s for s in es.searches if "knn" not in s)
    knn = next(s for s in es.searches if "knn" in s)
    clauses = bm25["query"]["bool"]["filter"]
    assert {"term": {"work_mode": "remote"}} in clauses
    assert {"term": {"city": {"value": "Berlin", "case_insensitive": True}}} in clauses
    assert knn["knn"]["filter"]["bool"]["filter"] == clauses


def test_keyword_mode_without_embedder(db_session):
    job = _jobs(db_session)[0]
    es = FakeES(bm25=[job.id])
    result = hybrid_search(db_session, make_indexer(es), None, "kubernetes", None, 10, 0)
    assert (result.mode, result.reason) == ("keyword", "semantic_unavailable")
    assert [hit.match_type for hit in result.hits] == ["keyword"]
    assert not any("knn" in s for s in es.searches)


def test_knn_failure_degrades_to_keyword(db_session):
    job = _jobs(db_session)[0]
    es = FakeES(bm25=[job.id])
    es.knn_error = RuntimeError("knn down")
    embedder = HashingFakeEmbeddings()
    result = hybrid_search(db_session, make_indexer(es, embedder), embedder, "kubernetes", None, 10, 0)
    assert (result.mode, result.reason) == ("keyword", "semantic_failed")
    assert len(result.hits) == 1


def test_index_without_vectors_reports_keyword(db_session):
    job = _jobs(db_session)[0]
    es = FakeES(bm25=[job.id], knn=[])
    embedder = HashingFakeEmbeddings()
    result = hybrid_search(db_session, make_indexer(es, embedder), embedder, "kubernetes", None, 10, 0)
    assert (result.mode, result.reason) == ("keyword", "index_has_no_vectors")


def test_keyword_leg_failure_raises_and_fallback_uses_postgres(db_session):
    job = make_job(db_session, title="Platform Engineer", skills=[("Kubernetes", True, True)])
    es = FakeES()
    es.bm25_error = ConnectionError("es down")
    with pytest.raises(SearchUnavailable):
        hybrid_search(db_session, make_indexer(es), None, "platform", None, 10, 0)
    result = keyword_fallback(db_session, "platform", None, 10, 0)
    assert (result.mode, result.reason) == ("keyword", "search_unavailable")
    assert [hit.job.id for hit in result.hits] == [job.id]


def test_stale_and_closed_jobs_are_dropped(db_session):
    open_job = make_job(db_session, title="Open role")
    closed = make_job(db_session, title="Closed role", status="closed")
    es = FakeES(bm25=[999999, closed.id, open_job.id])
    result = hybrid_search(db_session, make_indexer(es), None, "role", None, 10, 0)
    assert [hit.job.id for hit in result.hits] == [open_job.id]


def test_query_text_is_never_logged(db_session, caplog):
    make_job(db_session)
    secret = "zebra-unicorn-secret-query"
    es = FakeES(bm25=[1], knn=[1])
    es.knn_error = RuntimeError(secret)
    embedder = HashingFakeEmbeddings()
    with caplog.at_level(logging.DEBUG):
        hybrid_search(db_session, make_indexer(es, embedder), embedder, secret, None, 10, 0)
    assert secret not in caplog.text
    assert all(secret not in str(getattr(record, "ecs", "")) for record in caplog.records)
