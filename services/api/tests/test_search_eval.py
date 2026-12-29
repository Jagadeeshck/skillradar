from __future__ import annotations

from app.services.hybrid_search import parse_query
from app.services.search_eval import BM25, ConceptEmbedder, evaluate, final_rankings, format_table, job_text, lexical_tokens, load_fixtures, ndcg_at_k, rank_query, recall_at_k


def test_fixture_shape_and_filters_match_the_parser():
    jobs, queries = load_fixtures()
    assert len(jobs) == 66 and len(queries) >= 22
    for item in queries:
        assert item["relevance"], item["query"]
        parsed = parse_query(item["query"]).filters.as_dict()
        for key, value in item["expect_filters"].items():
            assert parsed[key] == value


def test_metric_math():
    rel = {"1": 2, "2": 1}
    assert ndcg_at_k([1, 2], rel) == 1.0
    assert ndcg_at_k([2, 1], rel) < 1.0
    assert ndcg_at_k([], rel) == 0.0
    assert recall_at_k([1, 9], rel) == 0.5


def test_hybrid_beats_or_equals_keyword_with_the_concept_embedder():
    """Validates the pipeline only: ConceptEmbedder is a deterministic synonym table, not a real model."""
    result = evaluate(ConceptEmbedder())
    assert result["mean"]["hybrid_ndcg"] >= result["mean"]["keyword_ndcg"]
    assert result["mean"]["hybrid_recall"] >= result["mean"]["keyword_recall"]
    assert all(row["hybrid_ndcg"] >= row["keyword_ndcg"] - 1e-9 for row in result["rows"])
    assert "MEAN" in format_table(result, "concept")


def test_without_an_embedder_both_pipelines_are_identical():
    result = evaluate(None)
    assert result["mean"]["hybrid_ndcg"] == result["mean"]["keyword_ndcg"]

def _ranked(query, embedder):
    jobs, _ = load_fixtures()
    bm25 = BM25([lexical_tokens(job) for job in jobs])
    vectors = embedder.embed([job_text(job) for job in jobs])
    rankings = rank_query(jobs, bm25, vectors, embedder, query)
    return jobs, rankings, final_rankings(jobs, rankings, query)
def test_keyword_mean_does_not_regress_below_the_recorded_baseline():
    assert evaluate(ConceptEmbedder())["mean"]["keyword_ndcg"] >= 0.579
def test_security_query_ranks_security_roles_above_generic_systems_engineer_jobs():
    _, rankings, (keyword, hybrid) = _ranked("protect systems from attackers", ConceptEmbedder())
    security, generic = {37, 38, 39, 40, 41, 42}, {61, 62, 63}
    for ranking in (rankings["keyword"], keyword, hybrid):
        first_security = min(ranking.index(i) for i in security if i in ranking)
        assert all(first_security < ranking.index(i) for i in generic if i in ranking)
def test_berlin_kubernetes_query_ranks_berlin_kubernetes_jobs_first_and_keeps_the_unsalaried_one():
    _, _, (keyword, hybrid) = _ranked("remote Kubernetes roles in Berlin paying over 70k", ConceptEmbedder())
    assert set(hybrid[:3]) == {1, 3, 64}  # 64 has no stated salary and stays
    assert hybrid.index(66) > 2 if 66 in hybrid else True  # the events job is not first
    assert 65 not in hybrid  # London job: city is a hard filter
    assert hybrid.index(1) < hybrid.index(64) and hybrid.index(3) < hybrid.index(64)  # salaried jobs are boosted
