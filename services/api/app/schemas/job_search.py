from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field

from app.schemas.entities import JobRead

SearchMode = Literal["hybrid", "keyword"]
MatchType = Literal["both", "keyword", "semantic"]


class ParsedFilters(BaseModel):
    country_code: str | None = None
    city: str | None = None
    work_mode: str | None = None
    employment_type: str | None = None
    min_salary: float | None = None
    role_family: str | None = None
    skills: list[str] = Field(default_factory=list)


class JobSearchHit(BaseModel):
    job: JobRead
    rank: int
    match_type: MatchType
    matched_filters: list[str] = Field(default_factory=list)


class JobSearchResponse(BaseModel):
    mode: SearchMode
    reason: str | None = None
    semantic_text: str
    parsed_filters: ParsedFilters
    items: list[JobSearchHit]


class JobFitItem(BaseModel):
    job: JobRead
    fit: float = Field(ge=0, le=1)
    why: list[str]
    missing: list[str]
    is_adjacent: bool
    adjacent_to: str | None = None
    match_type: MatchType


class JobFitResponse(BaseModel):
    mode: SearchMode
    reason: str | None = None
    needs_resume: bool
    items: list[JobFitItem]
