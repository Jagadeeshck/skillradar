from __future__ import annotations

from typing import Annotated, Literal

from fastapi import APIRouter, Depends, HTTPException, Query, Response, status
from sqlalchemy.orm import Session

from app.core.apm import set_transaction_name
from app.core.auth import require_role, require_user
from app.core.rate_limit import public_rate_limit
from app.db.session import get_db
from app.models import Company, User
from app.schemas.companies import CompanyReviews, ModerationReview, MyReview, ReviewCreate, ReviewReportCreate, ReviewReportResult
from app.services import reviews
from app.services.reviews import ReviewError

router = APIRouter(tags=["company-reviews"])


def _company_or_404(db: Session, company_id: int) -> Company:
    company = db.get(Company, company_id)
    if company is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Company not found")
    return company


def _raise(error: ReviewError) -> HTTPException:
    return HTTPException(status_code=error.status_code, detail=error.detail)


@router.post("/companies/{company_id}/reviews", response_model=MyReview, status_code=status.HTTP_201_CREATED)
def create_review(
    company_id: int,
    payload: ReviewCreate,
    db: Annotated[Session, Depends(get_db)],
    user: Annotated[User, Depends(require_role("job_seeker", "admin"))],
) -> dict:
    set_transaction_name("skillradar.company_reviews.create")
    company = _company_or_404(db, company_id)
    try:
        review = reviews.create_review(db, user, company, payload.model_dump())
    except ReviewError as error:
        raise _raise(error) from None
    return next(item for item in reviews.my_reviews(db, user, company_id) if item["id"] == review.id)


@router.get("/companies/{company_id}/reviews", response_model=CompanyReviews, dependencies=[Depends(public_rate_limit)])
def get_reviews(company_id: int, db: Annotated[Session, Depends(get_db)]) -> dict:
    set_transaction_name("skillradar.company_reviews.list")
    _company_or_404(db, company_id)
    return reviews.company_reviews(db, company_id)


@router.get("/companies/{company_id}/reviews/mine", response_model=list[MyReview])
def my_reviews(
    company_id: int,
    db: Annotated[Session, Depends(get_db)],
    user: Annotated[User, Depends(require_role("job_seeker", "admin"))],
) -> list[dict]:
    _company_or_404(db, company_id)
    return reviews.my_reviews(db, user, company_id)


@router.delete("/companies/{company_id}/reviews/mine", status_code=status.HTTP_204_NO_CONTENT)
def delete_my_reviews(
    company_id: int,
    db: Annotated[Session, Depends(get_db)],
    user: Annotated[User, Depends(require_role("job_seeker", "admin"))],
) -> Response:
    _company_or_404(db, company_id)
    if reviews.delete_my_reviews(db, user, company_id) == 0:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Review not found")
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post("/company-reviews/{review_id}/report", response_model=ReviewReportResult, status_code=status.HTTP_201_CREATED)
def report_review(
    review_id: int,
    payload: ReviewReportCreate,
    db: Annotated[Session, Depends(get_db)],
    user: Annotated[User, Depends(require_user)],
) -> dict:
    set_transaction_name("skillradar.company_reviews.report")
    try:
        reviews.report_review(db, user, review_id, payload.reason)
    except ReviewError as error:
        raise _raise(error) from None
    return {"reported": True}


_admin = [Depends(require_role("admin"))]


@router.get("/admin/company-reviews", response_model=list[ModerationReview], dependencies=_admin)
def moderation_queue(
    db: Annotated[Session, Depends(get_db)],
    status_filter: Annotated[Literal["pending", "hidden", "visible"], Query(alias="status")] = "pending",
) -> list[dict]:
    return reviews.moderation_queue(db, status_filter)


@router.post("/admin/company-reviews/{review_id}/hide", response_model=ModerationReview, dependencies=_admin)
def hide_review(review_id: int, db: Annotated[Session, Depends(get_db)]) -> dict:
    try:
        review = reviews.moderate(db, review_id, hide=True)
    except ReviewError as error:
        raise _raise(error) from None
    return reviews.moderation_item(review)


@router.post("/admin/company-reviews/{review_id}/unhide", response_model=ModerationReview, dependencies=_admin)
def unhide_review(review_id: int, db: Annotated[Session, Depends(get_db)]) -> dict:
    try:
        review = reviews.moderate(db, review_id, hide=False)
    except ReviewError as error:
        raise _raise(error) from None
    return reviews.moderation_item(review)
