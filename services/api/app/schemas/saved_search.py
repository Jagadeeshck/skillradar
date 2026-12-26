from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.schemas.people_search import CandidateSearchRequest

__all__ = ["SavedSearchCreate", "SavedSearchRead"]


def _clean_name(value: str) -> str:
    value = value.strip()
    if not value:
        raise ValueError("name must not be empty")
    return value


class SavedSearchCreate(BaseModel):
    name: str = Field(max_length=120)
    request: CandidateSearchRequest

    _strip_name = field_validator("name")(_clean_name)


class SavedSearchRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    request: CandidateSearchRequest
    created_at: datetime
    updated_at: datetime
