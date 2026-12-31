from __future__ import annotations

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from app.services.classifier import SKILL_CATALOG

ResourceType = Literal["docs", "course", "certification", "practice", "video", "tutorial", "book"]
ResourceLevel = Literal["beginner", "intermediate", "advanced"]


def _check_skill(value: str) -> str:
    if value not in SKILL_CATALOG:
        raise ValueError("unknown skill_name")
    return value


def _check_url(value: str) -> str:
    if not value.startswith("https://") or len(value) > 800 or any(ch.isspace() for ch in value):
        raise ValueError("url must be an https URL")
    return value


class LearningResourceCreate(BaseModel):
    skill_name: str
    title: str = Field(min_length=1, max_length=300)
    url: str
    provider: str = Field(min_length=1, max_length=150)
    type: ResourceType
    level: ResourceLevel
    is_free: bool = True
    language: str = Field(default="en", min_length=2, max_length=10)
    est_hours: int | None = Field(default=None, ge=1, le=500)
    is_active: bool = True

    @field_validator("skill_name")
    @classmethod
    def _skill(cls, value: str) -> str:
        return _check_skill(value)

    @field_validator("url")
    @classmethod
    def _url(cls, value: str) -> str:
        return _check_url(value)


class LearningResourceUpdate(BaseModel):
    title: str | None = Field(default=None, min_length=1, max_length=300)
    url: str | None = None
    provider: str | None = Field(default=None, min_length=1, max_length=150)
    type: ResourceType | None = None
    level: ResourceLevel | None = None
    is_free: bool | None = None
    language: str | None = Field(default=None, min_length=2, max_length=10)
    est_hours: int | None = Field(default=None, ge=1, le=500)
    is_active: bool | None = None

    @field_validator("url")
    @classmethod
    def _url(cls, value: str | None) -> str | None:
        return None if value is None else _check_url(value)


class LearningResourceRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    skill_name: str
    title: str
    url: str
    provider: str
    type: str
    level: str
    is_free: bool
    language: str
    est_hours: int | None = None
    is_active: bool
    link_ok: bool | None = None
    link_checked_at: datetime | None = None


class SeedResult(BaseModel):
    created: int
    updated: int


class SkillDemandItem(BaseModel):
    skill: str
    count: int
    pct: float = Field(ge=0, le=100, description="Percent of sampled jobs, 0..100")
    required_count: int
    core_count: int
    user_has: bool
    gap_score: float


class SkillDemandResponse(BaseModel):
    resume_profile_id: int
    matched_jobs_count: int
    region: str
    skills: list[SkillDemandItem]
    gap: list[SkillDemandItem]


class StudyPlanCreate(BaseModel):
    target_job_ids: list[int] | None = Field(default=None, max_length=5)
    target_role: str | None = Field(default=None, max_length=150)
    weeks: int = Field(default=6, ge=2, le=12)
    hours_per_week: int = Field(default=5, ge=1, le=40)
    free_only: bool = True
    use_ai: bool = True

    @model_validator(mode="after")
    def _one_target(self) -> "StudyPlanCreate":
        if self.target_job_ids and self.target_role:
            raise ValueError("use target_job_ids or target_role, not both")
        return self


class StudyPlanItem(BaseModel):
    skill: str
    resource_id: int | None = None
    title: str
    url: str | None = None
    provider: str | None = None
    type: str | None = None
    level: str | None = None
    is_free: bool | None = None
    est_hours: int | None = None
    is_suggestion: bool = False


class StudyPlanWeek(BaseModel):
    week: int
    focus: list[str]
    hours: int
    items: list[StudyPlanItem]


class StudyPlanBody(BaseModel):
    weeks: list[StudyPlanWeek]
    gap_skills: list[str]
    uncovered_skills: list[str]
    deferred_skills: list[str] = []


class StudyPlanRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    title: str
    inputs: dict
    plan: StudyPlanBody
    mode: Literal["ai", "rules"]
    created_at: datetime
