from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field

from app.schemas.entities import JobRead

SearchMode = Literal["hybrid", "keyword"]
MatchType = Literal["both", "keyword", "semantic"]


SalaryStatus = Literal["stated", "not_stated"]
class JobLocation(BaseModel):
    """One posting of a grouped job. job_id is that posting's own id, so apply, save and detail calls work per location."""
    job_id: int
    city: str | None = None
    country_code: str | None = None
    work_mode: str | None = None
    apply_url: str | None = None
class ParsedFilters(BaseModel):
    country_code: str | None = None
    city: str | None = None
    work_mode: str | None = None
    employment_type: str | None = None
    min_salary: float | None = None
    role_family: str | None = None
    skills: list[str] = Field(default_factory=list)
    require_salary: bool = False


class JobSearchHit(BaseModel):
    job: JobRead
    rank: int
    match_type: MatchType
    matched_filters: list[str] = Field(default_factory=list)
    salary_status: SalaryStatus
    locations: list[JobLocation] = Field(default_factory=list)


class JobSearchResponse(BaseModel):
    mode: SearchMode
    reason: str | None = None
    semantic_text: str
    parsed_filters: ParsedFilters
    relaxed: list[str] = Field(default_factory=list, description="Hard filters dropped because too few jobs matched: work_mode, city, employment_type")
    relaxation_note: str | None = None
    include_demo: bool = False
    items: list[JobSearchHit]


class JobFitItem(BaseModel):
    job: JobRead
    fit: float = Field(ge=0, le=1)
    why: list[str]
    missing: list[str]
    is_adjacent: bool
    adjacent_to: str | None = None
    match_type: MatchType
    salary_status: SalaryStatus
    locations: list[JobLocation] = Field(default_factory=list)


class JobFitResponse(BaseModel):
    mode: SearchMode
    reason: str | None = None
    needs_resume: bool
    include_demo: bool = False
    items: list[JobFitItem]
