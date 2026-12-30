from __future__ import annotations

from typing import Annotated, Literal

from fastapi import APIRouter, Depends, HTTPException, Query, Response, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session

from app.core.apm import set_transaction_name
from app.core.auth import get_claims, get_current_user, require_role
from app.core.rate_limit import public_rate_limit
from app.db.session import get_db
from app.models import Company, CompanyLogo, User
from app.schemas.companies import CompanyGraph, CompanyListItem, CompanyProfile, RecommendedCompanies
from app.services import company_profiles

router = APIRouter(tags=["companies"])
_optional_bearer = HTTPBearer(auto_error=False)
_public = [Depends(public_rate_limit)]
_WORK_MODES = Literal["remote", "hybrid", "onsite", "unknown"]


class Filters:
    def __init__(
        self,
        q: Annotated[str | None, Query(max_length=100)] = None,
        country: Annotated[str | None, Query(min_length=2, max_length=2)] = None,
        work_mode: _WORK_MODES | None = None,
        role_family: Annotated[str | None, Query(max_length=150)] = None,
        skill: Annotated[str | None, Query(max_length=100)] = None,
        min_salary: Annotated[float | None, Query(ge=0)] = None,
        origin: Literal["live", "all"] = "live",
    ) -> None:
        self.values = {"q": q, "country": country, "work_mode": work_mode, "role_family": role_family, "skill": skill, "min_salary": min_salary, "origin": origin}


def _filters(
    filters: Annotated[Filters, Depends()],
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(_optional_bearer)],
    db: Annotated[Session, Depends(get_db)],
) -> dict:
    """origin=all (demo and mock companies included) needs an admin token; everything else stays public."""
    if filters.values["origin"] == "all":
        user = get_current_user(get_claims(credentials), db)
        if user.role != "admin":
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="insufficient_role")
    return filters.values


@router.get("/companies", response_model=list[CompanyListItem], dependencies=_public)
def list_companies(
    response: Response,
    filters: Annotated[dict, Depends(_filters)],
    db: Annotated[Session, Depends(get_db)],
    sort: Literal["open_jobs", "name", "remote_share"] = "open_jobs",
    limit: Annotated[int, Query(ge=1, le=100)] = 50,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> list[dict]:
    set_transaction_name("skillradar.companies.list")
    items, total = company_profiles.list_companies(db, sort=sort, limit=limit, offset=offset, **filters)
    response.headers["X-Total-Count"] = str(total)
    return items


# The fixed paths below must stay above /companies/{company_id} in routes.py (this router is included first).
@router.get("/companies/graph", response_model=CompanyGraph, dependencies=_public)
def companies_graph(filters: Annotated[dict, Depends(_filters)], db: Annotated[Session, Depends(get_db)]) -> dict:
    set_transaction_name("skillradar.companies.graph")
    return company_profiles.company_graph(db, **filters)


@router.get("/companies/recommended", response_model=RecommendedCompanies)
def recommended_companies(
    db: Annotated[Session, Depends(get_db)],
    user: Annotated[User, Depends(require_role("job_seeker"))],
    limit: Annotated[int, Query(ge=1, le=20)] = 10,
) -> dict:
    set_transaction_name("skillradar.companies.recommended")
    return company_profiles.recommended_companies(db, user, limit)


@router.get("/companies/{company_id}/profile", response_model=CompanyProfile, dependencies=_public)
def company_profile(company_id: int, db: Annotated[Session, Depends(get_db)]) -> dict:
    set_transaction_name("skillradar.companies.profile")
    company = db.get(Company, company_id)
    if company is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Company not found")
    return company_profiles.company_profile(db, company)


@router.get("/companies/{company_id}/logo", dependencies=_public, responses={200: {"content": {"image/png": {}}}, 404: {"description": "No logo cached"}})
def company_logo(company_id: int, db: Annotated[Session, Depends(get_db)]) -> Response:
    """The cached PNG logo, fetched from the company's own website. Served from our storage, never hotlinked."""
    logo = db.get(CompanyLogo, company_id)
    if logo is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Logo not found")
    return Response(
        content=logo.data,
        media_type=logo.content_type,
        headers={"Cache-Control": "public, max-age=86400", "X-Content-Type-Options": "nosniff", "Content-Security-Policy": "default-src 'none'"},
    )
