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
# ---------------------------------------------------------------- FEAT-003: soft salary, relaxation, stopwords, weights, grouping, real-only
from app.core.config import settings
from app.services.hybrid_search import (
    SearchFilters,
    bm25_request,
    es_filter_clauses,
    leg_weights,
    lexical_split,
    relaxation_steps,
    salary_status,
)
def _has_salary_range(clauses):
    return any("bool" in clause and "range" in str(clause) for clause in clauses)
def test_salary_is_soft_by_default_and_hard_only_with_require_salary():
    soft = SearchFilters(city="Berlin", min_salary=70000.0)
    assert not _has_salary_range(es_filter_clauses(soft))
    assert _has_salary_range(es_filter_clauses(SearchFilters(min_salary=70000.0, require_salary=True)))
    assert {"term": {"city": {"value": "Berlin", "case_insensitive": True}}} in es_filter_clauses(soft)
def test_salary_is_not_a_filter_in_the_requests_sent_to_elasticsearch(db_session):
    es = FakeES(bm25=[1], knn=[1])
    embedder = HashingFakeEmbeddings()
    hybrid_search(db_session, make_indexer(es, embedder), embedder, "remote Kubernetes roles in Berlin paying over 70k", None, 10, 0)
    for search in es.searches:
        body = search.get("knn", {}).get("filter") or search["query"]["bool"]["filter"]
        assert "salary" not in str(body)
def test_require_salary_reaches_both_legs_and_excludes_in_postgres_fallback(db_session):
    es = FakeES(bm25=[1], knn=[1])
    embedder = HashingFakeEmbeddings()
    hybrid_search(db_session, make_indexer(es, embedder), embedder, "Kubernetes paying over 70k", SearchFilters(require_salary=True), 10, 0)
    assert all("salary_max_annual" in str(s.get("knn", {}).get("filter") or s["query"]["bool"]["filter"]) for s in es.searches)
    paid = make_job(db_session, title="Platform Engineer", salary_max_annual=90000)
    make_job(db_session, title="Platform Engineer Two", company="Other")
    result = keyword_fallback(db_session, "platform engineer", SearchFilters(min_salary=70000.0, require_salary=True), 10, 0)
    assert [hit.job.id for hit in result.hits] == [paid.id]
def test_a_salaried_job_is_boosted_above_an_equal_unsalaried_one_and_unsalaried_stays(db_session):
    plain = make_job(db_session, title="Platform Engineer", company="A")
    paid = make_job(db_session, title="Platform Engineer", company="B", description="Different text.", salary_max_annual=90000)
    low = make_job(db_session, title="Platform Engineer", company="C", description="Another text.", salary_max_annual=40000)
    es = FakeES(bm25=[plain.id, low.id, paid.id])
    result = hybrid_search(db_session, make_indexer(es), None, "platform paying over 70k", None, 10, 0)
    assert [hit.job.id for hit in result.hits] == [paid.id, plain.id, low.id]
    assert [salary_status(hit.job) for hit in result.hits] == ["stated", "not_stated", "stated"]
    assert "min_salary" in result.hits[0].matched_filters and "min_salary" not in result.hits[1].matched_filters
def _berlin_world(db):
    """Berlin remote Kubernetes (1 job), Berlin onsite (2), Germany other cities (2), contract-only elsewhere (2)."""
    rows = {
        "exact": make_job(db, title="Kubernetes Engineer A", company="A", city="Berlin", country_code="DE", work_mode="remote", employment_type="permanent"),
        "berlin_onsite": [make_job(db, title=f"Kubernetes Engineer B{n}", company=f"B{n}", city="Berlin", country_code="DE", work_mode="onsite", employment_type="permanent") for n in range(2)],
        "germany": [make_job(db, title=f"Kubernetes Engineer C{n}", company=f"C{n}", city="Munich", country_code="DE", work_mode="onsite", employment_type="permanent") for n in range(2)],
    }
    return rows
