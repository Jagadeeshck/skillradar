from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.auth import AuthClaims, get_claims
from app.core.config import settings
from app.db.session import get_db
from app.models import User
from app.schemas import UserCreate, UserRead

router = APIRouter(tags=["users"])


@router.get("/me", response_model=UserRead)
def read_me(claims: AuthClaims = Depends(get_claims), db: Session = Depends(get_db)) -> User:
    user = db.get(User, claims.sub)
    if user is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="not_registered")
    return user


@router.post("/me", response_model=UserRead, status_code=status.HTTP_201_CREATED)
def register_me(payload: UserCreate, claims: AuthClaims = Depends(get_claims), db: Session = Depends(get_db)) -> User:
    if db.get(User, claims.sub) is not None:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="already_registered")
    if payload.role == "recruiter" and not settings.allow_recruiter_self_signup:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="recruiter_signup_disabled")
    user = User(id=claims.sub, email=claims.email, role=payload.role, display_name=payload.display_name)
    db.add(user)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="already_registered") from None
    db.refresh(user)
    return user
