from __future__ import annotations

from enum import StrEnum
from typing import Any

from pydantic import BaseModel, Field, model_validator


class BooleanOperator(StrEnum):
    and_ = "and"
    or_ = "or"


class TextMatchMode(StrEnum):
    exact = "exact"
    phrase = "phrase"
    prefix = "prefix"
    fuzzy = "fuzzy"


class SelectionFilter(BaseModel):
    include: list[str] = Field(default_factory=list, max_length=100)
    exclude: list[str] = Field(default_factory=list, max_length=100)
    operator: BooleanOperator = BooleanOperator.or_
    match_mode: TextMatchMode = TextMatchMode.exact


class NumericRangeFilter(BaseModel):
    minimum: float | None = None
    maximum: float | None = None

    @model_validator(mode="after")
    def validate_bounds(self) -> "NumericRangeFilter":
        if self.minimum is not None and self.maximum is not None and self.minimum > self.maximum:
            raise ValueError("minimum cannot be greater than maximum")
        return self


class GeoRadiusFilter(BaseModel):
    latitude: float = Field(ge=-90, le=90)
    longitude: float = Field(ge=-180, le=180)
    radius_miles: float = Field(default=25, ge=1, le=100)


class CandidateSearchRequest(BaseModel):
    query: str | None = Field(default=None, max_length=500)

    current_companies: SelectionFilter = Field(default_factory=SelectionFilter)
    previous_companies: SelectionFilter = Field(default_factory=SelectionFilter)
    current_titles: SelectionFilter = Field(default_factory=SelectionFilter)
    previous_titles: SelectionFilter = Field(default_factory=SelectionFilter)
    skills: SelectionFilter = Field(default_factory=SelectionFilter)
    countries: SelectionFilter = Field(default_factory=SelectionFilter)
    states: SelectionFilter = Field(default_factory=SelectionFilter)
    cities: SelectionFilter = Field(default_factory=SelectionFilter)
    schools: SelectionFilter = Field(default_factory=SelectionFilter)
    degrees: SelectionFilter = Field(default_factory=SelectionFilter)
    industries: SelectionFilter = Field(default_factory=SelectionFilter)
    certifications: SelectionFilter = Field(default_factory=SelectionFilter)
    security_clearances: SelectionFilter = Field(default_factory=SelectionFilter)
    employment_types: SelectionFilter = Field(default_factory=SelectionFilter)
    languages: SelectionFilter = Field(default_factory=SelectionFilter)
    work_authorizations: SelectionFilter = Field(default_factory=SelectionFilter)
    work_modes: SelectionFilter = Field(default_factory=SelectionFilter)
    seniority: SelectionFilter = Field(default_factory=SelectionFilter)
    management_levels: SelectionFilter = Field(default_factory=SelectionFilter)

    total_years_experience: NumericRangeFilter | None = None
    years_at_current_company: NumericRangeFilter | None = None
    years_in_industry: NumericRangeFilter | None = None
    years_in_current_role: NumericRangeFilter | None = None
    geo_radius: GeoRadiusFilter | None = None

    semantic_query_vector: list[float] | None = Field(default=None, min_length=1024, max_length=1024)
    lexical_weight: float = Field(default=1.0, ge=0, le=10)
    semantic_weight: float = Field(default=0.35, ge=0, le=10)

    page_size: int = Field(default=25, ge=1, le=100)
    search_after: list[Any] | None = Field(default=None, min_length=3, max_length=3)
    include_facets: bool = True
    facet_size: int = Field(default=20, ge=1, le=100)
    exact_total: bool = False
    timeout_ms: int = Field(default=1200, ge=100, le=5000)


class FacetBucket(BaseModel):
    key: str
    count: int


class CandidateSearchHit(BaseModel):
    candidate_id: str
    score: float | None = None
    display_name: str | None = None
    headline: str | None = None
    summary: str | None = None
    current_title: str | None = None
    current_company: str | None = None
    city: str | None = None
    state: str | None = None
    country: str | None = None
    total_years_experience: float | None = None
    skills: list[str] = Field(default_factory=list)
    highlights: dict[str, list[str]] = Field(default_factory=dict)
    sort: list[Any] = Field(default_factory=list)


class CandidateSearchResponse(BaseModel):
    took_ms: int
    facet_took_ms: int | None = None
    timed_out: bool
    total: int
    total_relation: str
    hits: list[CandidateSearchHit] = Field(default_factory=list)
    facets: dict[str, list[FacetBucket]] = Field(default_factory=dict)
    next_search_after: list[Any] | None = None
