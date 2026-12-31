from __future__ import annotations
from datetime import datetime
from typing import Literal
from pydantic import BaseModel, Field
from app.schemas.entities import JobRead
from app.schemas.job_search import JobLocation
class ProfileAccount(BaseModel):
    display_name: str | None = None
    email: str | None = None
    role: str
    joined: datetime
class ProfileResume(BaseModel):
    seniority: str | None = None
    years_experience: float | None = None
    titles: list[str]
    education: list[str]
    strong_skills: list[str]
    partial_skills: list[str]
    domains: list[str]
    certifications: list[str]
    gaps: list[str]
    ats_score: int | None = None
    resume_score: int | None = None
    last_analysed: datetime | None = None
class CareerSnapshot(BaseModel):
    summary: str
    strengths: list[str]
class ProfileJob(BaseModel):
    job: JobRead
    fit: float = Field(ge=0, le=1)
    why: list[str]
    missing: list[str]
    locations: list[JobLocation] = Field(default_factory=list)
class SkillResource(BaseModel):
    title: str
    url: str
    provider: str
    type: str
    is_free: bool
    est_hours: int | None = None
class SkillToBuild(BaseModel):
    skill: str
    jobs_asking: int
    basis: Literal["fit_pool", "target_roles"] = "fit_pool"
    resources: list[SkillResource]
class StudyPlanLink(BaseModel):
    id: int
    title: str
class CareerPath(BaseModel):
    name: str
    example_roles: list[str]
    open_jobs: int
    share: float
    is_current: bool
class SalaryView(BaseModel):
    status: Literal["ok", "insufficient_data", "no_target_role"] = "ok"
    reason: str | None = None
    scope: Literal["country", "all_countries", "all"] | None = None
    employment_type: str | None = None
    role_family: str | None = None
    country: str | None = None
    currency: str | None = None
    market_median: float | None = None
    market_p25: float | None = None
    market_p75: float | None = None
    sample_size: int = 0
    your_floor: int | None = None
    your_currency: str | None = None
class ProfileChecklistItem(BaseModel):
    id: str
    label: str
    done: bool
    href: str
class NextAction(BaseModel):
    id: str
    label: str
    href: str
class AgentSummary(BaseModel):
    configured: bool
    enabled: bool = False
    paused: bool = False
    titles: list[str] = Field(default_factory=list)
    countries: list[str] = Field(default_factory=list)
    work_modes: list[str] = Field(default_factory=list)
    salary_floor: int | None = None
    currency: str | None = None
    shortlist_size: int | None = None
class ApplicationActivity(BaseModel):
    total: int
    by_status: dict[str, int]
    last_30_days: int
    applied_last_30_days: int
class ProfileLink(BaseModel):
    label: str
    href: str
class ProfileOverview(BaseModel):
    account: ProfileAccount
    onboarding: bool
    resume: ProfileResume | None = None
    snapshot: CareerSnapshot | None = None
    fit_mode: Literal["hybrid", "keyword"] | None = None
    recommended_jobs: list[ProfileJob]
    skills_to_build: list[SkillToBuild]
    study_plan: StudyPlanLink | None = None
    career_paths: list[CareerPath]
    salary: SalaryView | None = None
    completeness: int = Field(ge=0, le=100)
    checklist: list[ProfileChecklistItem]
    next_actions: list[NextAction]
    agent: AgentSummary
    applications: ApplicationActivity
    links: list[ProfileLink]
    generated_at: datetime
