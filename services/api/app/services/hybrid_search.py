"""Hybrid job search: BM25 and kNN run as two plain Basic-tier requests and are fused client-side with RRF.

The rrf/linear retrievers are not used (see docs/semantic-search.md). The query text is never logged.
"""
from __future__ import annotations

import logging
import math
import re
from dataclasses import asdict, dataclass, field, replace
from typing import Any, Protocol

from sqlalchemy import func, or_
from sqlalchemy.orm import Session, joinedload

from app.core.config import settings
from app.models import Company, Job, JobSkill, Skill
from app.services.apm_observability import capture_observed_span
from app.services.classifier import AMBIGUOUS_ALIASES, ROLE_RULES, SKILL_CATALOG
from app.services.job_groups import group_duplicates
from app.services.job_origin import LIVE_SOURCES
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
    require_salary: bool = False

    def as_dict(self) -> dict[str, Any]:
        return {key: value for key, value in asdict(self).items() if value not in (None, [], "", False)}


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
    locations: list[dict[str, Any]] = field(default_factory=list)


@dataclass
class SearchResult:
    mode: str
    reason: str | None
    filters: SearchFilters
    text: str
    hits: list[Hit]
    relaxed: list[str] = field(default_factory=list)
    relaxation_note: str | None = None
    include_demo: bool = False


# ---------------------------------------------------------------- lexical text
# Words that carry no search intent. They are stripped before the lexical leg (the semantic leg still sees the full text).
STOPWORDS = frozenset(
    "a an the and or of for from to in on at by with without as is are be into about around over under near"
    " my me i we you your our their it its this that these those who what which how"
    " protect protects protecting find finding looking look want need get give show"
    " role roles job jobs work works working position positions opening openings vacancy vacancies career careers".split()
)
# Title words that match too many unrelated jobs to be the only reason to return one; they only add a small score.
GENERIC_TERMS = frozenset("system systems engineer engineers engineering developer developers manager managers senior junior lead staff principal".split())
LEXICAL_WORD = re.compile(r"[\w+#.]+", re.UNICODE)
MIN_CONTENT_MATCH = 0.34
GENERIC_BOOST = 0.3


def lexical_split(text: str) -> tuple[list[str], list[str]]:
    """(content terms, generic terms) of the query text with stopwords removed. When only generic terms are left they become the content."""
    content: list[str] = []
    generic: list[str] = []
    for word in LEXICAL_WORD.findall((text or "").lower()):
        word = word.strip(".")
        if not word or word in STOPWORDS:
            continue
        (generic if word in GENERIC_TERMS else content).append(word)
    if not content:
        content, generic = generic, []
    return content, generic


def lexical_text(text: str) -> str:
    return " ".join(lexical_split(text)[0])


def min_content_terms(count: int) -> int:
    """How many content terms a document must contain (34 percent, rounded down, at least one), as Elasticsearch minimum_should_match."""
    return max(1, math.floor(count * MIN_CONTENT_MATCH)) if count else 0


def leg_weights(filters: SearchFilters, text: str) -> dict[str, float]:
    """Per-leg fusion weights. Concept-like queries (no skill, no role family, at least three words) lean semantic."""
    semantic = settings.search_semantic_weight
    if not filters.skills and not filters.role_family and len(LEXICAL_WORD.findall(text or "")) >= 3:
        semantic *= settings.search_concept_semantic_boost
    return {"keyword": settings.search_keyword_weight, "semantic": semantic}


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
    merged.require_salary = explicit.require_salary or merged.require_salary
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
    if filters.min_salary is not None and filters.require_salary:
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
    fields = ["title^3", "skills^2", "role_family", "company", "description"]
    content, generic = lexical_split(text)
    # Content terms must match (34 percent of them, tuned on the eval); generic terms (system, engineer, senior ...) only add a small score.
    # Both sit in one should group, so a job that matches only generic words can still be returned, far below real matches.
    clauses: list[dict[str, Any]] = []
    if content:
        clauses.append({"multi_match": {"query": " ".join(content), "fields": fields, "minimum_should_match": f"{int(MIN_CONTENT_MATCH * 100)}%"}})
    if generic:
        clauses.append({"multi_match": {"query": " ".join(generic), "fields": fields, "boost": GENERIC_BOOST}})
    must: list[dict[str, Any]] = [{"bool": {"should": clauses, "minimum_should_match": 1}}] if clauses else [{"match_all": {}}]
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


def hit_scores(response: Any) -> dict[int, float]:
    """Elasticsearch _score by job id (for kNN: (1 + cosine) / 2)."""
    try:
        hits = response["hits"]["hits"]
    except (KeyError, TypeError):
        hits = []
    scores: dict[int, float] = {}
    for hit in hits:
        try:
            scores[int(hit["_id"])] = float(hit["_score"])
        except (KeyError, TypeError, ValueError):
            continue
    return scores
