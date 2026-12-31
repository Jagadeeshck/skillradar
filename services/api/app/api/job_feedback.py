"""A job seeker's good / not-a-fit verdicts on jobs. Owner-private. Registered before the /jobs/{job_id} route."""
from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Response, status
from sqlalchemy.orm import Session

from app.core.auth import require_role
from app.db.session import get_db
from app.models import Job, User
from app.schemas.job_feedback import FitFeedbackItem, FitFeedbackList, FitFeedbackWrite
from app.services import job_feedback

router = APIRouter(prefix="/jobs", tags=["job-feedback"])


@router.get("/fit-feedback", response_model=FitFeedbackList)
def list_fit_feedback(db: Session = Depends(get_db), user: User = Depends(require_role("job_seeker"))) -> dict:
    return {"items": [{"job_id": r.job_id, "verdict": r.verdict, "reason": r.reason} for r in job_feedback.list_feedback(db, user.id)]}


@router.put("/{job_id}/fit-feedback", response_model=FitFeedbackItem)
def put_fit_feedback(job_id: int, payload: FitFeedbackWrite, db: Session = Depends(get_db), user: User = Depends(require_role("job_seeker"))) -> dict:
    job = db.get(Job, job_id)
    if job is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="job_not_found")
    row = job_feedback.upsert_feedback(db, user.id, job, payload.verdict, payload.reason)
    return {"job_id": row.job_id, "verdict": row.verdict, "reason": row.reason}


@router.delete("/{job_id}/fit-feedback", status_code=status.HTTP_204_NO_CONTENT)
def delete_fit_feedback(job_id: int, db: Session = Depends(get_db), user: User = Depends(require_role("job_seeker"))) -> Response:
    if not job_feedback.delete_feedback(db, user.id, job_id):
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="feedback_not_found")
    return Response(status_code=status.HTTP_204_NO_CONTENT)
