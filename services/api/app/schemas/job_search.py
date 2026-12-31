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
    why: list[str] = Field(description="Facts from your work history that support the fit")
    why_not: list[str] = Field(default_factory=list, description="Facts that lower the fit: missing must-haves, level gap, different role family")
    components: dict[str, float] = Field(default_factory=dict, description="Score parts on 0..1: family, must_have, seniority, depth, domain, preferences")
    level: Literal["strong", "good", "stretch"] = "good"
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
    strong_count: int = Field(default=0, description="Jobs returned with a fit of 70% or more")
    message: str | None = Field(default=None, description="Shown when fewer than five jobs fit well; the list is never padded")
    reranked: bool = Field(default=False, description="True when the local reranker adjusted the order of the top results")
    items: list[JobFitItem]
