from datetime import date, datetime, time
from enum import StrEnum
from typing import Any

from sqlalchemy import Boolean, CheckConstraint, Date, DateTime, Float, ForeignKey, Index, Integer, LargeBinary, Numeric, SmallInteger, String, Text, Time, UniqueConstraint, func, text
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base


class SourceProvider(StrEnum):
    greenhouse = "greenhouse"
    lever = "lever"
    ashby = "ashby"
    smartrecruiters = "smartrecruiters"
    workable = "workable"
    adzuna = "adzuna"
    company_career = "company_career"
    csv_import = "csv_import"
    json_import = "json_import"
    mock_linkedin = "mock_linkedin"
    mock_indeed = "mock_indeed"
    global_banks_watchlist = "global_banks_watchlist"


class SourceComplianceStatus(StrEnum):
    approved = "approved"
    needs_review = "needs_review"
    blocked = "blocked"
    mock_only = "mock_only"


class TimestampMixin:
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now())


class JobSource(TimestampMixin, Base):
    __tablename__ = "job_sources"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    name: Mapped[str] = mapped_column(String(255), nullable=False, unique=True, index=True)
    provider: Mapped[str] = mapped_column(String(100), nullable=False, index=True)
    mode: Mapped[str] = mapped_column(String(100), nullable=False, index=True)
    base_url: Mapped[str | None] = mapped_column(String(800))
    country_scope: Mapped[str | None] = mapped_column(String(100))
    global_scope: Mapped[bool] = mapped_column(Boolean, default=False)
    enabled: Mapped[bool] = mapped_column(Boolean, default=False, index=True)
    compliance_status: Mapped[str] = mapped_column(String(50), nullable=False, default="needs_review", index=True)
    notes: Mapped[str | None] = mapped_column(Text)
    last_run_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    last_success_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    last_failure_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class Company(TimestampMixin, Base):
    __tablename__ = "companies"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    name: Mapped[str] = mapped_column(String(255), nullable=False, unique=True, index=True)
    website: Mapped[str | None] = mapped_column(String(500))
    career_url: Mapped[str | None] = mapped_column(String(500))
    industry: Mapped[str | None] = mapped_column(String(150))
    hq_country: Mapped[str | None] = mapped_column(String(100))
    company_size: Mapped[str | None] = mapped_column(String(100))
    revenue_rank: Mapped[int | None] = mapped_column(Integer)
    normalized_name: Mapped[str | None] = mapped_column(String(255), index=True)
    origin: Mapped[str] = mapped_column(String(20), nullable=False, default="demo", server_default="demo")
    facts: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False, default=dict, server_default=text("'{}'::jsonb"))
    # Logo cached from the company's own website (see app/services/logo_fetch.py). logo_url is our own API path.
    logo_url: Mapped[str | None] = mapped_column(String(300))
    logo_status: Mapped[str] = mapped_column(String(20), nullable=False, default="none", server_default="none")
    logo_attempts: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default="0")
    logo_attempted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    jobs: Mapped[list["Job"]] = relationship(back_populates="company")


class CompanyLogo(Base):
    """The rasterised PNG for a company logo, stored in our own database and served by the API."""

    __tablename__ = "company_logos"

    company_id: Mapped[int] = mapped_column(ForeignKey("companies.id", ondelete="CASCADE"), primary_key=True)
    content_type: Mapped[str] = mapped_column(String(50), nullable=False, default="image/png")
    data: Mapped[bytes] = mapped_column(LargeBinary, nullable=False)
    source_url: Mapped[str | None] = mapped_column(String(800))
    width: Mapped[int] = mapped_column(Integer, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, server_default=func.now())


