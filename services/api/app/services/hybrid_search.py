"""Hybrid job search: BM25 and kNN run as two plain Basic-tier requests and are fused client-side with RRF.

The rrf/linear retrievers are not used (see docs/semantic-search.md). The query text is never logged.
"""
from __future__ import annotations

import logging
import re
from dataclasses import asdict, dataclass, field
from typing import Any, Protocol

from sqlalchemy import func, or_
from sqlalchemy.orm import Session, joinedload

from app.core.config import settings
from app.models import Company, Job, JobSkill, Skill
from app.services.apm_observability import capture_observed_span
from app.services.classifier import AMBIGUOUS_ALIASES, ROLE_RULES, SKILL_CATALOG
from app.services.regions import _CITIES, _COUNTRY_NAMES

logger = logging.getLogger(__name__)

AMBIGUOUS_PLACES = frozenset({"reading", "bath", "nice", "cork"})
_PREPOSITION = r"(?:(?:based\s+)?(?:in|near|around|within)\s+)?"
_WORK_MODES = (("remote", r"\bremote(?:ly)?\b"), ("hybrid", r"\bhybrid\b"), ("onsite", r"\bon[\s-]?site\b|\bin[\s-]office\b"))
_EMPLOYMENT = (
    ("contract", r"\bcontract(?:or|ing)?\b"),
    ("permanent", r"\bpermanent\b|\bperm\b"),
    ("freelance", r"\bfreelanc(?:e|er|ing)\b"),
    ("part_time", r"\bpart[\s-]?time\b"),
    ("internship", r"\binterns?(?:hip)?s?\b"),
)
_SALARY_RE = re.compile(
    r"(?:(?:paying|pays|pay|salary|earning|earns|making)\s+)?"
    r"(?:(?:over|above|at\s+least|minimum|min|more\s+than|from|upwards\s+of)\s+)?"
    r"(?<![\w.#])(?P<cur>[£$€])?\s*(?P<num>\d{1,3}(?:,\d{3})+|\d+(?:\.\d+)?)\s*(?P<k>k\b)?(?P<plus>\+)?",
    re.IGNORECASE,
)
# Role family keywords come from the classifier's rules; hints only boost, they never filter.
_ROLE_HINTS = tuple((family, tuple(k for k in keywords if len(k) > 3)) for family, keywords in ROLE_RULES)
_SKILL_TERMS = sorted(
    (
        (alias, name)
        for name, (_, aliases) in SKILL_CATALOG.items()
        if name not in AMBIGUOUS_ALIASES
        for alias in {name.lower(), *aliases}
    ),
    key=lambda pair: -len(pair[0]),
)


class Embedder(Protocol):
    def embed(self, texts: list[str]) -> list[list[float]]: ...


class SearchUnavailable(Exception):
    """Elasticsearch could not answer the keyword leg; the caller falls back to Postgres."""


@dataclass
class SearchFilters:
    country_code: str | None = None
    city: str | None = None
    work_mode: str | None = None
    employment_type: str | None = None
    min_salary: float | None = None
    role_family: str | None = None
    skills: list[str] = field(default_factory=list)

    def as_dict(self) -> dict[str, Any]:
        return {key: value for key, value in asdict(self).items() if value not in (None, [], "")}


@dataclass
class ParsedQuery:
    filters: SearchFilters
    text: str


@dataclass
class Hit:
    job: Job
    rank: int
    match_type: str
    matched_filters: list[str]


@dataclass
class SearchResult:
    mode: str
    reason: str | None
    filters: SearchFilters
    text: str
    hits: list[Hit]


# ---------------------------------------------------------------- query parsing
def _cut(text: str, spans: list[tuple[int, int]]) -> str:
    for start, end in sorted(spans, reverse=True):
        text = text[:start] + " " + text[end:]
    return text


