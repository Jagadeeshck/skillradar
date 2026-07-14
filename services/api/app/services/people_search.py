from __future__ import annotations

from typing import Any

from app.schemas.people_search import (
    BooleanOperator,
    CandidateSearchHit,
    CandidateSearchRequest,
    CandidateSearchResponse,
    FacetBucket,
    NumericRangeFilter,
    SelectionFilter,
    TextMatchMode,
)
from app.services.search import get_elasticsearch_client

CANDIDATE_INDEX_NAME = "candidate-profiles-v1"
CANDIDATE_INDEX_ALIAS = "candidate-profiles"
EMBEDDING_DIMS = 1024


def _searchable_text_field(*, autocomplete: bool = False, facet: bool = False) -> dict[str, Any]:
    keyword: dict[str, Any] = {
        "type": "keyword",
        "normalizer": "folded_keyword",
        "ignore_above": 512,
    }
    if facet:
        keyword["eager_global_ordinals"] = True

    fields: dict[str, Any] = {"keyword": keyword}
    if autocomplete:
        fields["autocomplete"] = {
            "type": "text",
            "analyzer": "recruiter_autocomplete",
            "search_analyzer": "recruiter_text",
        }
    return {"type": "text", "analyzer": "recruiter_text", "fields": fields}


CANDIDATE_INDEX_DEFINITION: dict[str, Any] = {
    "settings": {
        "index": {
            "refresh_interval": "30s",
            "mapping.total_fields.limit": 2000,
        },
        "analysis": {
            "normalizer": {
                "folded_keyword": {
                    "type": "custom",
                    "filter": ["lowercase", "asciifolding"],
                }
            },
            "tokenizer": {
                "recruiter_edge_ngram": {
                    "type": "edge_ngram",
                    "min_gram": 2,
                    "max_gram": 20,
                    "token_chars": ["letter", "digit"],
                }
            },
            "analyzer": {
                "recruiter_text": {
                    "type": "custom",
                    "tokenizer": "standard",
                    "filter": ["lowercase", "asciifolding"],
                },
                "recruiter_autocomplete": {
                    "type": "custom",
                    "tokenizer": "recruiter_edge_ngram",
                    "filter": ["lowercase", "asciifolding"],
                },
            },
        },
    },
    "mappings": {
        "dynamic": False,
        "properties": {
            "candidate_id": {"type": "keyword"},
            "tenant_id": {"type": "keyword"},
            "display_name": _searchable_text_field(autocomplete=True),
            "headline": _searchable_text_field(autocomplete=True),
            "summary": {"type": "text", "analyzer": "recruiter_text"},
            "search_text": {"type": "text", "analyzer": "recruiter_text"},
            "current_company": _searchable_text_field(autocomplete=True),
            "current_company_names": _searchable_text_field(autocomplete=True, facet=True),
            "previous_company_names": _searchable_text_field(autocomplete=True, facet=True),
            "current_title": _searchable_text_field(autocomplete=True),
            "current_title_names": _searchable_text_field(autocomplete=True, facet=True),
            "previous_title_names": _searchable_text_field(autocomplete=True, facet=True),
            "skills": _searchable_text_field(autocomplete=True),
            "skill_names": _searchable_text_field(autocomplete=True, facet=True),
            "city": _searchable_text_field(autocomplete=True, facet=True),
            "state": _searchable_text_field(autocomplete=True, facet=True),
            "country": _searchable_text_field(autocomplete=True, facet=True),
            "school_names": _searchable_text_field(autocomplete=True, facet=True),
            "degree_names": _searchable_text_field(autocomplete=True, facet=True),
            "industries": _searchable_text_field(facet=True),
            "certifications": _searchable_text_field(autocomplete=True, facet=True),
            "security_clearances": _searchable_text_field(facet=True),
            "employment_types": _searchable_text_field(facet=True),
            "languages": _searchable_text_field(facet=True),
            "work_authorizations": _searchable_text_field(facet=True),
            "work_modes": _searchable_text_field(facet=True),
            "seniority": _searchable_text_field(facet=True),
            "management_levels": _searchable_text_field(facet=True),
            "location": {"type": "geo_point"},
            "total_years_experience": {"type": "half_float"},
            "years_at_current_company": {"type": "half_float"},
            "years_in_industry": {"type": "half_float"},
            "years_in_current_role": {"type": "half_float"},
            "profile_updated_at": {"type": "date"},
            "source_updated_at": {"type": "date"},
            "profile_embedding": {
                "type": "dense_vector",
                "dims": EMBEDDING_DIMS,
                "index": True,
                "similarity": "cosine",
            },
            "employment_history": {
                "type": "nested",
                "properties": {
                    "company_id": {"type": "keyword"},
                    "company_name": _searchable_text_field(),
                    "title_id": {"type": "keyword"},
                    "title_name": _searchable_text_field(),
                    "industry": {"type": "keyword", "normalizer": "folded_keyword"},
                    "is_current": {"type": "boolean"},
                    "start_date": {"type": "date"},
                    "end_date": {"type": "date"},
                    "duration_months": {"type": "integer"},
                },
            },
            "education_history": {
                "type": "nested",
                "properties": {
                    "school_id": {"type": "keyword"},
                    "school_name": _searchable_text_field(),
                    "degree": _searchable_text_field(),
                    "field_of_study": _searchable_text_field(),
                    "start_date": {"type": "date"},
                    "end_date": {"type": "date"},
                },
            },
            "skill_details": {
                "type": "nested",
                "properties": {
                    "skill_id": {"type": "keyword"},
                    "name": _searchable_text_field(),
                    "years": {"type": "half_float"},
                    "last_used_at": {"type": "date"},
                    "confidence": {"type": "half_float"},
                },
            },
        },
    },
}