class Job(TimestampMixin, Base):
    __tablename__ = "jobs"
    __table_args__ = (Index("ix_jobs_region_status", "region", "status"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    company_id: Mapped[int | None] = mapped_column(ForeignKey("companies.id"), index=True)
    source: Mapped[str] = mapped_column(String(100), nullable=False, default="manual")
    external_job_id: Mapped[str | None] = mapped_column(String(255), index=True)
    title: Mapped[str] = mapped_column(String(255), nullable=False, index=True)
    description: Mapped[str] = mapped_column(Text, nullable=False)
    city: Mapped[str | None] = mapped_column(String(150), index=True)
    country: Mapped[str | None] = mapped_column(String(100), index=True)
    remote_policy: Mapped[str | None] = mapped_column(String(100), index=True)
    seniority: Mapped[str | None] = mapped_column(String(100))
    employment_type: Mapped[str | None] = mapped_column(String(100))
    salary_min: Mapped[float | None] = mapped_column(Numeric(12, 2))
    salary_max: Mapped[float | None] = mapped_column(Numeric(12, 2))
    currency: Mapped[str | None] = mapped_column(String(10))
    posted_date: Mapped[date | None] = mapped_column(Date)
    closed_date: Mapped[date | None] = mapped_column(Date)
    closed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    closed_reason: Mapped[str | None] = mapped_column(String(20))
    missed_runs: Mapped[int] = mapped_column(Integer, default=0, server_default="0", nullable=False)
    board_key: Mapped[str | None] = mapped_column(String(150), index=True)
    status: Mapped[str] = mapped_column(String(50), default="open", index=True)
    apply_url: Mapped[str | None] = mapped_column(String(800))
    first_seen_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    last_seen_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    content_hash: Mapped[str | None] = mapped_column(String(128), index=True)
    role_family: Mapped[str | None] = mapped_column(String(150), index=True)
    skillradar_score: Mapped[int] = mapped_column(Integer, default=0)
    country_code: Mapped[str | None] = mapped_column(String(2), index=True)
    region: Mapped[str | None] = mapped_column(String(20), index=True)
    work_mode: Mapped[str | None] = mapped_column(String(20), index=True)
    salary_min_annual: Mapped[float | None] = mapped_column(Numeric(12, 2))
    salary_max_annual: Mapped[float | None] = mapped_column(Numeric(12, 2))
    salary_period: Mapped[str | None] = mapped_column(String(10))
    salary_source: Mapped[str | None] = mapped_column(String(10))
    dedup_key: Mapped[str | None] = mapped_column(String(64), index=True)
    duplicate_sources: Mapped[list[dict[str, Any]]] = mapped_column(JSONB, default=list)

    company: Mapped[Company | None] = relationship(back_populates="jobs")
    skills: Mapped[list["JobSkill"]] = relationship(back_populates="job")
    recommendations: Mapped[list["JobRecommendation"]] = relationship(back_populates="job")


class Skill(Base):
    __tablename__ = "skills"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    name: Mapped[str] = mapped_column(String(150), unique=True, nullable=False, index=True)
    category: Mapped[str | None] = mapped_column(String(100))

    jobs: Mapped[list["JobSkill"]] = relationship(back_populates="skill")


class JobSkill(Base):
    __tablename__ = "job_skills"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    job_id: Mapped[int] = mapped_column(ForeignKey("jobs.id"), nullable=False, index=True)
    skill_id: Mapped[int] = mapped_column(ForeignKey("skills.id"), nullable=False, index=True)
    confidence: Mapped[float] = mapped_column(Float, default=0.0)
    evidence_text: Mapped[str | None] = mapped_column(Text)
    is_required: Mapped[bool] = mapped_column(Boolean, default=False)
    is_core: Mapped[bool] = mapped_column(Boolean, default=False)

    job: Mapped[Job] = relationship(back_populates="skills")
    skill: Mapped[Skill] = relationship(back_populates="jobs")


class User(Base):
    __tablename__ = "users"
    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    email: Mapped[str | None] = mapped_column(String(320))
    role: Mapped[str] = mapped_column(String(50), nullable=False, index=True)
    display_name: Mapped[str | None] = mapped_column(String(255))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
class ResumeProfile(Base):
    __tablename__ = "resume_profiles"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    owner_user_id: Mapped[str | None] = mapped_column(ForeignKey("users.id"), index=True)
    original_filename: Mapped[str | None] = mapped_column(String(255))
    extracted_text: Mapped[str | None] = mapped_column(Text)
    summary: Mapped[str | None] = mapped_column(Text)
    seniority: Mapped[str | None] = mapped_column(String(100))
    target_roles: Mapped[list[str]] = mapped_column(JSONB, default=list)
    extracted_skills: Mapped[list[str]] = mapped_column(JSONB, default=list)
    years_experience: Mapped[float | None] = mapped_column(Float)
    education: Mapped[list[str] | None] = mapped_column(JSONB, default=list)
    titles: Mapped[list[str] | None] = mapped_column(JSONB, default=list)
    parser: Mapped[str | None] = mapped_column(String(50))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    label: Mapped[str | None] = mapped_column(String(255))
    is_primary: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False, server_default=text("false"))
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now())
    # Facts about the original file (booleans and counts only, never text). Null when the file was not inspected.
    file_checks: Mapped[dict[str, Any] | None] = mapped_column(JSONB)

    recommendations: Mapped[list["JobRecommendation"]] = relationship(back_populates="resume_profile")