def rrf_fuse(rankings: dict[str, list[int]], k: int | None = None, weights: dict[str, float] | None = None) -> list[tuple[int, float, set[str]]]:
    """Weighted reciprocal rank fusion: score = sum weight(leg) / (k + rank). Returns (id, score, legs) best first; ties keep first-seen order."""
    constant = k if k is not None else settings.search_rrf_k
    scores: dict[int, float] = {}
    legs: dict[int, set[str]] = {}
    for leg, ids in rankings.items():
        for rank, item in enumerate(ids, start=1):
            scores[item] = scores.get(item, 0.0) + (weights or {}).get(leg, 1.0) / (constant + rank)
            legs.setdefault(item, set()).add(leg)
    return [(item, scores[item], legs[item]) for item in sorted(scores, key=lambda i: -scores[i])]


def match_type(legs: set[str]) -> str:
    return "both" if legs == {"keyword", "semantic"} else "semantic" if legs == {"semantic"} else "keyword"


def real_only(stmt: Any, include_demo: bool) -> Any:
    """Restrict a Job query to live sources unless demo, mock and imported origins are asked for."""
    return stmt if include_demo else stmt.filter(func.lower(Job.source).in_(LIVE_SOURCES))
def hydrate(db: Session, ids: list[int], include_demo: bool = False) -> dict[int, Job]:
    if not ids:
        return {}
    stmt = (
        db.query(Job)
        .outerjoin(Company)
        .options(joinedload(Job.company), joinedload(Job.skills).joinedload(JobSkill.skill))
        .filter(Job.id.in_(ids), func.lower(Job.status) == "open")
    )
    rows = real_only(stmt, include_demo).all()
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


def top_salary(job: Job) -> float | None:
    value = job.salary_max_annual if job.salary_max_annual is not None else job.salary_min_annual
    return float(value) if value is not None else None
def salary_status(job: Job) -> str:
    stated = any(v is not None for v in (job.salary_min_annual, job.salary_max_annual, job.salary_min, job.salary_max))
    return "stated" if stated else "not_stated"
def meets_salary(job: Job, minimum: float | None) -> bool:
    top = top_salary(job)
    return minimum is not None and top is not None and top >= minimum
def relaxation_steps(filters: SearchFilters) -> list[tuple[str, SearchFilters]]:
    """Cumulative relaxations in order: work_mode, city to country, employment_type. Only filters that are set take part."""
    steps: list[tuple[str, SearchFilters]] = []
    current = filters
    if current.work_mode:
        current = replace(current, work_mode=None)
        steps.append(("work_mode", current))
    if current.city:
        code = current.country_code or _CITIES.get(current.city.lower())
        current = replace(current, city=None, country_code=code)
        steps.append(("city", current))
    if current.employment_type:
        current = replace(current, employment_type=None)
        steps.append(("employment_type", current))
    return steps
def relaxation_note(original: SearchFilters, relaxed: list[str]) -> str | None:
    if not relaxed:
        return None
    labels = {
        "work_mode": f"work mode ({original.work_mode})",
        "city": f"city ({original.city} widened to its country)",
        "employment_type": f"employment type ({original.employment_type})",
    }
    return f"Fewer than {settings.search_min_results} jobs matched every filter, so these were relaxed: " + ", ".join(labels[name] for name in relaxed) + "."
def _fuse_and_hydrate(db: Session, rankings: dict[str, list[int]], filters: SearchFilters, text: str, include_demo: bool) -> list[tuple[Job, set[str]]]:
    fused = rrf_fuse(rankings, weights=leg_weights(filters, text))
    jobs = hydrate(db, [item for item, _, _ in fused], include_demo)
    scored: list[tuple[float, int, Job, set[str]]] = []
    for position, (item, score, legs) in enumerate(fused):
        job = jobs.get(item)
        if job is None:  # stale index entry (job deleted or closed) or filtered by origin
            continue
        if filters.min_salary is not None and meets_salary(job, filters.min_salary):
            score *= settings.search_salary_boost  # soft salary: jobs without a stated salary are neither boosted nor excluded
        scored.append((score, position, job, legs))
    scored.sort(key=lambda row: (-row[0], row[1]))
    return [(job, legs) for _, _, job, legs in scored]
def _legs(es: Any, embedder: Embedder | None, text: str, filters: SearchFilters, window: int) -> tuple[dict[str, list[int]], str, str | None]:
    mode, reason = "keyword", None
    rankings: dict[str, list[int]] = {}
    try:
        index = es.read_index()
        rankings["keyword"] = hit_ids(es.client.search(index=index, **bm25_request(text, filters, window)))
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
            semantic = hit_ids(es.client.search(index=index, **knn_request(list(vector), filters, window)))
        except Exception as exc:  # embedder or kNN failure degrades to keyword
            logger.warning("semantic leg unavailable: %s", type(exc).__name__)
            reason = "semantic_failed"
        else:
            if semantic:
                rankings["semantic"] = semantic
                mode = "hybrid"
            else:
                reason = "index_has_no_vectors"
    return rankings, mode, reason
