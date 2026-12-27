from __future__ import annotations
from datetime import datetime
from typing import Literal
from pydantic import BaseModel, ConfigDict, Field
class InterviewPrepCreate(BaseModel):
    job_id: int | None = Field(default=None, ge=1)
    target_role: str | None = Field(default=None, max_length=100)
class PrepTopic(BaseModel):
    skill: str
    weight: int
    user_has: bool
class PrepTechnicalQuestion(BaseModel):
    key: str
    skill: str | None = None
    question: str
    expected_points: list[str]
class PrepExperienceRef(BaseModel):
    title: str | None = None
    employer: str | None = None
class PrepBehaviouralQuestion(BaseModel):
    key: str
    competency: str
    prompt: str
    experience: PrepExperienceRef | None = None
class CompanyTopSkill(BaseModel):
    skill: str
    count: int
class CompanyLocation(BaseModel):
    location: str
    count: int
class CompanySalary(BaseModel):
    min: float | None = None
    max: float | None = None
    currency: str
    sample: int
class CompanySummary(BaseModel):
    name: str
    website: str | None = None
    industry: str | None = None
    hq_country: str | None = None
    company_size: str | None = None
    open_jobs: int
    top_skills: list[CompanyTopSkill]
    locations: list[CompanyLocation]
    work_modes: dict[str, int]
    salary: CompanySalary | None = None
class ChecklistItem(BaseModel):
    key: str
    label: str
    done: bool = False
class InterviewPrepContent(BaseModel):
    topics: list[PrepTopic]
    technical: list[PrepTechnicalQuestion]
    behavioural: list[PrepBehaviouralQuestion]
    company_summary: CompanySummary | None = None
    checklist: list[ChecklistItem]
class InterviewPrepRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    job_id: int | None = None
    application_id: int | None = None
    target_role: str | None = None
    title: str
    content: InterviewPrepContent
    created_at: datetime
    updated_at: datetime
class InterviewPrepSummary(BaseModel):
    id: int
    job_id: int | None = None
    application_id: int | None = None
    target_role: str | None = None
    title: str
    checklist_done: int
    checklist_total: int
    created_at: datetime
    updated_at: datetime
class ChecklistUpdateItem(BaseModel):
    key: str = Field(max_length=40)
    done: bool
class ChecklistUpdate(BaseModel):
    items: list[ChecklistUpdateItem] = Field(min_length=1, max_length=20)
class PracticeRequest(BaseModel):
    question_key: str = Field(min_length=1, max_length=60)
    answer: str = Field(min_length=1, max_length=20000)
    use_ai: bool = False
class AttemptFeedback(BaseModel):
    breakdown: dict[str, int]
    covered: list[str]
    missed: list[str]
    tips: list[str]
    ai_feedback: str | None = None
class InterviewAttemptRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    prep_id: int
    question_key: str
    answer: str
    score: int
    feedback: AttemptFeedback
    mode: Literal["rules", "ai"]
    created_at: datetime