_SELECTION_FIELDS: tuple[tuple[str, str], ...] = (
    ("current_companies", "current_company_names"),
    ("previous_companies", "previous_company_names"),
    ("current_titles", "current_title_names"),
    ("previous_titles", "previous_title_names"),
    ("skills", "skill_names"),
    ("countries", "country"),
    ("states", "state"),
    ("cities", "city"),
    ("schools", "school_names"),
    ("degrees", "degree_names"),
    ("industries", "industries"),
    ("certifications", "certifications"),
    ("security_clearances", "security_clearances"),
    ("employment_types", "employment_types"),
    ("languages", "languages"),
    ("work_authorizations", "work_authorizations"),
    ("work_modes", "work_modes"),
    ("seniority", "seniority"),
    ("management_levels", "management_levels"),
)

_RANGE_FIELDS: tuple[tuple[str, str], ...] = (
    ("total_years_experience", "total_years_experience"),
    ("years_at_current_company", "years_at_current_company"),
    ("years_in_industry", "years_in_industry"),
    ("years_in_current_role", "years_in_current_role"),
)

_FACET_FIELDS: dict[str, str] = {
    "current_companies": "current_company_names.keyword",
    "previous_companies": "previous_company_names.keyword",
    "current_titles": "current_title_names.keyword",
    "previous_titles": "previous_title_names.keyword",
    "skills": "skill_names.keyword",
    "countries": "country.keyword",
    "states": "state.keyword",
    "cities": "city.keyword",
    "schools": "school_names.keyword",
    "degrees": "degree_names.keyword",
    "industries": "industries.keyword",
    "certifications": "certifications.keyword",
    "employment_types": "employment_types.keyword",
    "languages": "languages.keyword",
    "work_authorizations": "work_authorizations.keyword",
    "work_modes": "work_modes.keyword",
    "seniority": "seniority.keyword",
    "management_levels": "management_levels.keyword",
}

_SOURCE_FIELDS = [
    "candidate_id",
    "display_name",
    "headline",
    "summary",
    "current_title",
    "current_company",
    "city",
    "state",
    "country",
    "total_years_experience",
    "skills",
]


def build_candidate_search_body(request: CandidateSearchRequest) -> dict[str, Any]:
    bool_query = _build_bool_query(request)
    has_lexical_query = bool(request.query and request.query.strip())
    has_semantic_query = request.semantic_query_vector is not None

    body: dict[str, Any] = {
        "size": request.page_size,
        "timeout": f"{request.timeout_ms}ms",
        "track_total_hits": True if request.exact_total else 10_000,
        "_source": _SOURCE_FIELDS,
        "sort": [
            {"_score": "desc"},
            {"profile_updated_at": {"order": "desc", "missing": "_last"}},
            {"candidate_id": "asc"},
        ],
        "highlight": {
            "pre_tags": ["<mark>"],
            "post_tags": ["</mark>"],
            "fields": {
                "headline": {"number_of_fragments": 0},
                "summary": {"fragment_size": 180, "number_of_fragments": 2},
                "skill_names": {"number_of_fragments": 0},
                "current_title_names": {"number_of_fragments": 0},
            },
        },
    }

    # A semantic-only search must not also send match_all/filter-only as a top-level
    # query because top-level query and kNN clauses are combined as disjunctions.
    if not has_semantic_query or has_lexical_query:
        body["query"] = {"bool": bool_query} if bool_query else {"match_all": {}}

    if request.search_after is not None:
        body["search_after"] = request.search_after

    if has_semantic_query:
        knn: dict[str, Any] = {
            "field": "profile_embedding",
            "query_vector": request.semantic_query_vector,
            "k": max(request.page_size * 5, 100),
            "num_candidates": max(request.page_size * 50, 1000),
            "boost": request.semantic_weight,
        }
        knn_filter = _knn_filter(bool_query)
        if knn_filter is not None:
            knn["filter"] = knn_filter
        body["knn"] = knn

    # Hybrid facets are executed separately by CandidateSearchService so counts are
    # based on hard filters and the lexical query rather than an approximate kNN set.
    if request.include_facets and not has_semantic_query:
        body["aggs"] = _facet_aggregations(request.facet_size)

    return body


