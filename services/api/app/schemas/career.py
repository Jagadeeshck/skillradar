from __future__ import annotations
from typing import Literal
from pydantic import BaseModel, Field
class CareerStep(BaseModel):
    id: str
    label: str
    href: str
class CareerResource(BaseModel):
    title: str
    url: str
    provider: str
    type: str
    is_free: bool
    est_hours: int | None = None
class CareerGap(BaseModel):
    term: str
    jobs_asking: int | None = Field(default=None, description="Open live jobs of this family that ask for the term; null when the term is not in our skill catalogue")
    resources: list[CareerResource]
class CareerEvidence(BaseModel):
    titles: list[str]
    skills: list[str]
    achievements: list[str]
class CareerSalary(BaseModel):
    status: Literal["ok", "insufficient_data"]
    currency: str | None = None
    p25: int | None = None
    median: int | None = None
    p75: int | None = None
    sample_size: int
class CareerRoleItem(BaseModel):
    id: str
    label: str
    summary: str
    tier: Literal["strong", "stretch", "pick", "explore", "none"]
    score: int | None = Field(default=None, ge=0, le=100)
    pinned: bool
    hidden: bool
    why: str
    confidence_note: str
    evidence: CareerEvidence
    gaps: list[CareerGap]
    open_jobs: int
    salary: CareerSalary
class CareerRolesResponse(BaseModel):
    needs_resume: bool
    steps: list[CareerStep]
    taxonomy_version: int
    mode: Literal["rules", "rules+embeddings"]
    open_jobs_total: int
    items: list[CareerRoleItem]
    explore: list[CareerRoleItem]
    hidden: list[CareerRoleItem]
    not_enough_evidence: list[CareerRoleItem]
class CareerPreferenceWrite(BaseModel):
    state: Literal["pinned", "hidden", "none"]
class CareerPreferenceRead(BaseModel):
    role_id: str
    state: Literal["pinned", "hidden", "none"]