class JobRecommendation(Base):
    __tablename__ = "job_recommendations"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    resume_profile_id: Mapped[int] = mapped_column(ForeignKey("resume_profiles.id"), nullable=False, index=True)
    job_id: Mapped[int] = mapped_column(ForeignKey("jobs.id"), nullable=False, index=True)
    match_score: Mapped[float] = mapped_column(Float, default=0.0)
    match_summary: Mapped[str | None] = mapped_column(Text)
    missing_skills: Mapped[list[str]] = mapped_column(JSONB, default=list)
    recommended_actions: Mapped[list[str]] = mapped_column(JSONB, default=list)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

    resume_profile: Mapped[ResumeProfile] = relationship(back_populates="recommendations")
    job: Mapped[Job] = relationship(back_populates="recommendations")


class IngestionRun(Base):
    __tablename__ = "ingestion_runs"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    source: Mapped[str] = mapped_column(String(100), nullable=False, index=True)
    status: Mapped[str] = mapped_column(String(50), nullable=False, default="pending")
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    jobs_found: Mapped[int] = mapped_column(Integer, default=0)
    jobs_created: Mapped[int] = mapped_column(Integer, default=0)
    jobs_updated: Mapped[int] = mapped_column(Integer, default=0)
    error_message: Mapped[str | None] = mapped_column(Text)
    board_key: Mapped[str | None] = mapped_column(String(150), index=True)
    jobs_closed: Mapped[int] = mapped_column(Integer, default=0, server_default="0", nullable=False)
    jobs_reopened: Mapped[int] = mapped_column(Integer, default=0, server_default="0", nullable=False)
    complete: Mapped[bool] = mapped_column(Boolean, default=True, server_default=text("true"), nullable=False)
    skipped_reason: Mapped[str | None] = mapped_column(String(60))


class IngestionBatch(Base):
    """One scheduled, catch-up or manual pass over all boards. Per-board detail lives in ingestion_runs."""
    __tablename__ = "ingestion_batches"
    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    trigger: Mapped[str] = mapped_column(String(20), nullable=False, default="scheduled")
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, server_default=func.now(), index=True)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), index=True)
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="running", index=True)
    boards_total: Mapped[int] = mapped_column(Integer, default=0, server_default="0", nullable=False)
    boards_ok: Mapped[int] = mapped_column(Integer, default=0, server_default="0", nullable=False)
    boards_failed: Mapped[int] = mapped_column(Integer, default=0, server_default="0", nullable=False)
    boards_skipped: Mapped[int] = mapped_column(Integer, default=0, server_default="0", nullable=False)
    boards_suspicious: Mapped[int] = mapped_column(Integer, default=0, server_default="0", nullable=False)
    jobs_seen: Mapped[int] = mapped_column(Integer, default=0, server_default="0", nullable=False)
    jobs_created: Mapped[int] = mapped_column(Integer, default=0, server_default="0", nullable=False)
    jobs_updated: Mapped[int] = mapped_column(Integer, default=0, server_default="0", nullable=False)
    jobs_closed: Mapped[int] = mapped_column(Integer, default=0, server_default="0", nullable=False)
    jobs_reopened: Mapped[int] = mapped_column(Integer, default=0, server_default="0", nullable=False)
    es_deleted: Mapped[int] = mapped_column(Integer, default=0, server_default="0", nullable=False)
