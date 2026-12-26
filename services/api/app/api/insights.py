from __future__ import annotations

from collections.abc import Callable
from typing import Annotated, Any, Literal

from fastapi import APIRouter, Depends, Query, Response
from pydantic import AfterValidator
from sqlalchemy.orm import Session

from app.core.apm import set_transaction_name
from app.core.rate_limit import public_rate_limit
from app.db.session import get_db
from app.schemas.insights import (
    InsightJobList,
    InsightsOverview,
    SalaryResponse,
    TopCompaniesResponse,
    TrendResponse,
)
from app.services import insights, insights_cache
from app.services.apm_observability import capture_observed_span
from app.services.classifier import SKILL_CATALOG
from app.services.regions import COUNTRY_TO_REGION

router = APIRouter(prefix="/insights", tags=["insights"], dependencies=[Depends(public_rate_limit)])

CACHE_CONTROL = "public, max-age=60, s-maxage=300"


def _country(value: str | None) -> str | None:
    if value is None:
        return None
    code = value.upper()
    if code not in COUNTRY_TO_REGION:
        raise ValueError("unknown country")
    return code


def _window(value: int) -> int:
    if value not in (30, 60, 90):
        raise ValueError("window_days must be 30, 60 or 90")
    return value


def _role(value: str | None) -> str | None:
    if value is not None and value not in insights.ROLE_FAMILIES:
        raise ValueError("unknown role")
    return value


def _skill(value: str | None) -> str | None:
    if value is not None and value not in SKILL_CATALOG:
        raise ValueError("unknown skill")
    return value


Region = Annotated[Literal["uk", "eu", "all"], Query(description="uk, eu or all")]
Country = Annotated[str | None, AfterValidator(_country), Query(max_length=2, description="ISO-2 code of a supported country")]
WindowDays = Annotated[int, AfterValidator(_window), Query(description="30, 60 or 90")]
Limit = Annotated[int, Query(ge=1, le=25)]
Role = Annotated[str | None, AfterValidator(_role), Query(max_length=50)]
Skill = Annotated[str | None, AfterValidator(_skill), Query(max_length=50)]
GroupBy = Annotated[Literal["role", "skill", "country"], Query()]
EmploymentType = Annotated[Literal["permanent", "contract", "freelance", "part_time", "internship", "any"], Query()]


def _serve(response: Response, name: str, endpoint: str, params: dict[str, Any], compute: Callable[[], dict[str, Any]]) -> dict[str, Any]:
    set_transaction_name(f"skillradar.insights.{name}")
    response.headers["Cache-Control"] = CACHE_CONTROL
    with capture_observed_span(f"insights.{name}", "skillradar.insights", {"insights.endpoint": endpoint}):
        return insights_cache.get_or_compute(endpoint, params, compute)


@router.get("/overview", response_model=InsightsOverview)
def get_overview(response: Response, db: Annotated[Session, Depends(get_db)], region: Region = "all", country: Country = None) -> dict[str, Any]:
    return _serve(response, "overview", "overview", {"region": region, "country": country}, lambda: insights.overview(db, region, country))


@router.get("/trends/skills", response_model=TrendResponse)
def get_skill_trends(
    response: Response, db: Annotated[Session, Depends(get_db)], region: Region = "all", country: Country = None, window_days: WindowDays = 30, limit: Limit = 10
) -> dict[str, Any]:
    params = {"region": region, "country": country, "window_days": window_days, "limit": limit}
    return _serve(response, "trends.skills", "trends-skills", params, lambda: insights.skill_trends(db, region, country, window_days, limit))


@router.get("/trends/roles", response_model=TrendResponse)
def get_role_trends(
    response: Response, db: Annotated[Session, Depends(get_db)], region: Region = "all", country: Country = None, window_days: WindowDays = 30, limit: Limit = 10
) -> dict[str, Any]:
    params = {"region": region, "country": country, "window_days": window_days, "limit": limit}
    return _serve(response, "trends.roles", "trends-roles", params, lambda: insights.role_trends(db, region, country, window_days, limit))


@router.get("/hot-jobs", response_model=InsightJobList)
def get_hot_jobs(response: Response, db: Annotated[Session, Depends(get_db)], region: Region = "all", country: Country = None, limit: Limit = 10) -> dict[str, Any]:
    params = {"region": region, "country": country, "limit": limit}
    return _serve(response, "hot_jobs", "hot-jobs", params, lambda: insights.hot_jobs(db, region, country, limit))


@router.get("/salaries", response_model=SalaryResponse)
def get_salaries(
    response: Response,
    db: Annotated[Session, Depends(get_db)],
    group_by: GroupBy = "role",
    region: Region = "all",
    country: Country = None,
    role: Role = None,
    skill: Skill = None,
    employment_type: EmploymentType = "permanent",
    limit: Limit = 10,
) -> dict[str, Any]:
    params = {"group_by": group_by, "region": region, "country": country, "role": role, "skill": skill, "employment_type": employment_type, "limit": limit}
    return _serve(
        response, "salaries", "salaries", params, lambda: insights.salary_stats(db, group_by, region, country, role, skill, employment_type, limit)
    )


@router.get("/top-companies", response_model=TopCompaniesResponse)
def get_top_companies(response: Response, db: Annotated[Session, Depends(get_db)], region: Region = "all", country: Country = None, limit: Limit = 10) -> dict[str, Any]:
    params = {"region": region, "country": country, "limit": limit}
    return _serve(response, "top_companies", "top-companies", params, lambda: insights.top_companies(db, region, country, limit))


@router.get("/remote-jobs", response_model=InsightJobList)
def get_remote_jobs(response: Response, db: Annotated[Session, Depends(get_db)], region: Region = "all", country: Country = None, limit: Limit = 10) -> dict[str, Any]:
    params = {"region": region, "country": country, "limit": limit}
    return _serve(response, "remote_jobs", "remote-jobs", params, lambda: insights.remote_jobs(db, region, country, limit))


@router.get("/contract-jobs", response_model=InsightJobList)
def get_contract_jobs(response: Response, db: Annotated[Session, Depends(get_db)], region: Region = "all", country: Country = None, limit: Limit = 10) -> dict[str, Any]:
    params = {"region": region, "country": country, "limit": limit}
    return _serve(response, "contract_jobs", "contract-jobs", params, lambda: insights.contract_jobs(db, region, country, limit))
