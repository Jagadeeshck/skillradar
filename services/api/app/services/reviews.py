"""First-party anonymous company reviews.

user_id is stored for the daily limits and the one-per-year rule only. It is never returned, and review text is never logged.
"""
from __future__ import annotations

import logging
from datetime import UTC, datetime, timedelta
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.config import settings
from app.models import Company, CompanyReview, CompanyReviewReport, User
from app.services.apm_observability import stable_hash

logger = logging.getLogger(__name__)

AUTO_HIDE_REPORTS = 3
RATING_FIELDS = ("rating_culture", "rating_work_life", "rating_pay_benefits", "rating_management", "rating_growth")
TEXT_LIMIT = 50
_COUNTED = (CompanyReview.status == "visible", CompanyReview.source == "first_party")
TOMBSTONE = "deleted"


class ReviewError(Exception):
    def __init__(self, status_code: int, detail: str) -> None:
        super().__init__(detail)
        self.status_code = status_code
        self.detail = detail


def _log(action: str, review_id: int) -> None:
    logger.info(action, extra={"ecs": {"event.action": action, "skillradar.review_id_hash": stable_hash(review_id)}})


def _now() -> datetime:
    return datetime.now(UTC)


def create_review(db: Session, user: User, company: Company, data: dict[str, Any]) -> CompanyReview:
    year = _now().year
    duplicate = db.scalar(
        select(CompanyReview.id).where(CompanyReview.company_id == company.id, CompanyReview.user_id == user.id, CompanyReview.period_year == year)
    )
    if duplicate is not None:
        raise ReviewError(409, "already_reviewed_this_year")
    since = _now() - timedelta(hours=24)
    recent = db.scalar(select(func.count(CompanyReview.id)).where(CompanyReview.user_id == user.id, CompanyReview.created_at >= since)) or 0
    if recent >= settings.review_max_per_day:
        raise ReviewError(429, "review_limit_reached")
    review = CompanyReview(company_id=company.id, user_id=user.id, source="first_party", period_year=year, status="visible", report_count=0, **data)
    db.add(review)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise ReviewError(409, "already_reviewed_this_year") from None
    db.refresh(review)
    _log("company_review.created", review.id)
    return review


def _public_item(review: CompanyReview) -> dict[str, Any]:
    item = {field: getattr(review, field) for field in RATING_FIELDS}
    return {
        **item,
        "id": review.id,
        "relationship": review.relationship,
        "year": review.period_year,
        "interview_rating": review.interview_rating,
        "pros": review.pros,
        "cons": review.cons,
        "interview_notes": review.interview_notes,
    }


def summaries(db: Session, company_ids: list[int]) -> dict[int, dict[str, Any]]:
    """Per company: {count, thin} below the threshold, the full aggregate at or above it. Companies without reviews are absent."""
    if not company_ids:
        return {}
    columns = [func.avg(getattr(CompanyReview, field)) for field in RATING_FIELDS]
    rows = db.execute(
        select(
            CompanyReview.company_id,
            func.count(CompanyReview.id),
            func.count(CompanyReview.interview_rating),
            func.avg(CompanyReview.interview_rating),
            *columns,
        )
        .where(CompanyReview.company_id.in_(company_ids), *_COUNTED)
        .group_by(CompanyReview.company_id)
    ).all()
    relationship_rows = db.execute(
        select(CompanyReview.company_id, CompanyReview.relationship, func.count(CompanyReview.id))
        .where(CompanyReview.company_id.in_(company_ids), *_COUNTED)
        .group_by(CompanyReview.company_id, CompanyReview.relationship)
    ).all()
    relationships: dict[int, dict[str, int]] = {}
    for company_id, relationship, count in relationship_rows:
        relationships.setdefault(company_id, {})[relationship] = int(count)
    result: dict[int, dict[str, Any]] = {}
    for company_id, count, interview_count, interview_avg, *averages in rows:
        count = int(count)
        if count < settings.review_min_count:
            result[company_id] = {"count": count, "thin": True}
            continue
        ratings = {field.removeprefix("rating_"): round(float(value), 2) for field, value in zip(RATING_FIELDS, averages, strict=True)}
        show_interview = int(interview_count) >= settings.review_min_count
        result[company_id] = {
            "count": count,
            "thin": False,
            "overall": round(sum(ratings.values()) / len(ratings), 2),
            "ratings": ratings,
            "interview_count": int(interview_count) if show_interview else None,
            "interview_rating": round(float(interview_avg), 2) if show_interview else None,
            "relationships": relationships.get(company_id, {}),
        }
    return result


def summary_for(db: Session, company_id: int) -> dict[str, Any]:
    return summaries(db, [company_id]).get(company_id, {"count": 0, "thin": True})


