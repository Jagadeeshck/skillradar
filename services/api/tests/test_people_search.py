from __future__ import annotations

from unittest.mock import Mock

from app.schemas.people_search import (
    CandidateSearchRequest,
    GeoRadiusFilter,
    NumericRangeFilter,
    SelectionFilter,
)
from app.services.people_search import (
    CANDIDATE_INDEX_ALIAS,
    CandidateSearchService,
    build_candidate_search_body,
)


def test_build_candidate_search_body_supports_include_exclude_and_ranges() -> None:
    request = CandidateSearchRequest(
        query="senior elasticsearch platform engineer",
        current_companies=SelectionFilter(include=["Elastic", "Amazon"], operator="or"),
        previous_companies=SelectionFilter(exclude=["Example Staffing"], operator="or"),
        skills=SelectionFilter(include=["Elasticsearch", "Kubernetes"], operator="and"),
        total_years_experience=NumericRangeFilter(minimum=8, maximum=20),
        include_facets=True,
        facet_size=15,
    )

    body = build_candidate_search_body(request)
    bool_query = body["query"]["bool"]

    assert body["size"] == 25
    assert body["track_total_hits"] == 10_000
    assert body["sort"][-1] == {"candidate_id": "asc"}
    assert "aggs" in body
    assert body["aggs"]["skills"]["terms"]["size"] == 15
    assert {"terms": {"current_company_names.keyword": ["elastic", "amazon"]}} in bool_query["filter"]
    assert {"range": {"total_years_experience": {"gte": 8.0, "lte": 20.0}}} in bool_query["filter"]
    assert {"terms": {"previous_company_names.keyword": ["example staffing"]}} in bool_query["must_not"]

    skill_clause = next(
        clause for clause in bool_query["filter"] if "bool" in clause and "must" in clause["bool"]
    )
    assert skill_clause["bool"]["must"] == [
        {"term": {"skill_names.keyword": "elasticsearch"}},
        {"term": {"skill_names.keyword": "kubernetes"}},
    ]


def test_build_candidate_search_body_supports_geo_hybrid_and_search_after() -> None:
    vector = [0.01] * 1024
    request = CandidateSearchRequest(
        cities=SelectionFilter(include=["London"], match_mode="prefix"),
        geo_radius=GeoRadiusFilter(latitude=51.5072, longitude=-0.1276, radius_miles=50),
        semantic_query_vector=vector,
        page_size=10,
        search_after=[4.2, "2026-07-01T00:00:00Z", "candidate-100"],
        include_facets=False,
    )

    body = build_candidate_search_body(request)

    assert body["search_after"] == [4.2, "2026-07-01T00:00:00Z", "candidate-100"]
    assert body["knn"]["field"] == "profile_embedding"
    assert body["knn"]["k"] == 100
    assert body["knn"]["num_candidates"] == 1000
    assert "aggs" not in body
    assert {
        "geo_distance": {
            "distance": "50.0mi",
            "location": {"lat": 51.5072, "lon": -0.1276},
        }
    } in body["query"]["bool"]["filter"]


def test_candidate_search_service_parses_hits_facets_and_cursor() -> None:
    client = Mock()
    client.search.return_value = {
        "took": 18,
        "timed_out": False,
        "hits": {
            "total": {"value": 245, "relation": "eq"},
            "hits": [
                {
                    "_id": "candidate-1",
                    "_score": 12.4,
                    "_source": {
                        "candidate_id": "candidate-1",
                        "display_name": "A Candidate",
                        "headline": "Search Architect",
                        "current_title": "Principal Search Engineer",
                        "current_company": "Example Co",
                        "country": "UK",
                        "skills": ["Elasticsearch", "Lucene"],
                    },
                    "highlight": {"headline": ["<mark>Search</mark> Architect"]},
                    "sort": [12.4, "2026-07-01T00:00:00Z", "candidate-1"],
                }
            ],
        },
        "aggregations": {
            "skills": {"buckets": [{"key": "elasticsearch", "doc_count": 120}]}
        },
    }
    request = CandidateSearchRequest(page_size=1)

    response = CandidateSearchService(client=client).search(request)

    client.search.assert_called_once()
    assert client.search.call_args.kwargs["index"] == CANDIDATE_INDEX_ALIAS
    assert response.took_ms == 18
    assert response.total == 245
    assert response.hits[0].candidate_id == "candidate-1"
    assert response.facets["skills"][0].count == 120
    assert response.next_search_after == [12.4, "2026-07-01T00:00:00Z", "candidate-1"]