def _location_pattern(name: str) -> re.Pattern[str]:
    return re.compile(rf"(?<![\w-])({_PREPOSITION})({re.escape(name)})(?![\w-])", re.IGNORECASE)


def _find_location(text: str) -> tuple[str, str, str | None, tuple[int, int]] | None:
    """(kind, name, code, span) of the first country or city; the span includes a leading 'in'/'near'.
    Ambiguous place names (Reading, Bath, Nice, Cork) only count after a preposition."""
    names: list[tuple[str, str, str]] = [("country", name, code) for name, code in _COUNTRY_NAMES.items() if len(name) >= 4 or name in {"uk", "usa", "uae"}]
    names += [("city", name, code) for name, code in _CITIES.items()]
    names.sort(key=lambda item: -len(item[1]))
    for kind, name, code in names:
        for match in _location_pattern(name).finditer(text):
            if name in AMBIGUOUS_PLACES and not match.group(1):
                continue
            return kind, name, code, match.span()
    return None


def parse_query(text: str) -> ParsedQuery:
    """Deterministic natural-language parsing into filters and the residual semantic text."""
    filters = SearchFilters()
    spans: list[tuple[int, int]] = []
    working = text or ""
    for mode, pattern in _WORK_MODES:
        match = re.search(pattern, working, re.IGNORECASE)
        if match:
            filters.work_mode = mode
            spans.append(match.span())
            break
    for kind, pattern in _EMPLOYMENT:
        match = re.search(pattern, working, re.IGNORECASE)
        if match:
            filters.employment_type = kind
            spans.append(match.span())
            break
    for match in _SALARY_RE.finditer(working):
        value = float(match.group("num").replace(",", ""))
        if match.group("k"):
            value *= 1000
        if value >= 10_000:
            filters.min_salary = value
            spans.append(match.span())
            break
    working = _cut(working, spans)
    located = _find_location(working)
    if located:
        kind, name, code, span = located
        if kind == "city":
            filters.city = name.title()
        else:
            filters.country_code = code
        working = _cut(working, [span])
    lowered = working.lower()
    for alias, name in _SKILL_TERMS:
        if name not in filters.skills and re.search(rf"(?<![\w+#.]){re.escape(alias)}(?![\w+#])", lowered):
            filters.skills.append(name)
    for family, keywords in _ROLE_HINTS:
        if any(re.search(rf"\b{re.escape(keyword)}", lowered) for keyword in keywords):
            filters.role_family = family
            break
    return ParsedQuery(filters, re.sub(r"\s+", " ", working).strip(" ,.;"))


def merge_filters(parsed: SearchFilters, explicit: SearchFilters | None) -> SearchFilters:
    """Explicit request parameters win over what was parsed from the text."""
    if explicit is None:
        return parsed
    merged = SearchFilters(**{**asdict(parsed)})
    for name in ("country_code", "city", "work_mode", "employment_type", "min_salary", "role_family"):
        value = getattr(explicit, name)
        if value is not None:
            setattr(merged, name, value)
    return merged


# ---------------------------------------------------------------- Elasticsearch legs
def es_filter_clauses(filters: SearchFilters) -> list[dict[str, Any]]:
    clauses: list[dict[str, Any]] = []
    if filters.country_code:
        clauses.append({"term": {"country_code": filters.country_code.upper()}})
    if filters.city:
        clauses.append({"term": {"city": {"value": filters.city, "case_insensitive": True}}})
    if filters.work_mode:
        clauses.append({"term": {"work_mode": filters.work_mode}})
    if filters.employment_type:
        clauses.append({"term": {"employment_type": filters.employment_type}})
    if filters.min_salary is not None:
        clauses.append(
            {
                "bool": {
                    "should": [
                        {"range": {"salary_max_annual": {"gte": filters.min_salary}}},
                        {"range": {"salary_min_annual": {"gte": filters.min_salary}}},
                    ],
                    "minimum_should_match": 1,
                }
            }
        )
    return clauses


