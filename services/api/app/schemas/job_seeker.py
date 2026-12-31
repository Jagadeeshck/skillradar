from __future__ import annotations

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

ApplicationStatus = Literal["saved", "applied", "interviewing", "offer", "rejected"]


# Matching
class MatchComponent(BaseModel):
    score: float = Field(ge=0, le=1)
    weight: float


class MatchComponents(BaseModel):
    skills: MatchComponent
    role: MatchComponent
    seniority: MatchComponent
    location: MatchComponent


class MatchSkill(BaseModel):
    name: str
    status: Literal["matched", "related", "missing"]
    is_core: bool
    is_required: bool
    weight: int
    related_to: str | None = None


class ActionPlanItem(BaseModel):
    skill: str
    priority: Literal["high", "medium", "low"]
    reason: str
    steps: list[str]
    effort: Literal["small", "medium", "large"]


class JobMatchResponse(BaseModel):
    job_id: int
    resume_profile_id: int
    score: float = Field(ge=0, le=1)
    mode: Literal["embeddings", "rules"]
    low_confidence: bool
    components: MatchComponents
    skills: list[MatchSkill]
    matched_count: int
    missing_count: int
    summary: str
    action_plan: list[ActionPlanItem]
    other_actions: list[str]


# Applications
class ApplicationJob(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    title: str
    company_name: str | None = None
    city: str | None = None
    country: str | None = None
    remote_policy: str | None = None
    apply_url: str | None = None
    status: str = "open"
    closed_at: datetime | None = None
    closed_reason: str | None = None


class ApplicationCreate(BaseModel):
    job_id: int
    status: ApplicationStatus = "saved"
    notes: str | None = Field(default=None, max_length=4000)


class ApplicationUpdate(BaseModel):
    status: ApplicationStatus | None = None
    notes: str | None = Field(default=None, max_length=4000)


class ApplicationEventRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    from_status: str | None = None
    to_status: str
    created_at: datetime


class ApplicationRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    job_id: int
    status: ApplicationStatus
    notes: str | None = None
    applied_at: datetime | None = None
    status_updated_at: datetime
    created_at: datetime
    updated_at: datetime
    job: ApplicationJob


class ApplicationDetail(ApplicationRead):
    events: list[ApplicationEventRead] = []


# Alerts
class AlertCriteria(BaseModel):
    keyword: str | None = Field(default=None, max_length=200)
    skills: list[str] | None = Field(default=None, max_length=10)
    role_family: str | None = Field(default=None, max_length=150)
    remote_policy: str | None = Field(default=None, max_length=100)
    country: str | None = Field(default=None, max_length=100)
    city: str | None = Field(default=None, max_length=150)
    min_skillradar_score: int | None = Field(default=None, ge=0, le=100)
    min_match_score: float | None = Field(default=None, ge=0, le=1)

    @field_validator("keyword", "role_family", "remote_policy", "country", "city")
    @classmethod
    def _blank_to_none(cls, value: str | None) -> str | None:
        if value is None:
            return None
        value = value.strip()
        return value or None

    @field_validator("skills")
    @classmethod
    def _clean_skills(cls, value: list[str] | None) -> list[str] | None:
        if value is None:
            return None
        cleaned = [item.strip()[:100] for item in value if item and item.strip()]
        return cleaned or None

    @model_validator(mode="after")
    def _require_one_field(self) -> AlertCriteria:
        if not any(getattr(self, name) is not None for name in type(self).model_fields):
            raise ValueError("at least one criteria field is required")
        return self


class JobAlertCreate(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    criteria: AlertCriteria
    is_active: bool = True


class JobAlertUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=120)
    criteria: AlertCriteria | None = None
    is_active: bool | None = None


class JobAlertRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    criteria: AlertCriteria
    is_active: bool
    last_checked_at: datetime | None = None
    created_at: datetime
    updated_at: datetime


class AlertRunResponse(BaseModel):
    created: int


# Notifications
class NotificationRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    kind: str
    title: str
    body: str | None = None
    job_id: int | None = None
    alert_id: int | None = None
    link: str | None = None
    read_at: datetime | None = None
    created_at: datetime


class UnreadCountResponse(BaseModel):
    count: int


class MarkAllReadResponse(BaseModel):
    updated: int