def company_reviews(db: Session, company_id: int) -> dict[str, Any]:
    summary = summary_for(db, company_id)
    items: list[dict[str, Any]] = []
    if not summary["thin"]:
        rows = db.scalars(select(CompanyReview).where(CompanyReview.company_id == company_id, *_COUNTED).order_by(CompanyReview.id.desc()).limit(TEXT_LIMIT)).all()
        items = [_public_item(row) for row in rows]
    return {"summary": summary, "items": items}


def my_reviews(db: Session, user: User, company_id: int) -> list[dict[str, Any]]:
    rows = db.scalars(
        select(CompanyReview).where(CompanyReview.company_id == company_id, CompanyReview.user_id == user.id, CompanyReview.status != TOMBSTONE).order_by(CompanyReview.id.desc())
    ).all()
    return [{**_public_item(row), "id": row.id, "status": row.status, "created_at": row.created_at} for row in rows]


def delete_my_reviews(db: Session, user: User, company_id: int) -> int:
    rows = db.scalars(select(CompanyReview).where(CompanyReview.company_id == company_id, CompanyReview.user_id == user.id, CompanyReview.status != TOMBSTONE)).all()
    for row in rows:
        # Soft delete: only a marker (user_id, company_id, period_year, created_at) stays for the one-per-year rule and the daily cap.
        # Ratings, relationship and text are cleared. The marker is never returned: every public and admin query excludes status 'deleted'.
        for field in (*RATING_FIELDS, "interview_rating", "relationship", "pros", "cons", "interview_notes"):
            setattr(row, field, None)
        row.status = TOMBSTONE
    db.commit()
    for row in rows:
        _log("company_review.deleted", row.id)
    return len(rows)


def report_review(db: Session, reporter: User, review_id: int, reason: str) -> None:
    review = db.get(CompanyReview, review_id)
    if review is None or review.status in ("hidden", TOMBSTONE):
        raise ReviewError(404, "review_not_found")
    if review.user_id == reporter.id:
        raise ReviewError(400, "cannot_report_own_review")
    exists = db.scalar(
        select(CompanyReviewReport.id).where(CompanyReviewReport.review_id == review_id, CompanyReviewReport.reporter_user_id == reporter.id)
    )
    if exists is not None:
        raise ReviewError(409, "already_reported")
    since = _now() - timedelta(hours=24)
    recent = db.scalar(select(func.count(CompanyReviewReport.id)).where(CompanyReviewReport.reporter_user_id == reporter.id, CompanyReviewReport.created_at >= since)) or 0
    if recent >= settings.review_max_reports_per_day:
        raise ReviewError(429, "report_limit_reached")
    db.add(CompanyReviewReport(review_id=review_id, reporter_user_id=reporter.id, reason=reason))
    review.report_count = (review.report_count or 0) + 1
    db.flush()
    if review.status == "visible" and review.moderation_cleared_at is None and _qualified_reporters(db, review_id) >= AUTO_HIDE_REPORTS:
        review.status = "pending"  # only an admin decides hidden or visible
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise ReviewError(409, "already_reported") from None
    _log("company_review.reported", review_id)


def _qualified_reporters(db: Session, review_id: int) -> int:
    """Distinct reporter accounts at least review_reporter_min_age_days old."""
    cutoff = _now() - timedelta(days=settings.review_reporter_min_age_days)
    return int(
        db.scalar(
            select(func.count(func.distinct(CompanyReviewReport.reporter_user_id)))
            .join(User, User.id == CompanyReviewReport.reporter_user_id)
            .where(CompanyReviewReport.review_id == review_id, User.created_at <= cutoff)
        )
        or 0
    )


def moderate(db: Session, review_id: int, hide: bool) -> CompanyReview:
    review = db.get(CompanyReview, review_id)
    if review is None or review.status == TOMBSTONE:
        raise ReviewError(404, "review_not_found")
    review.status = "hidden" if hide else "visible"
    if not hide:
        review.report_count = 0
        review.moderation_cleared_at = _now()
    db.commit()
    db.refresh(review)
    _log("company_review.hidden" if hide else "company_review.unhidden", review_id)
    return review


def moderation_item(review: CompanyReview) -> dict[str, Any]:
    return {**_public_item(review), "id": review.id, "company_id": review.company_id, "status": review.status, "report_count": review.report_count}


def moderation_queue(db: Session, status: str, limit: int = 50) -> list[dict[str, Any]]:
    rows = db.scalars(select(CompanyReview).where(CompanyReview.status == status).order_by(CompanyReview.report_count.desc(), CompanyReview.id).limit(limit)).all()
    return [moderation_item(row) for row in rows]
