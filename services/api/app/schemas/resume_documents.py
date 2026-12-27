from __future__ import annotations

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from app.schemas.resume_tools import SpellVariant

SuggestionStatus = Literal["pending", "accepted", "rejected", "blocked"]


class ResumeContact(BaseModel):
    name: str | None = Field(default=None, max_length=120)
    email: str | None = Field(default=None, max_length=320)
    phone: str | None = Field(default=None, max_length=40)
    location: str | None = Field(default=None, max_length=120)
    links: list[str] = Field(default_factory=list, max_length=5)


class ResumeExperience(BaseModel):
    title: str | None = Field(default=None, max_length=200)
    employer: str | None = Field(default=None, max_length=200)
    location: str | None = Field(default=None, max_length=200)
    start: str | None = Field(default=None, max_length=40)
    end: str | None = Field(default=None, max_length=40)
    current: bool = False
    bullets: list[str] = Field(default_factory=list, max_length=30)


class ResumeEducation(BaseModel):
    text: str = Field(max_length=300)
    has_degree: bool = False


class ResumeContent(BaseModel):
    contact: ResumeContact = Field(default_factory=ResumeContact)
    summary: str = Field(default="", max_length=2000)
    experience: list[ResumeExperience] = Field(default_factory=list, max_length=30)
    education: list[ResumeEducation] = Field(default_factory=list, max_length=10)
    skills: list[str] = Field(default_factory=list, max_length=80)
    certifications: list[str] = Field(default_factory=list, max_length=30)
    projects: list[str] = Field(default_factory=list, max_length=30)


class ResumeDocumentRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    resume_profile_id: int
    kind: Literal["base", "tailored"]
    target_job_id: int | None = None
    target_role: str | None = None
    title: str
    variant: SpellVariant
    template: str
    content: ResumeContent
    created_at: datetime
    updated_at: datetime


class ResumeDocumentFromProfile(BaseModel):
    variant: SpellVariant = "en-GB"


class ResumeDocumentPatch(BaseModel):
    content: ResumeContent | None = None
    title: str | None = Field(default=None, min_length=1, max_length=255)
    variant: SpellVariant | None = None


class GuardrailViolation(BaseModel):
    kind: str
    value: str


class GuardrailInfo(BaseModel):
    ok: bool
    violations: list[GuardrailViolation] = Field(default_factory=list)


class ResumeContentFlag(BaseModel):
    path: str
    violations: list[GuardrailViolation]


class ResumeDocumentUpdated(ResumeDocumentRead):
    flags: list[ResumeContentFlag] = Field(default_factory=list)


class RewriteSuggestionCreate(BaseModel):
    job_id: int | None = Field(default=None, ge=1)
    target_role: str | None = Field(default=None, max_length=100)
    use_ai: bool = False


class RewriteSuggestionRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    document_id: int
    path: str
    section: str
    before: str
    after: str
    reason: str
    status: SuggestionStatus
    guardrail: GuardrailInfo
    mode: Literal["rules", "ai"]
    created_at: datetime


class RewriteTip(BaseModel):
    path: str
    tip: str


class RewriteSuggestionsResponse(BaseModel):
    suggestions: list[RewriteSuggestionRead]
    tips: list[RewriteTip]


class RewriteAcceptResponse(BaseModel):
    suggestion: RewriteSuggestionRead
    document: ResumeDocumentRead


class ResumeDocumentTailor(BaseModel):
    job_id: int = Field(ge=1)
