from __future__ import annotations

from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, Field, field_validator

from app.schemas.entities import CompanyRead
from app.services.pii import contains_pii

Relationship = Literal["employed", "former", "interviewed"]
Rating = Field(ge=1, le=5)
ReportReason = Literal["personal_info", "abusive", "spam", "false", "other"]


class CountItem(BaseModel):
    name: str
    count: int


class CityItem(BaseModel):
    city: str
    country_code: str | None = None
    count: int


class SalarySummary(BaseModel):
    currency: str
    sample_size: int
    min: float | None = None
    median: float | None = None
    max: float | None = None


class ReviewSummary(BaseModel):
    """Aggregate only when the visible count reaches review_min_count; otherwise only count and thin=true."""

    count: int
    thin: bool
    overall: float | None = None
    ratings: dict[str, float] | None = None
    interview_count: int | None = None
    interview_rating: float | None = None
    relationships: dict[str, int] | None = None


class CompanyListItem(CompanyRead):
    origin: str
    open_jobs: int
    remote_share: float
    role_mix: list[CountItem]
    top_skills: list[CountItem]
    cities: list[CityItem]
    countries: list[str]
    salary: SalarySummary | None = None
    reviews: ReviewSummary | None = None


class GraphCompany(BaseModel):
    id: int
    name: str
    logo_url: str | None = None
    open_jobs: int
    remote_share: float
    top_skills: list[str]


class GraphSkill(BaseModel):
    name: str
    companies: int


class GraphEdgeItem(BaseModel):
    company_id: int
    skill: str
    jobs: int


class GraphCityCompany(BaseModel):
    id: int
    name: str
    logo_url: str | None = None
    open_jobs: int


class GraphCity(BaseModel):
    city: str
    country_code: str
    lat: float
    lon: float
    open_jobs: int
    company_count: int = 0
    companies: list[GraphCityCompany]


class CompanyGraph(BaseModel):
    companies: list[GraphCompany]
    skills: list[GraphSkill]
    edges: list[GraphEdgeItem]
    cities: list[GraphCity]
    unmapped_jobs: int
    capped: bool


class BenefitItem(BaseModel):
    key: str
    label: str
    jobs: int
    share: float
    evidence: str


class TrendPoint(BaseModel):
    week_start: str
    new_jobs: int


class CompanyProfile(CompanyRead):
    origin: str
    open_jobs: int
    roles: list[CountItem]
    top_skills: list[CountItem]
    locations: list[CityItem]
    work_mode_share: dict[str, float]
    employment_mix: dict[str, int]
    salary: list[SalarySummary]
    hiring_trend: list[TrendPoint]
    benefits: list[BenefitItem]
    facts: dict[str, Any]
    reviews: ReviewSummary


class RecommendedCompany(BaseModel):
    id: int
    name: str
    open_jobs: int
    fit_score: float = Field(ge=0, le=100)
    score: float
    benefits_count: int
    review_data: Literal["ok", "thin", "none"]
    review_rating: float | None = None
    reasons: list[str]


class RecommendedCompanies(BaseModel):
    items: list[RecommendedCompany]
    needs_resume: bool


def _clean_text(value: str | None) -> str | None:
    if value is None:
        return None
    value = value.strip()
    if not value:
        return None
    if contains_pii(value):
        raise ValueError("Remove emails, phone numbers, links and @handles from review text")
    return value


class ReviewCreate(BaseModel):
    relationship: Relationship
    rating_culture: int = Rating
    rating_work_life: int = Rating
    rating_pay_benefits: int = Rating
    rating_management: int = Rating
    rating_growth: int = Rating
    interview_rating: int | None = Field(default=None, ge=1, le=5)
    pros: str | None = Field(default=None, max_length=1000)
    cons: str | None = Field(default=None, max_length=1000)
    interview_notes: str | None = Field(default=None, max_length=1000)

    @field_validator("pros", "cons", "interview_notes")
    @classmethod
    def _no_contact_details(cls, value: str | None) -> str | None:
        return _clean_text(value)


class ReviewItem(BaseModel):
    """A public review. It carries no user id, email or timestamp finer than the year. The id lets readers report it."""

    id: int
    relationship: Relationship
    year: int
    rating_culture: int
    rating_work_life: int
    rating_pay_benefits: int
    rating_management: int
    rating_growth: int
    interview_rating: int | None = None
    pros: str | None = None
    cons: str | None = None
    interview_notes: str | None = None


class CompanyReviews(BaseModel):
    summary: ReviewSummary
    items: list[ReviewItem]


class MyReview(ReviewItem):
    status: str
    created_at: datetime


class ReviewReportCreate(BaseModel):
    reason: ReportReason


class ReviewReportResult(BaseModel):
    reported: bool = True


class ModerationReview(ReviewItem):
    company_id: int
    status: str
    report_count: int
