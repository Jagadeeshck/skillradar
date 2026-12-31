"""Browser extension: pairing, tokens and the apply-pack payload the extension reads."""
from __future__ import annotations
from datetime import datetime
from typing import Literal
from pydantic import BaseModel, ConfigDict, Field
class ExtensionPairingCode(BaseModel):
    """The code is shown once. Only its SHA-256 is stored."""
    code: str
    expires_at: datetime
    expires_in: int
class ExtensionPairRequest(BaseModel):
    code: str = Field(min_length=1, max_length=40)
    name: str | None = Field(default=None, max_length=60)
class ExtensionPairResponse(BaseModel):
    token: str
    expires_at: datetime
class ExtensionTokenRead(BaseModel):
    """Never carries the token itself."""
    model_config = ConfigDict(from_attributes=True)
    id: int
    name: str
    created_at: datetime
    last_used_at: datetime | None = None
    expires_at: datetime
class ExtensionMe(BaseModel):
    display_name: str | None = None
    token_expires_at: datetime
class ExtensionJob(BaseModel):
    title: str
    company: str | None = None
    apply_url: str | None = None
    ats: str
class ExtensionPackSummary(BaseModel):
    id: int
    job: ExtensionJob
    approved_at: datetime | None = None
    has_cv: bool
class ExtensionProfile(BaseModel):
    first_name: str | None = None
    last_name: str | None = None
    full_name: str | None = None
    email: str | None = None
    phone: str | None = None
    city: str | None = None
    country: str | None = None
    links: list[str] = []
class ExtensionAnswer(BaseModel):
    key: str
    label: str
    answer: str
    suggested: bool = False  # a draft the user has not approved yet: the extension must not fill it
    approved: bool = False
class ExtensionCv(BaseModel):
    available: bool
    filename: str | None = None
    formats: list[Literal["pdf", "docx"]] = []
class ExtensionPack(BaseModel):
    id: int
    profile: ExtensionProfile
    answers: list[ExtensionAnswer]
    cover_letter: str
    job: ExtensionJob
    cv: ExtensionCv
class ExtensionApplied(BaseModel):
    id: int
    status: str
