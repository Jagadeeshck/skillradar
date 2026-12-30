from __future__ import annotations

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

BoardProvider = Literal["greenhouse", "lever", "ashby", "smartrecruiters", "workable"]
RegionHint = Literal["uk", "eu", "global"]
BOARD_ID_PATTERN = r"^[A-Za-z0-9._-]{1,100}$"
WEBSITE_PATTERN = r"^https://[A-Za-z0-9.-]+(:\d+)?(/[^?#\s]*)?$"


class CompanyBoardCreate(BaseModel):
    provider: BoardProvider
    board_id: str = Field(pattern=BOARD_ID_PATTERN)
    company_name: str = Field(min_length=1, max_length=255)
    region_hint: RegionHint | None = None
    enabled: bool = True
    notes: str | None = Field(default=None, max_length=2000)


class CompanyBoardSeedEntry(BaseModel):
    """One entry of app/data/company_boards.json. `website` is the company homepage (https, no query) used for logo fetching; null when unverified."""
    provider: BoardProvider
    board_id: str = Field(pattern=BOARD_ID_PATTERN)
    company_name: str = Field(min_length=1, max_length=255)
    region_hint: RegionHint | None = None
    website: str | None = Field(default=None, max_length=500, pattern=WEBSITE_PATTERN)
    enabled: bool = True
    verified: bool = False
    notes: str | None = Field(default=None, max_length=2000)
class CompanyBoardUpdate(BaseModel):
    company_name: str | None = Field(default=None, min_length=1, max_length=255)
    region_hint: RegionHint | None = None
    enabled: bool | None = None
    notes: str | None = Field(default=None, max_length=2000)


class CompanyBoardRead(BaseModel):
    id: int
    provider: str
    board_id: str
    company_name: str
    region_hint: str | None = None
    enabled: bool
    notes: str | None = None
    last_status: str | None = None
    last_job_count: int | None = None
    last_run_at: datetime | None = None
    consecutive_failures: int = 0
    verified_at: datetime | None = None
    created_at: datetime | None = None
    updated_at: datetime | None = None

    model_config = ConfigDict(from_attributes=True)