def bm25_request(text: str, filters: SearchFilters, window: int) -> dict[str, Any]:
    soft: list[dict[str, Any]] = [{"term": {"skills": {"value": skill, "case_insensitive": True, "boost": 2.0}}} for skill in filters.skills]
    if filters.role_family:
        soft.append({"term": {"role_family": {"value": filters.role_family, "boost": 1.5}}})
    must: list[dict[str, Any]] = (
        [{"multi_match": {"query": text, "fields": ["title^3", "skills^2", "role_family", "company", "description"]}}] if text else [{"match_all": {}}]
    )
    return {"query": {"bool": {"must": must, "should": soft, "filter": es_filter_clauses(filters)}}, "size": window, "_source": False}


def knn_request(vector: list[float], filters: SearchFilters, window: int) -> dict[str, Any]:
    knn: dict[str, Any] = {"field": "embedding", "query_vector": vector, "k": window, "num_candidates": max(window * 2, 200)}
    clauses = es_filter_clauses(filters)
    if clauses:
        knn["filter"] = {"bool": {"filter": clauses}}
    return {"knn": knn, "size": window, "_source": False}


def hit_ids(response: Any) -> list[int]:
    try:
        hits = response["hits"]["hits"]
    except (KeyError, TypeError):
        hits = []
    ids: list[int] = []
    for hit in hits:
        try:
            ids.append(int(hit["_id"]))
        except (KeyError, TypeError, ValueError):
            continue
    return ids


def rrf_fuse(rankings: dict[str, list[int]], k: int | None = None) -> list[tuple[int, float, set[str]]]:
    """Reciprocal rank fusion: score = sum 1/(k + rank). Returns (id, score, legs) best first; ties keep first-seen order."""
    constant = k if k is not None else settings.search_rrf_k
    scores: dict[int, float] = {}
    legs: dict[int, set[str]] = {}
    for leg, ids in rankings.items():
        for rank, item in enumerate(ids, start=1):
            scores[item] = scores.get(item, 0.0) + 1.0 / (constant + rank)
            legs.setdefault(item, set()).add(leg)
    return [(item, scores[item], legs[item]) for item in sorted(scores, key=lambda i: -scores[i])]


def match_type(legs: set[str]) -> str:
    return "both" if legs == {"keyword", "semantic"} else "semantic" if legs == {"semantic"} else "keyword"


def hydrate(db: Session, ids: list[int]) -> dict[int, Job]:
    if not ids:
        return {}
    rows = (
        db.query(Job)
        .outerjoin(Company)
        .options(joinedload(Job.company), joinedload(Job.skills).joinedload(JobSkill.skill))
        .filter(Job.id.in_(ids), func.lower(Job.status) == "open")
        .all()
    )
    return {job.id: job for job in rows}


def matched_filters(job: Job, filters: SearchFilters) -> list[str]:
    found: list[str] = []
    if filters.work_mode and job.work_mode == filters.work_mode:
        found.append("work_mode")
    if filters.employment_type and job.employment_type == filters.employment_type:
        found.append("employment_type")
    if filters.country_code and (job.country_code or "").upper() == filters.country_code.upper():
        found.append("country")
    if filters.city and (job.city or "").lower() == filters.city.lower():
        found.append("city")
    top = job.salary_max_annual if job.salary_max_annual is not None else job.salary_min_annual
    if filters.min_salary is not None and top is not None and float(top) >= filters.min_salary:
        found.append("min_salary")
    if filters.role_family and job.role_family == filters.role_family:
        found.append("role_family")
    names = {row.skill.name.lower() for row in job.skills or [] if row.skill}
    if any(skill.lower() in names for skill in filters.skills):
        found.append("skills")
    return found


