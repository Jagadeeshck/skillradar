from datetime import date, datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, computed_field
from app.services.job_origin import data_origin as _data_origin
from app.services.job_origin import source_attribution as _source_attribution


class CompanyBase(BaseModel):
    name: str
    website: str | None = None
    career_url: str | None = None
    industry: str | None = None
    hq_country: str | None = None
    company_size: str | None = None
    revenue_rank: int | None = None


class CompanyCreate(CompanyBase):
    pass


class CompanyRead(CompanyBase):
    id: int
    logo_url: str | None = None
    created_at: datetime
    updated_at: datetime

    model_config = ConfigDict(from_attributes=True)


class SkillBase(BaseModel):
    name: str
    category: str | None = None


class SkillCreate(SkillBase):
    pass


class SkillRead(SkillBase):
    id: int

    model_config = ConfigDict(from_attributes=True)


class JobSkillBase(BaseModel):
    job_id: int
    skill_id: int
    confidence: float = Field(default=0.0, ge=0.0, le=1.0)
    evidence_text: str | None = None
    is_required: bool = False
    is_core: bool = False


class JobSkillRead(JobSkillBase):
    id: int
    skill: SkillRead

    model_config = ConfigDict(from_attributes=True)


class JobBase(BaseModel):
    company_id: int | None = None
    source: str = "manual"
    external_job_id: str | None = None
    title: str
    description: str
    city: str | None = None
    country: str | None = None
    remote_policy: str | None = None
    seniority: str | None = None
    employment_type: str | None = None
    salary_min: float | None = None
    salary_max: float | None = None
    currency: str | None = None
    posted_date: date | None = None
    closed_date: date | None = None
    status: str = "open"
    apply_url: str | None = None
    first_seen_at: datetime | None = None
    last_seen_at: datetime | None = None
    content_hash: str | None = None
    role_family: str | None = None
    skillradar_score: int = Field(default=0, ge=0, le=100)


class JobCreate(JobBase):
    company_name: str | None = None


class JobRead(JobBase):
    id: int
    created_at: datetime
    updated_at: datetime
    company: CompanyRead | None = None
    skills: list[JobSkillRead] = Field(default_factory=list)
    country_code: str | None = None
    region: str | None = None
    work_mode: str | None = None
    salary_min_annual: float | None = None
    salary_max_annual: float | None = None
    salary_period: str | None = None
    salary_source: str | None = None
    closed_at: datetime | None = None
    closed_reason: str | None = None

    model_config = ConfigDict(from_attributes=True)

    @computed_field  # type: ignore[prop-decorator]
    @property
    def data_origin(self) -> str:
        return _data_origin(self.source)

    @computed_field  # type: ignore[prop-decorator]
    @property
    def source_attribution(self) -> dict[str, str] | None:
        return _source_attribution(self.source)


class JobClassificationResponse(BaseModel):
    job: JobRead
    message: str = "Job classified successfully."


class JobCountResponse(BaseModel):
    total_jobs: int
    open_jobs: int


class DashboardStats(BaseModel):
    total_jobs: int
    open_jobs: int
    core_tech_roles: int
    remote_jobs: int
    top_hiring_companies: list[dict[str, int | str]]
    jobs_by_role_family: list[dict[str, int | str]]


class ResumeProfileBase(BaseModel):
    original_filename: str | None = None
    extracted_text: str | None = None
    summary: str | None = None
    seniority: str | None = None
    target_roles: list[str] = Field(default_factory=list)
    extracted_skills: list[str] = Field(default_factory=list)
    years_experience: float | None = None
    education: list[str] = Field(default_factory=list)
    titles: list[str] = Field(default_factory=list)
    parser: str | None = None


class ResumeProfileRead(ResumeProfileBase):
    id: int
    created_at: datetime

    model_config = ConfigDict(from_attributes=True)


class JobRecommendationBase(BaseModel):
    resume_profile_id: int
    job_id: int
    match_score: float = Field(default=0.0, ge=0.0, le=1.0)
    match_summary: str | None = None
    missing_skills: list[str] = Field(default_factory=list)
    recommended_actions: list[str] = Field(default_factory=list)


class JobRecommendationRead(JobRecommendationBase):
    id: int
    created_at: datetime
    job: JobRead | None = None

    model_config = ConfigDict(from_attributes=True)


class IngestionRunBase(BaseModel):
    source: str
    status: str = "pending"
    started_at: datetime | None = None
    completed_at: datetime | None = None
    jobs_found: int = 0
    jobs_created: int = 0
    jobs_updated: int = 0
    error_message: str | None = None
    mode: str | None = None
    compliance_status: str | None = None


class IngestionRunCreate(BaseModel):
    source: str = Field(min_length=1, max_length=100)
    config: dict[str, Any] = Field(default_factory=dict)


class IngestionRunRead(IngestionRunBase):
    id: int

    model_config = ConfigDict(from_attributes=True)


class ResumeAnalyseResponse(BaseModel):
    profile: ResumeProfileRead
    summary: str
    extracted_skills: list[str]
    seniority: str | None = None
    target_roles: list[str] = Field(default_factory=list)
    titles: list[str] = Field(default_factory=list)
    years_experience: float | None = None
    education: list[str] = Field(default_factory=list)
    parser: str | None = None
    message: str = "Resume analysed and stored locally."


class JobRecommendationRequest(BaseModel):
    resume_profile_id: int
    limit: int = Field(default=10, ge=1, le=100)


class JobRecommendationResponse(BaseModel):
    recommendations: list[JobRecommendationRead] = Field(default_factory=list)
    message: str = "Job recommendations ranked by resume match score."

class JobSourceBase(BaseModel):
    name: str = Field(min_length=1, max_length=255)
    provider: str = Field(min_length=1, max_length=100)
    mode: str = Field(min_length=1, max_length=100)
    base_url: str | None = None
    country_scope: str | None = None
    global_scope: bool = False
    enabled: bool = False
    compliance_status: str = "needs_review"
    notes: str | None = None
    last_run_at: datetime | None = None
    last_success_at: datetime | None = None
    last_failure_at: datetime | None = None


class JobSourceCreate(JobSourceBase):
    pass


class JobSourceRead(JobSourceBase):
    id: int
    created_at: datetime
    updated_at: datetime

    model_config = ConfigDict(from_attributes=True)
UserRole = Literal["job_seeker", "recruiter", "admin"]
SignupRole = Literal["job_seeker", "recruiter"]
class UserCreate(BaseModel):
    role: SignupRole
    display_name: str | None = Field(default=None, max_length=255)
class RoleUpdate(BaseModel):
    role: UserRole
class UserRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: str
    email: str | None = None
    role: UserRole
    display_name: str | None = None
    created_at: datetime