def _responder(db_rows):
    """Answers each ES request from the filters it carries, like the index would."""
    jobs = [db_rows["exact"], *db_rows["berlin_onsite"], *db_rows["germany"]]
    def answer(body):
        clauses = body.get("knn", {}).get("filter", {}).get("bool", {}).get("filter") or body.get("query", {}).get("bool", {}).get("filter", [])
        wanted = {next(iter(c["term"])): c["term"][next(iter(c["term"]))] for c in clauses if "term" in c}
        def ok(job):
            for key, value in wanted.items():
                value = value["value"] if isinstance(value, dict) else value
                if str(getattr(job, key) or "").lower() != str(value).lower():
                    return False
            return True
        return [job.id for job in jobs if ok(job)]
    return answer
def test_relaxation_runs_in_order_and_reports_what_was_relaxed(db_session):
    world = _berlin_world(db_session)
    es = FakeES()
    es.bm25_fn = _responder(world)
    result = hybrid_search(db_session, make_indexer(es), None, "remote Kubernetes roles in Berlin", None, 10, 0)
    assert result.relaxed == ["work_mode", "city"]
    assert "work mode (remote)" in result.relaxation_note and "Berlin" in result.relaxation_note
    ids = [hit.job.id for hit in result.hits]
    assert ids[0] == world["exact"].id  # exact matches stay first
    assert set(ids) == {world["exact"].id, *(j.id for j in world["berlin_onsite"]), *(j.id for j in world["germany"])}
    assert result.hits[0].matched_filters.count("city") == 1
def test_relaxation_stops_once_there_are_enough_results(db_session, monkeypatch):
    world = _berlin_world(db_session)
    monkeypatch.setattr(settings, "search_min_results", 3)
    es = FakeES()
    es.bm25_fn = _responder(world)
    result = hybrid_search(db_session, make_indexer(es), None, "remote Kubernetes roles in Berlin", None, 10, 0)
    assert result.relaxed == ["work_mode"] and len(result.hits) == 3
def test_no_relaxation_when_enough_results_and_none_for_unset_filters(db_session, monkeypatch):
    world = _berlin_world(db_session)
    monkeypatch.setattr(settings, "search_min_results", 1)
    es = FakeES()
    es.bm25_fn = _responder(world)
    result = hybrid_search(db_session, make_indexer(es), None, "remote Kubernetes roles in Berlin", None, 10, 0)
    assert result.relaxed == [] and result.relaxation_note is None and len(result.hits) == 1
    assert [name for name, _ in relaxation_steps(SearchFilters(employment_type="contract"))] == ["employment_type"]
    assert relaxation_steps(SearchFilters()) == []
def test_explicit_work_mode_is_relaxed_visibly_not_silently(db_session):
    world = _berlin_world(db_session)
    es = FakeES()
    es.bm25_fn = _responder(world)
    result = hybrid_search(db_session, make_indexer(es), None, "Kubernetes", SearchFilters(work_mode="hybrid"), 10, 0)
    assert result.relaxed == ["work_mode"] and result.filters.work_mode == "hybrid" and result.relaxation_note
def test_city_relaxation_widens_to_the_country_and_employment_type_is_last():
    steps = dict(relaxation_steps(SearchFilters(city="Berlin", work_mode="remote", employment_type="contract")))
    assert list(steps) == ["work_mode", "city", "employment_type"]
    assert steps["city"].country_code == "DE" and steps["city"].city is None and steps["city"].work_mode is None
def test_keyword_fallback_relaxes_too(db_session):
    world = _berlin_world(db_session)
    result = keyword_fallback(db_session, "remote Kubernetes in Berlin", None, 10, 0)
    assert result.relaxed == ["work_mode", "city"] and len(result.hits) == 5
@pytest.mark.parametrize(
    ("text", "content", "generic"),
    [
        ("protect systems from attackers", ["attackers"], ["systems"]),
        ("senior systems engineer", ["senior", "systems", "engineer"], []),
        ("the roles for kubernetes jobs with helm", ["kubernetes", "helm"], []),
        ("software engineer for APIs", ["software", "apis"], ["engineer"]),
    ],
)
def test_lexical_split_removes_stopwords_and_demotes_generic_titles(text, content, generic):
    assert lexical_split(text) == (content, generic)
