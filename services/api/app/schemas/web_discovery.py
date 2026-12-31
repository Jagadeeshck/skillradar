from __future__ import annotations
from datetime import datetime
from typing import Literal
from pydantic import BaseModel, ConfigDict
class WebDiscoverySettingsRead(BaseModel):
    enabled: bool
    provider_configured: bool
class WebDiscoverySettingsWrite(BaseModel):
    enabled: bool
class WebDiscoveryItem(BaseModel):
    title: str
    url: str
    domain: str
    snippet: str = ""
    kind: Literal["ats_board", "link"]
    provider: str | None = None
    label: str = "From the wider web"
class WebDiscoveryBudget(BaseModel):
    user_used: int | None = None
    user_limit: int
    global_used: int | None = None
    global_limit: int
class WebDiscoverySearchResponse(BaseModel):
    enabled: bool
    provider_configured: bool
    queries: list[str]
    items: list[WebDiscoveryItem]
    cached: bool = False
    budget: WebDiscoveryBudget | None = None
    reason: str | None = None
class DiscoveredBoardRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    provider: str
    board_id: str
    company_name: str
    enabled: bool
    origin: str
    review_status: str
    last_status: str | None = None
    last_job_count: int | None = None
    created_at: datetime | None = None
