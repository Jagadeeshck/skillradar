from __future__ import annotations
from typing import Literal
from pydantic import BaseModel, Field
SpellVariant = Literal["en-GB", "en-US"]
CheckStatus = Literal["pass", "warn", "fail", "not_assessed"]
class SpellcheckRequest(BaseModel):
    variant: SpellVariant = "en-GB"
class SpellIssueRead(BaseModel):
    kind: Literal["spelling", "variant", "grammar"]
    offset: int
    length: int
    word: str
    suggestions: list[str] = Field(default_factory=list)
    message: str
class SpellcheckResponse(BaseModel):
    variant: SpellVariant
    issue_count: int
    counts: dict[str, int]
    issues: list[SpellIssueRead]
class AtsCheckItem(BaseModel):
    id: str
    label: str
    weight: int
    credit: float | None
    status: CheckStatus
    message: str
    fixes: list[str] = Field(default_factory=list)
class AtsScoreBasis(BaseModel):
    assessed_weight: int
    total_weight: int
    not_assessed: list[str]
    renormalised: bool
class AtsTarget(BaseModel):
    kind: Literal["job", "role"]
    label: str
    keyword_count: int
class AtsKeyword(BaseModel):
    name: str
    weight: int
class AtsCheckResponse(BaseModel):
    score: int = Field(ge=0, le=100)
    band: Literal["good", "needs_work", "at_risk"]
    variant: SpellVariant
    resume_profile_id: int
    file_assessed: bool
    checks: list[AtsCheckItem]
    score_basis: AtsScoreBasis
    target: AtsTarget | None = None
    matched_keywords: list[str]
    missing_keywords: list[AtsKeyword]
    keyword_warning: str | None = None
    disclaimer: str
class CompletenessItem(BaseModel):
    id: str
    label: str
    done: bool
    hint: str | None = None
class CompletenessResponse(BaseModel):
    resume_profile_id: int
    percent: int = Field(ge=0, le=100)
    items: list[CompletenessItem]
    missing: list[str]
