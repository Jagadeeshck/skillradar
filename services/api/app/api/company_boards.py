from __future__ import annotations

import logging

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.auth import require_role
from app.db.session import get_db
from app.models import CompanyBoard
from app.schemas.company_boards import CompanyBoardCreate, CompanyBoardRead, CompanyBoardUpdate
from app.services.apm_observability import stable_hash
from app.services.company_boards import verify_board

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/admin/company-boards", tags=["admin"], dependencies=[Depends(require_role("admin"))])


def _log(action: str, board: CompanyBoard) -> None:
    logger.info(
        "company board %s",
        action,
        extra={"ecs": {"event.action": f"company_board.{action}", "skillradar.board_hash": stable_hash(f"{board.provider}:{board.board_id}"), "skillradar.provider": board.provider}},
    )


def _get(db: Session, board_id: int) -> CompanyBoard:
    board = db.get(CompanyBoard, board_id)
    if board is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="company_board_not_found")
    return board


@router.get("", response_model=list[CompanyBoardRead])
def list_company_boards(db: Session = Depends(get_db)) -> list[CompanyBoard]:
    return db.query(CompanyBoard).order_by(CompanyBoard.provider, CompanyBoard.company_name).all()


@router.post("", response_model=CompanyBoardRead, status_code=status.HTTP_201_CREATED)
def create_company_board(payload: CompanyBoardCreate, db: Session = Depends(get_db)) -> CompanyBoard:
    board = CompanyBoard(**payload.model_dump())
    db.add(board)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="company_board_exists") from None
    db.refresh(board)
    _log("created", board)
    return board


@router.patch("/{board_id}", response_model=CompanyBoardRead)
def update_company_board(board_id: int, payload: CompanyBoardUpdate, db: Session = Depends(get_db)) -> CompanyBoard:
    board = _get(db, board_id)
    changes = payload.model_dump(exclude_unset=True)
    if changes.get("enabled") is True and board.review_status != "approved":
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="board_pending_review")
    for key, value in changes.items():
        setattr(board, key, value)
    if changes.get("enabled") is True:
        board.consecutive_failures = 0
    db.commit()
    db.refresh(board)
    _log("updated", board)
    return board


@router.delete("/{board_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_company_board(board_id: int, db: Session = Depends(get_db)) -> None:
    board = _get(db, board_id)
    _log("deleted", board)
    db.delete(board)
    db.commit()


@router.post("/{board_id}/verify", response_model=CompanyBoardRead)
def verify_company_board(board_id: int, db: Session = Depends(get_db)) -> CompanyBoard:
    board = verify_board(db, _get(db, board_id))
    _log("verified", board)
    return board
