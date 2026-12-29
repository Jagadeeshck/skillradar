"""Hybrid job search and resume-aware fit. Registered before the /jobs/{job_id} route."""
from __future__ import annotations

from typing import Annotated, Literal

from fastapi import APIRouter, Depends, Query
from pydantic import AfterValidator
from sqlalchemy.orm import Session

from app.core.apm import set_transaction_name
from app.core.auth import require_role
from app.core.rate_limit import public_rate_limit
from app.db.session import get_db
from app.models import User
from app.schemas.job_search import JobFitResponse, JobSearchResponse
from app.services.embeddings_runtime import get_search_embedder
from app.services.hybrid_search import SearchFilters, SearchUnavailable, hybrid_search, keyword_fallback
from app.services.regions import COUNTRY_TO_REGION
from app.services.search import JobSearchIndexer
from app.services.semantic_profile import fit_jobs

router = APIRouter(prefix="/jobs", tags=["job-search"])


def _country(value: str | None) -> str | None:
    if value is None:
        return None
    code = value.upper()
    if code not in COUNTRY_TO_REGION:
        raise ValueError("unknown country")
    return code


Country = Annotated[str | None, AfterValidator(_country), Query(max_length=2, description="ISO-2 code of a supported country")]


@router.get("/search", response_model=JobSearchResponse, dependencies=[Depends(public_rate_limit)])
def search_jobs(
    q: str = Query(default="", max_length=300, description="Natural language, for example: remote Kubernetes roles in Berlin paying over 70k"),
    country: Country = None,
    work_mode: Literal["remote", "hybrid", "onsite", "unknown"] | None = None,
    min_salary: float | None = Query(default=None, ge=0, le=10_000_000),
    limit: int = Query(default=20, ge=1, le=50),
    offset: int = Query(default=0, ge=0, le=1000),
    db: Session = Depends(get_db),
) -> dict:
    set_transaction_name("skillradar.jobs.search")
    explicit = SearchFilters(country_code=country, work_mode=work_mode, min_salary=min_salary)
    try:
        result = hybrid_search(db, JobSearchIndexer(), get_search_embedder(), q, explicit, limit, offset)
    except SearchUnavailable:
        result = keyword_fallback(db, q, explicit, limit, offset)
    return {
        "mode": result.mode,
        "reason": result.reason,
        "semantic_text": result.text,
        "parsed_filters": result.filters.as_dict(),
        "items": [
            {"job": hit.job, "rank": hit.rank, "match_type": hit.match_type, "matched_filters": hit.matched_filters}
            for hit in result.hits
        ],
    }


@router.get("/fit", response_model=JobFitResponse)
def job_fit(
    limit: int = Query(default=20, ge=1, le=30),
    db: Session = Depends(get_db),
    user: User = Depends(require_role("job_seeker")),
) -> dict:
    set_transaction_name("skillradar.jobs.fit")
    result = fit_jobs(db, user, limit, JobSearchIndexer(), get_search_embedder())
    return {
        "mode": result.mode,
        "reason": result.reason,
        "needs_resume": result.needs_resume,
        "items": [
            {"job": item.job, "fit": item.fit, "why": item.why, "missing": item.missing, "is_adjacent": item.is_adjacent, "adjacent_to": item.adjacent_to, "match_type": item.match_type}
            for item in result.items
        ],
    }
