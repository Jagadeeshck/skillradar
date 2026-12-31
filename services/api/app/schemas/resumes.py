from __future__ import annotations
from datetime import datetime
from typing import Any, Literal
from pydantic import BaseModel, Field
class ScoreBands(BaseModel):
    resume: str
    ats: str
class ScorePair(BaseModel):
    """Both scores as 0..100 integers. Estimates from SkillRadar's own rules."""
    resume_score: int = Field(ge=0, le=100)
    ats_score: int = Field(ge=0, le=100)
    bands: ScoreBands
class ScoreCheck(BaseModel):
    id: str
    label: str
    weight: int
    credit: float | None = None
    status: Literal["pass", "warn", "fail", "not_assessed"]
    detail: str
    fix: str | None = None
class ScoreReport(BaseModel):
    score: int = Field(ge=0, le=100)
    band: str
    checks: list[ScoreCheck] = Field(default_factory=list)
    not_assessed: list[str] = Field(default_factory=list)
    disclaimer: str
class ResumeScores(BaseModel):
    resume_id: int
    resume_score: ScoreReport | None = None
    ats_score: ScoreReport | None = None
    bands: ScoreBands | None = None
    disclaimer: str
class ResumeSummary(BaseModel):
    """One resume in the library. Never carries the resume text."""
    id: int
    label: str | None = None
    original_filename: str | None = None
    display_name: str
    created_at: datetime
    updated_at: datetime
    is_primary: bool
    seniority: str | None = None
    years_experience: float | None = None
    top_titles: list[str] = Field(default_factory=list)
    skill_count: int = 0
    parser: str | None = None
    file_checks: dict[str, Any] | None = None
    scores: ScorePair | None = None
class ResumeDetail(ResumeSummary):
    summary: str | None = None
    titles: list[str] = Field(default_factory=list)
    target_roles: list[str] = Field(default_factory=list)
    extracted_skills: list[str] = Field(default_factory=list)
    education: list[str] = Field(default_factory=list)
class ResumeList(BaseModel):
    items: list[ResumeSummary] = Field(default_factory=list)
    max_resumes: int
class ResumePatch(BaseModel):
    label: str | None = Field(default=None, max_length=255)
    is_primary: Literal[True] | None = None
