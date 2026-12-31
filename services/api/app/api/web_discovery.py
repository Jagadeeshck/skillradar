"""Opt-in web discovery for job seekers and admin review of discovered boards. Off unless the user opts in and a provider is configured."""
from __future__ import annotations
import logging
from datetime import datetime, timezone
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session
from app.core.apm import set_transaction_name
from app.core.auth import require_role
from app.core.rate_limit import public_rate_limit
from app.db.session import get_db
from app.models import CompanyBoard, User, WebDiscoverySettings
from app.schemas.web_discovery import DiscoveredBoardRead, WebDiscoverySearchResponse, WebDiscoverySettingsRead, WebDiscoverySettingsWrite
from app.services.company_boards import probe_board
from app.services.web_discovery import discovery
from app.services.web_discovery.provider import get_provider, provider_configured
from app.services.web_discovery.queries import build_queries
logger = logging.getLogger(__name__)
router = APIRouter(tags=["web-discovery"])
admin_router = APIRouter(prefix="/admin/discovered-boards", tags=["admin"], dependencies=[Depends(require_role("admin"))])
def _enabled(db: Session, user: User) -> bool:
    row = db.query(WebDiscoverySettings).filter(WebDiscoverySettings.user_id == user.id).first()
    return bool(row and row.enabled)
@router.get("/jobs/web-discovery/settings", response_model=WebDiscoverySettingsRead)
def get_settings(user: User = Depends(require_role("job_seeker")), db: Session = Depends(get_db)) -> dict:
    return {"enabled": _enabled(db, user), "provider_configured": provider_configured()}
@router.put("/jobs/web-discovery/settings", response_model=WebDiscoverySettingsRead)
def put_settings(payload: WebDiscoverySettingsWrite, user: User = Depends(require_role("job_seeker")), db: Session = Depends(get_db)) -> dict:
    row = db.query(WebDiscoverySettings).filter(WebDiscoverySettings.user_id == user.id).first()
    if row is None:
        row = WebDiscoverySettings(user_id=user.id, enabled=payload.enabled)
        db.add(row)
    else:
        row.enabled = payload.enabled
    db.commit()
    return {"enabled": row.enabled, "provider_configured": provider_configured()}
@router.post("/jobs/web-discovery/search", response_model=WebDiscoverySearchResponse, dependencies=[Depends(public_rate_limit)])
def search(user: User = Depends(require_role("job_seeker")), db: Session = Depends(get_db)) -> dict:
    set_transaction_name("skillradar.jobs.web_discovery_search")
    def reply(enabled: bool, configured: bool, reason: str | None, queries: list[str] | None = None, items: list | None = None, cached: bool = False, budget: bool = False) -> dict:
        return {"enabled": enabled, "provider_configured": configured, "queries": queries or [], "items": items or [], "cached": cached, "reason": reason, "budget": discovery.budget_snapshot(user.id) if budget else None}
    if not _enabled(db, user):
        return reply(False, provider_configured(), "disabled")
    provider = get_provider()
    if provider is None or not provider_configured():
        return reply(True, False, "not_configured")
    queries = build_queries(db, user)
    if not queries:
        return reply(True, True, "no_profile")
    try:
        outcome = discovery.run_search(db, user, provider, queries)
    except discovery.BudgetUnavailable:
        return reply(True, True, "unavailable", queries)
    return reply(True, True, outcome.reason, queries, outcome.items, outcome.cached, budget=True)
def _pending(db: Session, board_id: int) -> CompanyBoard:
    board = db.get(CompanyBoard, board_id)
    if board is None or board.origin != "discovered":
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="discovered_board_not_found")
    return board
@admin_router.get("", response_model=list[DiscoveredBoardRead])
def list_pending(db: Session = Depends(get_db)) -> list[CompanyBoard]:
    return db.query(CompanyBoard).filter(CompanyBoard.origin == "discovered", CompanyBoard.review_status == "pending").order_by(CompanyBoard.id).all()
@admin_router.post("/{board_id}/approve", response_model=DiscoveredBoardRead)
def approve(board_id: int, db: Session = Depends(get_db)) -> CompanyBoard:
    board = _pending(db, board_id)
    result, count = probe_board(board.provider, board.board_id)
    board.last_status, board.last_job_count = result, count
    if result != "public":
        db.commit()
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="probe_not_public")
    board.enabled, board.review_status = True, "approved"
    board.verified_at = datetime.now(timezone.utc)
    board.consecutive_failures = 0
    db.commit()
    db.refresh(board)
    return board
@admin_router.post("/{board_id}/reject", response_model=DiscoveredBoardRead)
def reject(board_id: int, db: Session = Depends(get_db)) -> CompanyBoard:
    board = _pending(db, board_id)
    board.enabled, board.review_status = False, "rejected"
    db.commit()
    db.refresh(board)
    return board