def _finish(rows: list[tuple[Job, str]], original: SearchFilters, offset: int, size: int) -> tuple[list[Hit], int]:
    """Group duplicate postings, then slice. Returns (page, total groups)."""
    grouped = group_duplicates(rows, job_of=lambda row: row[0])
    hits = [Hit(row[0], index + 1, row[1], matched_filters(row[0], original), locations) for index, (row, locations) in enumerate(grouped)]
    return hits[offset : offset + size], len(hits)
def hybrid_search(
    db: Session,
    es: Any,
    embedder: Embedder | None,
    query: str,
    filters: SearchFilters | None = None,
    size: int = 20,
    offset: int = 0,
    include_demo: bool = False,
) -> SearchResult:
    """es is a JobSearchIndexer (client + read_index). Raises SearchUnavailable when the keyword leg fails.
    Hard filters: country, city, work mode, employment type. Soft: salary, role family, skills. When fewer than
    SEARCH_MIN_RESULTS come back the hard filters are relaxed in order and the response says which."""
    parsed = parse_query(query)
    effective = merge_filters(parsed.filters, filters)
    text = parsed.text
    window = max(settings.search_rrf_window, offset + size)
    relaxed: list[str] = []
    with capture_observed_span("search.hybrid", "skillradar.search", {"skillradar.search_query_length": len(query or ""), "skillradar.search_has_embedder": embedder is not None}):
        rankings, mode, reason = _legs(es, embedder, text, effective, window)
        rows = [(job, match_type(legs)) for job, legs in _fuse_and_hydrate(db, rankings, effective, text, include_demo)]
        page, total = _finish(rows, effective, offset, size)
        seen = {job.id for job, _ in rows}
        for name, step in relaxation_steps(effective):
            if total >= settings.search_min_results:
                break
            step_rankings, _, _ = _legs(es, embedder, text, step, window)
            extra = [(job, match_type(legs)) for job, legs in _fuse_and_hydrate(db, step_rankings, step, text, include_demo) if job.id not in seen]
            relaxed.append(name)
            rows += extra  # exact matches stay first, relaxed matches follow
            seen |= {job.id for job, _ in extra}
            page, total = _finish(rows, effective, offset, size)
    logger.info("job search", extra={"ecs": {"event": {"action": "job_search"}, "skillradar": {"search_mode": mode, "search_query_length": len(query or ""), "search_results": total, "search_relaxed": len(relaxed)}}})
    return SearchResult(mode, reason, effective, text, page, relaxed, relaxation_note(effective, relaxed), include_demo)
def _fallback_rows(db: Session, filters: SearchFilters, tokens: list[str], window: int, include_demo: bool) -> list[Job]:
    stmt = db.query(Job).outerjoin(Company).options(joinedload(Job.company), joinedload(Job.skills).joinedload(JobSkill.skill)).filter(func.lower(Job.status) == "open")
    stmt = real_only(stmt, include_demo)
    if filters.country_code:
        stmt = stmt.filter(Job.country_code == filters.country_code.upper())
    if filters.city:
        stmt = stmt.filter(func.lower(Job.city) == filters.city.lower())
    if filters.work_mode:
        stmt = stmt.filter(Job.work_mode == filters.work_mode)
    if filters.employment_type:
        stmt = stmt.filter(Job.employment_type == filters.employment_type)
    if filters.min_salary is not None and filters.require_salary:
        stmt = stmt.filter(func.coalesce(Job.salary_max_annual, Job.salary_min_annual) >= filters.min_salary)
    for token in tokens[:8]:
        like = f"%{token.replace('%', '').replace('_', '')}%"
        stmt = stmt.filter(or_(Job.title.ilike(like), Job.description.ilike(like), Company.name.ilike(like), Job.skills.any(JobSkill.skill.has(Skill.name.ilike(like)))))
    rows = stmt.order_by(Job.skillradar_score.desc(), Job.created_at.desc(), Job.id).limit(window).all()
    if filters.min_salary is not None:  # soft salary: stable sort keeps the score order inside each group
        rows.sort(key=lambda job: not meets_salary(job, filters.min_salary))
    return rows
def keyword_fallback(db: Session, query: str, filters: SearchFilters | None, size: int, offset: int, include_demo: bool = False) -> SearchResult:
    """Postgres-only search used when Elasticsearch is unreachable. Same hard and soft filters and relaxation as hybrid_search."""
    parsed = parse_query(query)
    effective = merge_filters(parsed.filters, filters)
    tokens = lexical_split(parsed.text)[0]
    window = max(settings.search_rrf_window, offset + size)
    relaxed: list[str] = []
    rows = [(job, "keyword") for job in _fallback_rows(db, effective, tokens, window, include_demo)]
    page, total = _finish(rows, effective, offset, size)
    seen = {job.id for job, _ in rows}
    for name, step in relaxation_steps(effective):
        if total >= settings.search_min_results:
            break
        extra = [(job, "keyword") for job in _fallback_rows(db, step, tokens, window, include_demo) if job.id not in seen]
        relaxed.append(name)
        rows += extra
        seen |= {job.id for job, _ in extra}
        page, total = _finish(rows, effective, offset, size)
    return SearchResult("keyword", "search_unavailable", effective, parsed.text, page, relaxed, relaxation_note(effective, relaxed), include_demo)