def build_candidate_facet_body(request: CandidateSearchRequest) -> dict[str, Any]:
    facet_request = request.model_copy(
        update={
            "semantic_query_vector": None,
            "include_facets": True,
            "search_after": None,
            "page_size": 1,
        }
    )
    body = build_candidate_search_body(facet_request)
    body["size"] = 0
    body["track_total_hits"] = False
    body.pop("_source", None)
    body.pop("sort", None)
    body.pop("highlight", None)
    return body


def _build_bool_query(request: CandidateSearchRequest) -> dict[str, list[dict[str, Any]]]:
    bool_query: dict[str, list[dict[str, Any]]] = {
        "must": [],
        "filter": [],
        "must_not": [],
    }

    if request.query and request.query.strip():
        bool_query["must"].append(
            {
                "multi_match": {
                    "query": request.query.strip(),
                    "fields": [
                        "current_title_names^6",
                        "skill_names^5",
                        "headline^4",
                        "current_company_names^3",
                        "previous_title_names^2",
                        "previous_company_names^2",
                        "search_text",
                        "summary",
                    ],
                    "type": "best_fields",
                    "operator": "and",
                    "tie_breaker": 0.2,
                    "boost": request.lexical_weight,
                }
            }
        )

    for request_field, index_field in _SELECTION_FIELDS:
        _apply_selection(bool_query, index_field, getattr(request, request_field))

    for request_field, index_field in _RANGE_FIELDS:
        range_filter = getattr(request, request_field)
        if range_filter is not None:
            bool_query["filter"].append(_range_clause(index_field, range_filter))

    if request.geo_radius is not None:
        bool_query["filter"].append(
            {
                "geo_distance": {
                    "distance": f"{request.geo_radius.radius_miles}mi",
                    "location": {
                        "lat": request.geo_radius.latitude,
                        "lon": request.geo_radius.longitude,
                    },
                }
            }
        )

    return {key: value for key, value in bool_query.items() if value}


def _knn_filter(bool_query: dict[str, list[dict[str, Any]]]) -> dict[str, Any] | None:
    clauses: dict[str, Any] = {}
    if bool_query.get("filter"):
        clauses["filter"] = bool_query["filter"]
    if bool_query.get("must_not"):
        clauses["must_not"] = bool_query["must_not"]
    return {"bool": clauses} if clauses else None


def _facet_aggregations(facet_size: int) -> dict[str, Any]:
    return {
        name: {"terms": {"field": field, "size": facet_size, "shard_size": facet_size * 3}}
        for name, field in _FACET_FIELDS.items()
    }


def _apply_selection(
    bool_query: dict[str, list[dict[str, Any]]],
    field: str,
    selection: SelectionFilter,
) -> None:
    if selection.include:
        bool_query["filter"].append(_selection_clause(field, selection.include, selection))
    if selection.exclude:
        bool_query["must_not"].append(_selection_clause(field, selection.exclude, selection))


def _selection_clause(field: str, values: list[str], selection: SelectionFilter) -> dict[str, Any]:
    clean_values = [value.strip() for value in values if value.strip()]
    if not clean_values:
        return {"match_none": {}}

    keyword_field = f"{field}.keyword"
    if selection.match_mode == TextMatchMode.exact and selection.operator == BooleanOperator.or_:
        return {"terms": {keyword_field: [value.casefold() for value in clean_values]}}

    clauses: list[dict[str, Any]] = []
    for value in clean_values:
        if selection.match_mode == TextMatchMode.exact:
            clauses.append({"term": {keyword_field: value.casefold()}})
        elif selection.match_mode == TextMatchMode.phrase:
            clauses.append({"match_phrase": {field: value}})
        elif selection.match_mode == TextMatchMode.prefix:
            clauses.append(
                {
                    "prefix": {
                        keyword_field: {
                            "value": value.casefold(),
                            "case_insensitive": True,
                        }
                    }
                }
            )
        else:
            clauses.append(
                {
                    "match": {
                        field: {
                            "query": value,
                            "fuzziness": "AUTO",
                            "operator": "and",
                        }
                    }
                }
            )

    if selection.operator == BooleanOperator.and_:
        return {"bool": {"must": clauses}}
    return {"bool": {"should": clauses, "minimum_should_match": 1}}


