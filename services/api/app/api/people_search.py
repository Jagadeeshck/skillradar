from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Response, status
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.apm import set_transaction_name
from app.core.auth import require_role
from app.db.session import get_db
from app.models import SavedSearch, User
from app.schemas.people_search import CandidateSearchRequest, CandidateSearchResponse
from app.schemas.saved_search import SavedSearchCreate, SavedSearchRead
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


MAX_SAVED_SEARCHES_PER_USER = 25


def _storable_request(request: CandidateSearchRequest) -> dict[str, object]:
    """Serialize a request for storage: the cursor and query vector are per-run, never saved."""
    return request.model_dump(mode="json", exclude={"search_after", "semantic_query_vector"})


def _get_saved_or_404(db: Session, user: User, saved_id: int) -> SavedSearch:
    row = db.query(SavedSearch).filter(SavedSearch.id == saved_id, SavedSearch.user_id == user.id).first()
    if row is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="saved_search_not_found")
    return row


def _name_taken(db: Session, user: User, name: str, exclude_id: int | None = None) -> bool:
    query = db.query(SavedSearch.id).filter(SavedSearch.user_id == user.id, SavedSearch.name == name)
    if exclude_id is not None:
        query = query.filter(SavedSearch.id != exclude_id)
    return query.first() is not None


def _commit_or_conflict(db: Session) -> None:
    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="saved_search_name_taken") from exc


@router.get("/saved", response_model=list[SavedSearchRead])
def list_saved_searches(
    db: Session = Depends(get_db), user: User = Depends(require_role("recruiter"))
) -> list[SavedSearch]:
    return db.query(SavedSearch).filter(SavedSearch.user_id == user.id).order_by(SavedSearch.name, SavedSearch.id).all()


@router.post("/saved", response_model=SavedSearchRead, status_code=status.HTTP_201_CREATED)
def create_saved_search(
    payload: SavedSearchCreate,
    db: Session = Depends(get_db),
    user: User = Depends(require_role("recruiter")),
) -> SavedSearch:
    set_transaction_name("skillradar.people_search.saved.create")
    if db.query(SavedSearch).filter(SavedSearch.user_id == user.id).count() >= MAX_SAVED_SEARCHES_PER_USER:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="saved_search_limit_reached")
    if _name_taken(db, user, payload.name):
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="saved_search_name_taken")
    row = SavedSearch(user_id=user.id, name=payload.name, request=_storable_request(payload.request))
    db.add(row)
    _commit_or_conflict(db)
    db.refresh(row)
    return row


@router.get("/saved/{saved_id}", response_model=SavedSearchRead)
def get_saved_search(
    saved_id: int, db: Session = Depends(get_db), user: User = Depends(require_role("recruiter"))
) -> SavedSearch:
    return _get_saved_or_404(db, user, saved_id)


@router.put("/saved/{saved_id}", response_model=SavedSearchRead)
def update_saved_search(
    saved_id: int,
    payload: SavedSearchCreate,
    db: Session = Depends(get_db),
    user: User = Depends(require_role("recruiter")),
) -> SavedSearch:
    set_transaction_name("skillradar.people_search.saved.update")
    row = _get_saved_or_404(db, user, saved_id)
    if _name_taken(db, user, payload.name, exclude_id=row.id):
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="saved_search_name_taken")
    row.name = payload.name
    row.request = _storable_request(payload.request)
    _commit_or_conflict(db)
    db.refresh(row)
    return row


@router.delete("/saved/{saved_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_saved_search(
    saved_id: int, db: Session = Depends(get_db), user: User = Depends(require_role("recruiter"))
) -> Response:
    row = _get_saved_or_404(db, user, saved_id)
    db.delete(row)
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)