class CompanyBoard(TimestampMixin, Base):
    """Public ATS job board that scheduled ingestion reads. Admin-editable."""

    __tablename__ = "company_boards"
    __table_args__ = (UniqueConstraint("provider", "board_id", name="uq_company_boards_provider_board"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    provider: Mapped[str] = mapped_column(String(50), nullable=False, index=True)
    board_id: Mapped[str] = mapped_column(String(100), nullable=False)
    company_name: Mapped[str] = mapped_column(String(255), nullable=False)
    region_hint: Mapped[str | None] = mapped_column(String(20))
    enabled: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    notes: Mapped[str | None] = mapped_column(Text)
    last_status: Mapped[str | None] = mapped_column(String(50))
    last_job_count: Mapped[int | None] = mapped_column(Integer)
    last_run_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    consecutive_failures: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    verified_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    last_complete_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    origin: Mapped[str] = mapped_column(String(20), default="registry", server_default="registry", nullable=False)
    review_status: Mapped[str] = mapped_column(String(20), default="approved", server_default="approved", nullable=False)


class LearningResource(TimestampMixin, Base):
    """Curated learning material for one taxonomy skill. skill_name matches SKILL_CATALOG keys."""

    __tablename__ = "learning_resources"
    __table_args__ = (UniqueConstraint("skill_name", "url", name="uq_learning_resources_skill_url"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    skill_name: Mapped[str] = mapped_column(String(150), nullable=False, index=True)
    title: Mapped[str] = mapped_column(String(300), nullable=False)
    url: Mapped[str] = mapped_column(String(800), nullable=False)
    provider: Mapped[str] = mapped_column(String(150), nullable=False)
    type: Mapped[str] = mapped_column(String(30), nullable=False)
    level: Mapped[str] = mapped_column(String(30), nullable=False)
    is_free: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    language: Mapped[str] = mapped_column(String(10), default="en", nullable=False)
    est_hours: Mapped[int | None] = mapped_column(Integer)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    link_ok: Mapped[bool | None] = mapped_column(Boolean)
    link_checked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class StudyPlan(Base):
    __tablename__ = "study_plans"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id"), nullable=False, index=True)
    title: Mapped[str] = mapped_column(String(255), nullable=False)
    inputs: Mapped[dict[str, Any]] = mapped_column(JSONB, default=dict)
    plan: Mapped[dict[str, Any]] = mapped_column(JSONB, default=dict)
    mode: Mapped[str] = mapped_column(String(10), nullable=False, default="rules")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class ResumeDocument(TimestampMixin, Base):
    """A stored CV version: the base built from a resume profile, or one tailored version per target job."""

    __tablename__ = "resume_documents"
    __table_args__ = (
        Index("uq_resume_documents_user_target_job", "user_id", "target_job_id", unique=True, postgresql_where=text("target_job_id IS NOT NULL")),
        Index("uq_resume_documents_user_profile_base", "user_id", "resume_profile_id", unique=True, postgresql_where=text("kind = 'base'")),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id"), nullable=False, index=True)
    resume_profile_id: Mapped[int] = mapped_column(ForeignKey("resume_profiles.id"), nullable=False, index=True)
    kind: Mapped[str] = mapped_column(String(10), nullable=False, default="base")
    target_job_id: Mapped[int | None] = mapped_column(ForeignKey("jobs.id", ondelete="SET NULL"))
    target_role: Mapped[str | None] = mapped_column(String(100))
    title: Mapped[str] = mapped_column(String(255), nullable=False)
    variant: Mapped[str] = mapped_column(String(10), nullable=False, default="en-GB")
    template: Mapped[str] = mapped_column(String(30), nullable=False, default="ats-classic")
    content: Mapped[dict[str, Any]] = mapped_column(JSONB, default=dict)


class RewriteSuggestion(Base):
    __tablename__ = "rewrite_suggestions"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id"), nullable=False, index=True)
    document_id: Mapped[int] = mapped_column(ForeignKey("resume_documents.id", ondelete="CASCADE"), nullable=False, index=True)
    path: Mapped[str] = mapped_column(String(100), nullable=False)
    section: Mapped[str] = mapped_column(String(30), nullable=False)
    before: Mapped[str] = mapped_column(Text, nullable=False, default="")
    after: Mapped[str] = mapped_column(Text, nullable=False, default="")
    reason: Mapped[str] = mapped_column(Text, nullable=False, default="")
    status: Mapped[str] = mapped_column(String(10), nullable=False, default="pending")
    guardrail: Mapped[dict[str, Any]] = mapped_column(JSONB, default=dict)
    mode: Mapped[str] = mapped_column(String(10), nullable=False, default="rules")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class JobApplication(TimestampMixin, Base):
    """Application tracker. Rows with status 'saved' are the user's saved jobs."""

    __tablename__ = "job_applications"
    __table_args__ = (UniqueConstraint("user_id", "job_id", name="uq_job_applications_user_job"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id"), nullable=False, index=True)
    job_id: Mapped[int] = mapped_column(ForeignKey("jobs.id"), nullable=False, index=True)
    status: Mapped[str] = mapped_column(String(30), nullable=False, default="saved", index=True)
    notes: Mapped[str | None] = mapped_column(Text)
    applied_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    status_updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

    job: Mapped[Job] = relationship()
    events: Mapped[list["ApplicationEvent"]] = relationship(
        back_populates="application",
        cascade="all, delete-orphan",
        order_by="ApplicationEvent.id",
    )


class ApplicationEvent(Base):
    __tablename__ = "application_events"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    application_id: Mapped[int] = mapped_column(ForeignKey("job_applications.id", ondelete="CASCADE"), nullable=False, index=True)
    from_status: Mapped[str | None] = mapped_column(String(30))
    to_status: Mapped[str] = mapped_column(String(30), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

    application: Mapped[JobApplication] = relationship(back_populates="events")


class JobAlert(TimestampMixin, Base):
    __tablename__ = "job_alerts"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id"), nullable=False, index=True)
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    criteria: Mapped[dict] = mapped_column(JSONB, default=dict)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    last_checked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class Notification(Base):
    __tablename__ = "notifications"
    __table_args__ = (
        UniqueConstraint("user_id", "alert_id", "job_id", name="uq_notifications_user_alert_job"),
        Index("uq_notifications_user_dedupe_key", "user_id", "dedupe_key", unique=True, postgresql_where=text("dedupe_key is not null")),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id"), nullable=False, index=True)
    kind: Mapped[str] = mapped_column(String(50), nullable=False, default="job_alert_match")
    title: Mapped[str] = mapped_column(String(255), nullable=False)
    body: Mapped[str | None] = mapped_column(Text)
    job_id: Mapped[int | None] = mapped_column(ForeignKey("jobs.id"), index=True)
    alert_id: Mapped[int | None] = mapped_column(ForeignKey("job_alerts.id", ondelete="SET NULL"), index=True)
    read_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    dedupe_key: Mapped[str | None] = mapped_column(String(120))
    link: Mapped[str | None] = mapped_column(String(255))


class NotificationSettings(TimestampMixin, Base):
    """Per-user notification switches, quiet hours (local time in `timezone`) and per-kind switches."""
    __tablename__ = "notification_settings"
    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id"), nullable=False, unique=True, index=True)
    push_enabled: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    in_app_enabled: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    quiet_start: Mapped[time | None] = mapped_column(Time)
    quiet_end: Mapped[time | None] = mapped_column(Time)
    timezone: Mapped[str] = mapped_column(String(64), nullable=False, default="Europe/London")
    kinds: Mapped[dict[str, Any]] = mapped_column(JSONB, default=dict)


class PushDevice(Base):
    """An Expo push token of one signed-in user. The token is a credential: never logged, never listed in full."""
    __tablename__ = "push_devices"
    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id"), nullable=False, index=True)
    expo_token: Mapped[str] = mapped_column(String(255), nullable=False, unique=True)
    platform: Mapped[str] = mapped_column(String(20), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    last_seen_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    disabled_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    failure_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)


class PushOutbox(Base):
    """One push message for one device, created from a notification and sent only by the worker task."""
    __tablename__ = "push_outbox"
    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id"), nullable=False, index=True)
    notification_id: Mapped[int] = mapped_column(ForeignKey("notifications.id", ondelete="CASCADE"), nullable=False, index=True)
    device_id: Mapped[int] = mapped_column(ForeignKey("push_devices.id", ondelete="CASCADE"), nullable=False, index=True)
    status: Mapped[str] = mapped_column(String(10), nullable=False, default="pending", index=True)  # pending|sent|dead|expired
    attempts: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    next_attempt_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    ticket_id: Mapped[str | None] = mapped_column(String(100))
    last_error_class: Mapped[str | None] = mapped_column(String(60))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    sent_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    receipt_checked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class SavedSearch(TimestampMixin, Base):
    """A recruiter's saved candidate search (request without cursor or vector)."""

    __tablename__ = "saved_searches"
    __table_args__ = (UniqueConstraint("user_id", "name", name="uq_saved_searches_user_name"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id"), nullable=False, index=True)
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    request: Mapped[dict] = mapped_column(JSONB, nullable=False)


class ApplicationDocument(TimestampMixin, Base):
    """A cover letter or recruiter email stored with one tracked application."""
    __tablename__ = "application_documents"
    __table_args__ = (UniqueConstraint("application_id", "kind", name="uq_application_documents_application_kind"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    application_id: Mapped[int] = mapped_column(ForeignKey("job_applications.id", ondelete="CASCADE"), nullable=False, index=True)
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id"), nullable=False, index=True)
    kind: Mapped[str] = mapped_column(String(20), nullable=False)
    subject: Mapped[str] = mapped_column(String(300), nullable=False, default="")
    body: Mapped[str] = mapped_column(Text, nullable=False, default="")
    mode: Mapped[str] = mapped_column(String(10), nullable=False, default="rules")
    guardrail: Mapped[dict[str, Any]] = mapped_column(JSONB, default=dict)


class InterviewPrep(TimestampMixin, Base):
    """Interview preparation for a saved job (linked to its application) or for a target role."""
    __tablename__ = "interview_preps"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id"), nullable=False, index=True)
    job_id: Mapped[int | None] = mapped_column(ForeignKey("jobs.id", ondelete="SET NULL"), index=True)
    application_id: Mapped[int | None] = mapped_column(ForeignKey("job_applications.id", ondelete="SET NULL"), index=True)
    target_role: Mapped[str | None] = mapped_column(String(100))
    title: Mapped[str] = mapped_column(String(255), nullable=False)
    content: Mapped[dict[str, Any]] = mapped_column(JSONB, default=dict)


class InterviewAttempt(Base):
    __tablename__ = "interview_attempts"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    prep_id: Mapped[int] = mapped_column(ForeignKey("interview_preps.id", ondelete="CASCADE"), nullable=False, index=True)
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id"), nullable=False, index=True)
    question_key: Mapped[str] = mapped_column(String(60), nullable=False)
    answer: Mapped[str] = mapped_column(Text, nullable=False, default="")
    score: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    feedback: Mapped[dict[str, Any]] = mapped_column(JSONB, default=dict)
    mode: Mapped[str] = mapped_column(String(10), nullable=False, default="rules")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class AgentPreferences(TimestampMixin, Base):
    """Per-user settings of the SkillRadar Agent. A row exists once the user has saved settings or run the agent."""
    __tablename__ = "agent_preferences"
    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id"), nullable=False, unique=True, index=True)
    enabled: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    paused: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    titles: Mapped[list[str]] = mapped_column(JSONB, default=list)
    role_families: Mapped[list[str]] = mapped_column(JSONB, default=list)
    countries: Mapped[list[str]] = mapped_column(JSONB, default=list)
    cities: Mapped[list[str]] = mapped_column(JSONB, default=list)
    work_modes: Mapped[list[str]] = mapped_column(JSONB, default=list)
    employment_types: Mapped[list[str]] = mapped_column(JSONB, default=list)
    seniority: Mapped[list[str]] = mapped_column(JSONB, default=list)
    include_companies: Mapped[list[str]] = mapped_column(JSONB, default=list)
    avoid_companies: Mapped[list[str]] = mapped_column(JSONB, default=list)
    salary_floor: Mapped[int | None] = mapped_column(Integer)
    currency: Mapped[str] = mapped_column(String(3), nullable=False, default="GBP")
    needs_sponsorship: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    shortlist_size: Mapped[int] = mapped_column(Integer, nullable=False, default=5)
    timezone: Mapped[str] = mapped_column(String(64), nullable=False, default="Europe/London")
    use_ai: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    followup_days: Mapped[int] = mapped_column(Integer, nullable=False, default=7)
    profile_answers: Mapped[dict[str, Any]] = mapped_column(JSONB, default=dict)
    last_shortlist_on: Mapped[date | None] = mapped_column(Date)


class AgentShortlistItem(Base):
    """One job the agent picked for one user. Only the user's approval turns it into a tracked application."""
    __tablename__ = "agent_shortlist_items"
    __table_args__ = (UniqueConstraint("user_id", "job_id", name="uq_agent_shortlist_items_user_job"),)
    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id"), nullable=False, index=True)
    job_id: Mapped[int] = mapped_column(ForeignKey("jobs.id", ondelete="CASCADE"), nullable=False, index=True)
    run_date: Mapped[date] = mapped_column(Date, nullable=False)
    rank: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    score: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    explanation: Mapped[dict[str, Any]] = mapped_column(JSONB, default=dict)
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="pending", index=True)
    dismiss_reason: Mapped[str | None] = mapped_column(String(30))
    dismiss_note: Mapped[str | None] = mapped_column(String(300))
    decided_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    job: Mapped[Job] = relationship()
    pack: Mapped["AgentApplyPack | None"] = relationship(back_populates="item", uselist=False, cascade="all, delete-orphan")


class AgentApplyPack(TimestampMixin, Base):
    """Prepared application material for one shortlist item (1:1)."""
    __tablename__ = "agent_apply_packs"
    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    item_id: Mapped[int] = mapped_column(ForeignKey("agent_shortlist_items.id", ondelete="CASCADE"), nullable=False, unique=True)
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id"), nullable=False, index=True)
    resume_document_id: Mapped[int | None] = mapped_column(ForeignKey("resume_documents.id", ondelete="SET NULL"))
    cover_letter: Mapped[dict[str, Any]] = mapped_column(JSONB, default=dict)
    recruiter_email: Mapped[dict[str, Any]] = mapped_column(JSONB, default=dict)
    screening_answers: Mapped[list[dict[str, Any]]] = mapped_column(JSONB, default=list)
    interview_link: Mapped[str | None] = mapped_column(String(100))
    guardrail: Mapped[dict[str, Any]] = mapped_column(JSONB, default=dict)
    mode: Mapped[str] = mapped_column(String(10), nullable=False, default="rules")
    edited_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    item: Mapped[AgentShortlistItem] = relationship(back_populates="pack")


class AgentActivity(Base):
    """Audit trail of agent actions. The detail holds job id, title and company only, never CV text."""
    __tablename__ = "agent_activity"
    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id"), nullable=False, index=True)
    kind: Mapped[str] = mapped_column(String(40), nullable=False)
    item_id: Mapped[int | None] = mapped_column(ForeignKey("agent_shortlist_items.id", ondelete="SET NULL"))
    detail: Mapped[dict[str, Any]] = mapped_column(JSONB, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class ExtensionPairing(Base):
    """A one-time code (stored as SHA-256 only) that the user pastes into the browser extension within 120 seconds."""
    __tablename__ = "extension_pairings"
    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id"), nullable=False, index=True)
    code_hash: Mapped[str] = mapped_column(String(64), nullable=False, unique=True)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    used_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class ExtensionToken(Base):
    """A scoped credential for the browser extension (only the SHA-256 is stored). Works on /extension routes only."""
    __tablename__ = "extension_tokens"
    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id"), nullable=False, index=True)
    token_hash: Mapped[str] = mapped_column(String(64), nullable=False, unique=True)
    name: Mapped[str] = mapped_column(String(60), nullable=False, default="Browser extension")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    last_used_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class CompanyReview(TimestampMixin, Base):
    """An anonymous first-party company review. user_id is kept for rate limits and one-per-year, and is never serialised."""
    __tablename__ = "company_reviews"
    __table_args__ = (
        UniqueConstraint("company_id", "user_id", "period_year", name="uq_company_reviews_company_user_year"),
        CheckConstraint("source <> 'first_party' OR user_id IS NOT NULL", name="ck_company_reviews_first_party_user"),
        CheckConstraint("relationship IN ('employed', 'former', 'interviewed')", name="ck_company_reviews_relationship"),
        CheckConstraint("status IN ('visible', 'hidden', 'pending', 'deleted')", name="ck_company_reviews_status"),
        *(
            CheckConstraint(f"{column} BETWEEN 1 AND 5", name=f"ck_company_reviews_{column}")
            for column in ("rating_culture", "rating_work_life", "rating_pay_benefits", "rating_management", "rating_growth")
        ),
        CheckConstraint("interview_rating IS NULL OR interview_rating BETWEEN 1 AND 5", name="ck_company_reviews_interview_rating"),
    )
    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    company_id: Mapped[int] = mapped_column(ForeignKey("companies.id"), nullable=False, index=True)
    user_id: Mapped[str | None] = mapped_column(ForeignKey("users.id"))
    source: Mapped[str] = mapped_column(String(30), nullable=False, default="first_party", server_default="first_party")
    external_ref: Mapped[str | None] = mapped_column(String(120))
    relationship: Mapped[str | None] = mapped_column(String(20))
    period_year: Mapped[int] = mapped_column(Integer, nullable=False)
    rating_culture: Mapped[int | None] = mapped_column(SmallInteger)
    rating_work_life: Mapped[int | None] = mapped_column(SmallInteger)
    rating_pay_benefits: Mapped[int | None] = mapped_column(SmallInteger)
    rating_management: Mapped[int | None] = mapped_column(SmallInteger)
    rating_growth: Mapped[int | None] = mapped_column(SmallInteger)
    interview_rating: Mapped[int | None] = mapped_column(SmallInteger)
    pros: Mapped[str | None] = mapped_column(Text)
    cons: Mapped[str | None] = mapped_column(Text)
    interview_notes: Mapped[str | None] = mapped_column(Text)
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="visible", server_default="visible")
    report_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default="0")
    moderation_cleared_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class CompanyReviewReport(Base):
    __tablename__ = "company_review_reports"
    __table_args__ = (UniqueConstraint("review_id", "reporter_user_id", name="uq_company_review_reports_review_reporter"),)
    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    review_id: Mapped[int] = mapped_column(ForeignKey("company_reviews.id", ondelete="CASCADE"), nullable=False, index=True)
    reporter_user_id: Mapped[str] = mapped_column(ForeignKey("users.id"), nullable=False, index=True)
    reason: Mapped[str] = mapped_column(String(50), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
class CareerRolePreference(TimestampMixin, Base):
    """A job seeker's correction of the career role assessment: pin a role family or hide it."""
    __tablename__ = "career_role_preferences"
    __table_args__ = (
        UniqueConstraint("user_id", "role_id", name="uq_career_role_preferences_user_role"),
        CheckConstraint("state in ('pinned', 'hidden')", name="ck_career_role_preferences_state"),
    )
    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id"), nullable=False, index=True)
    role_id: Mapped[str] = mapped_column(String(60), nullable=False)
    state: Mapped[str] = mapped_column(String(10), nullable=False)
class WebDiscoverySettings(Base):
    """Per-user opt-in for web discovery. A missing row means off."""
    __tablename__ = "web_discovery_settings"
    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id"), nullable=False, unique=True, index=True)
    enabled: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False, server_default=text("false"))
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, server_default=func.now(), onupdate=func.now())
class WebDiscoveryLog(Base):
    """Queries sent to the provider, kept for the budget audit and the user's 'we searched for' history. Results are not stored."""
    __tablename__ = "web_discovery_log"
    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id"), nullable=False, index=True)
    provider: Mapped[str] = mapped_column(String(30), nullable=False)
    queries: Mapped[list[str]] = mapped_column(JSONB, nullable=False, default=list, server_default=text("'[]'::jsonb"))
    result_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, server_default=func.now(), index=True)
class JobFitFeedback(TimestampMixin, Base):
    """One job seeker's verdict on how well a job fits. Holds job attributes only, never resume content."""
    __tablename__ = "job_fit_feedback"
    __table_args__ = (
        UniqueConstraint("user_id", "job_id", name="uq_job_fit_feedback_user_job"),
        CheckConstraint("verdict in ('good', 'bad')", name="ck_job_fit_feedback_verdict"),
        CheckConstraint(
            "reason is null or reason in ('wrong_seniority', 'wrong_domain', 'wrong_skills', 'wrong_location', 'other')",
            name="ck_job_fit_feedback_reason",
        ),
    )
    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id"), nullable=False, index=True)
    job_id: Mapped[int] = mapped_column(ForeignKey("jobs.id"), nullable=False)
    verdict: Mapped[str] = mapped_column(String(10), nullable=False)
    reason: Mapped[str | None] = mapped_column(String(30))
    job_role_family: Mapped[str | None] = mapped_column(String(60))
    job_seniority: Mapped[str | None] = mapped_column(String(30))