def _range_clause(field: str, value: NumericRangeFilter) -> dict[str, Any]:
    bounds: dict[str, float] = {}
    if value.minimum is not None:
        bounds["gte"] = value.minimum
    if value.maximum is not None:
        bounds["lte"] = value.maximum
    return {"range": {field: bounds}}


class CandidateSearchService:
    def __init__(self, client: Any | None = None) -> None:
        self.client = client or get_elasticsearch_client()

    def ensure_index(self) -> bool:
        try:
            if not self.client.indices.exists(index=CANDIDATE_INDEX_NAME):
                self.client.indices.create(index=CANDIDATE_INDEX_NAME, **CANDIDATE_INDEX_DEFINITION)
            if not self.client.indices.exists_alias(name=CANDIDATE_INDEX_ALIAS):
                self.client.indices.put_alias(index=CANDIDATE_INDEX_NAME, name=CANDIDATE_INDEX_ALIAS)
            return True
        except Exception:
            return False

    def search(self, request: CandidateSearchRequest) -> CandidateSearchResponse:
        try:
            hit_response = _response_body(
                self.client.search(index=CANDIDATE_INDEX_ALIAS, **build_candidate_search_body(request))
            )
            facet_response: dict[str, Any] | None = None
            if request.semantic_query_vector is not None and request.include_facets:
                facet_response = _response_body(
                    self.client.search(index=CANDIDATE_INDEX_ALIAS, **build_candidate_facet_body(request))
                )
        except Exception as exc:
            raise RuntimeError("Candidate search is temporarily unavailable") from exc

        hits_section = hit_response.get("hits", {})
        raw_hits = hits_section.get("hits", [])
        total, total_relation = _parse_total(hits_section.get("total", {}))
        hits = [_parse_hit(hit) for hit in raw_hits]

        facet_source = facet_response if facet_response is not None else hit_response
        facets = _parse_facets(facet_source.get("aggregations", {}))
        next_search_after = hits[-1].sort if hits and len(hits) == request.page_size else None

        return CandidateSearchResponse(
            took_ms=int(hit_response.get("took", 0)),
            facet_took_ms=int(facet_response.get("took", 0)) if facet_response is not None else None,
            timed_out=bool(hit_response.get("timed_out", False))
            or bool(facet_response and facet_response.get("timed_out", False)),
            total=total,
            total_relation=total_relation,
            hits=hits,
            facets=facets,
            next_search_after=next_search_after,
        )


def _response_body(response: Any) -> dict[str, Any]:
    body = response.body if hasattr(response, "body") else response
    return body if isinstance(body, dict) else dict(body)


def _parse_total(total_section: Any) -> tuple[int, str]:
    if isinstance(total_section, int):
        return total_section, "eq"
    if isinstance(total_section, dict):
        return int(total_section.get("value", 0)), str(total_section.get("relation", "eq"))
    return 0, "eq"


def _parse_hit(hit: dict[str, Any]) -> CandidateSearchHit:
    source = hit.get("_source", {})
    return CandidateSearchHit(
        candidate_id=str(source.get("candidate_id", hit.get("_id", ""))),
        score=hit.get("_score"),
        display_name=source.get("display_name"),
        headline=source.get("headline"),
        summary=source.get("summary"),
        current_title=source.get("current_title"),
        current_company=source.get("current_company"),
        city=source.get("city"),
        state=source.get("state"),
        country=source.get("country"),
        total_years_experience=source.get("total_years_experience"),
        skills=source.get("skills") or [],
        highlights=hit.get("highlight") or {},
        sort=hit.get("sort") or [],
    )


def _parse_facets(aggregations: dict[str, Any]) -> dict[str, list[FacetBucket]]:
    facets: dict[str, list[FacetBucket]] = {}
    for name, aggregation in aggregations.items():
        buckets = aggregation.get("buckets", []) if isinstance(aggregation, dict) else []
        facets[name] = [
            FacetBucket(
                key=str(bucket.get("key_as_string", bucket.get("key", ""))),
                count=int(bucket.get("doc_count", 0)),
            )
            for bucket in buckets
        ]
    return facets
