from __future__ import annotations
from datetime import datetime
from typing import Any, Literal
from pydantic import BaseModel, ConfigDict, Field
from app.schemas.resume_documents import GuardrailViolation
ApplicationDocumentKind = Literal["cover_letter", "recruiter_email"]
class ApplicationDocumentGenerate(BaseModel):
    use_ai: bool = False
class ApplicationDocumentPatch(BaseModel):
    subject: str | None = Field(default=None, max_length=300)
    body: str | None = Field(default=None, min_length=1, max_length=6000)
class ApplicationDocumentRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    application_id: int
    kind: ApplicationDocumentKind
    subject: str
    body: str
    mode: Literal["rules", "ai", "edited"]
    guardrail: dict[str, Any]
    created_at: datetime
    updated_at: datetime
class ApplicationDocumentUpdated(ApplicationDocumentRead):
    flags: list[GuardrailViolation] = []
