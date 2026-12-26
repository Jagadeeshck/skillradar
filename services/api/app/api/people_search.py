from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, status

from app.core.auth import require_role
from app.schemas.people_search import CandidateSearchRequest, CandidateSearchResponse
from app.services.people_search import CandidateSearchService

router = APIRouter(prefix="/people-search", tags=["people-search"], dependencies=[Depends(require_role("recruiter"))])


@router.post("/query", response_model=CandidateSearchResponse)
def search_candidates(payload: CandidateSearchRequest) -> CandidateSearchResponse:
    try:
        return CandidateSearchService().search(payload)
    except RuntimeError as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=str(exc),
        ) from exc


@router.get("/capabilities")
def people_search_capabilities() -> dict[str, object]:
    return {
        "index": "candidate-profiles",
        "search_modes": ["keyword", "faceted", "geo", "hybrid_vector"],
        "pagination": "search_after",
        "facet_strategy": "denormalized keyword fields with doc values",
        "supported_logic": ["include", "exclude", "and", "or", "exact", "phrase", "prefix", "fuzzy"],
        "production_status": "architecture foundation; ingestion and scale validation are pending",
    }