def hybrid_search(
    db: Session,
    es: Any,
    embedder: Embedder | None,
    query: str,
    filters: SearchFilters | None = None,
    size: int = 20,
    offset: int = 0,
) -> SearchResult:
    """es is a JobSearchIndexer (client + read_index). Raises SearchUnavailable when the keyword leg fails."""
    parsed = parse_query(query)
    effective = merge_filters(parsed.filters, filters)
    text = parsed.text
    window = max(settings.search_rrf_window, offset + size)
    mode, reason = "keyword", None
    rankings: dict[str, list[int]] = {}
    with capture_observed_span("search.hybrid", "skillradar.search", {"skillradar.search_query_length": len(query or ""), "skillradar.search_has_embedder": embedder is not None}):
        try:
            index = es.read_index()
            rankings["keyword"] = hit_ids(es.client.search(index=index, **bm25_request(text, effective, window)))
        except Exception as exc:
            logger.warning("keyword search unavailable: %s", type(exc).__name__)
            raise SearchUnavailable(type(exc).__name__) from exc
        if embedder is None or not settings.search_hybrid_enabled:
            reason = "semantic_unavailable"
        elif not text:
            reason = "filters_only"
        else:
            try:
                vector = embedder.embed([text])[0]
                semantic = hit_ids(es.client.search(index=index, **knn_request(list(vector), effective, window)))
            except Exception as exc:  # embedder or kNN failure degrades to keyword
                logger.warning("semantic leg unavailable: %s", type(exc).__name__)
                reason = "semantic_failed"
            else:
                if semantic:
                    rankings["semantic"] = semantic
                    mode = "hybrid"
                else:
                    reason = "index_has_no_vectors"
        fused = rrf_fuse(rankings)
        jobs = hydrate(db, [item for item, _, _ in fused])
        hits: list[Hit] = []
        for item, _, legs in fused:
            job = jobs.get(item)
            if job is None:  # stale index entry (job deleted or closed)
                continue
            hits.append(Hit(job, len(hits) + 1, match_type(legs), matched_filters(job, effective)))
    logger.info("job search", extra={"ecs": {"event": {"action": "job_search"}, "skillradar": {"search_mode": mode, "search_query_length": len(query or ""), "search_results": len(hits)}}})
    return SearchResult(mode, reason, effective, text, hits[offset : offset + size])


def keyword_fallback(db: Session, query: str, filters: SearchFilters | None, size: int, offset: int) -> SearchResult:
    """Postgres-only search used when Elasticsearch is unreachable."""
    parsed = parse_query(query)
    effective = merge_filters(parsed.filters, filters)
    stmt = db.query(Job).outerjoin(Company).options(joinedload(Job.company), joinedload(Job.skills).joinedload(JobSkill.skill)).filter(func.lower(Job.status) == "open")
    if effective.country_code:
        stmt = stmt.filter(Job.country_code == effective.country_code.upper())
    if effective.city:
        stmt = stmt.filter(func.lower(Job.city) == effective.city.lower())
    if effective.work_mode:
        stmt = stmt.filter(Job.work_mode == effective.work_mode)
    if effective.employment_type:
        stmt = stmt.filter(Job.employment_type == effective.employment_type)
    if effective.min_salary is not None:
        stmt = stmt.filter(func.coalesce(Job.salary_max_annual, Job.salary_min_annual) >= effective.min_salary)
    for token in parsed.text.split()[:8]:
        like = f"%{token.replace('%', '').replace('_', '')}%"
        stmt = stmt.filter(or_(Job.title.ilike(like), Job.description.ilike(like), Company.name.ilike(like), Job.skills.any(JobSkill.skill.has(Skill.name.ilike(like)))))
    rows = stmt.order_by(Job.skillradar_score.desc(), Job.created_at.desc()).offset(offset).limit(size).all()
    hits = [Hit(job, offset + index + 1, "keyword", matched_filters(job, effective)) for index, job in enumerate(rows)]
    return SearchResult("keyword", "search_unavailable", effective, parsed.text, hits)