def test_bm25_request_puts_content_terms_in_must_and_generic_terms_in_a_low_boost_should():
    request = bm25_request("protect systems from attackers", SearchFilters(), 10)
    clauses = request["query"]["bool"]["must"][0]["bool"]["should"]
    assert clauses[0]["multi_match"]["query"] == "attackers" and "minimum_should_match" in clauses[0]["multi_match"]
    assert clauses[1]["multi_match"]["query"] == "systems" and clauses[1]["multi_match"]["boost"] < 1
    assert "protect" not in str(request) and "from" not in str(request)
def test_weighted_rrf_and_concept_queries_lean_semantic():
    plain = rrf_fuse({"keyword": [1], "semantic": [2]}, k=60)
    assert [i for i, _, _ in plain] == [1, 2]
    weighted = rrf_fuse({"keyword": [1], "semantic": [2]}, k=60, weights={"keyword": 1.0, "semantic": 2.0})
    assert [i for i, _, _ in weighted] == [2, 1] and weighted[0][1] == pytest.approx(2 / 61)
    concept = leg_weights(SearchFilters(), "protect systems from attackers")
    named = leg_weights(SearchFilters(skills=["Kubernetes"]), "kubernetes platform security")
    assert concept["semantic"] == settings.search_semantic_weight * settings.search_concept_semantic_boost
    assert named["semantic"] == settings.search_semantic_weight
    assert leg_weights(SearchFilters(), "devops")["semantic"] == settings.search_semantic_weight
def test_demo_and_mock_jobs_are_excluded_by_default_and_included_on_request(db_session):
    live = make_job(db_session, title="Live role", company="L")
    demo = make_job(db_session, title="Demo role", company="D", source="manual")
    mock = make_job(db_session, title="Mock role", company="M", source="mock_linkedin")
    es = FakeES(bm25=[demo.id, mock.id, live.id])
    assert [h.job.id for h in hybrid_search(db_session, make_indexer(es), None, "role", None, 10, 0).hits] == [live.id]
    both = hybrid_search(db_session, make_indexer(es), None, "role", None, 10, 0, include_demo=True)
    assert [h.job.id for h in both.hits] == [demo.id, mock.id, live.id] and both.include_demo is True
    assert [h.job.id for h in keyword_fallback(db_session, "role", None, 10, 0).hits] == [live.id]
    assert len(keyword_fallback(db_session, "role", None, 10, 0, include_demo=True).hits) == 3
def test_a_job_posted_in_three_cities_is_one_result_with_three_locations(db_session):
    cities = [("Berlin", "DE"), ("Dublin", "IE"), ("London", "GB")]
    rows = [make_job(db_session, title="Platform Engineer", company="Acme", description="Run the platform.", city=c, country_code=cc, apply_url=f"https://x.test/{c}") for c, cc in cities]
    other = make_job(db_session, title="Platform Engineer", company="Other Co", description="Run the platform.")
    es = FakeES(bm25=[rows[0].id, other.id, rows[1].id, rows[2].id])
    result = hybrid_search(db_session, make_indexer(es), None, "platform", None, 10, 0)
    assert [h.job.id for h in result.hits] == [rows[0].id, other.id]
    assert [loc["job_id"] for loc in result.hits[0].locations] == [r.id for r in rows]
    assert result.hits[0].locations[1] == {"job_id": rows[1].id, "city": "Dublin", "country_code": "IE", "work_mode": None, "apply_url": "https://x.test/Dublin"}
    assert [h.rank for h in result.hits] == [1, 2]
    paged = hybrid_search(db_session, make_indexer(es), None, "platform", None, 1, 1)
    assert [h.job.id for h in paged.hits] == [other.id]  # grouping happens before offset and limit
