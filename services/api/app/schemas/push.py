"""Push devices and notification settings."""
from __future__ import annotations
from datetime import datetime, time
from typing import Literal
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError
from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator
from app.services.notify import SWITCHABLE_KINDS
from app.services.push import is_valid_token
PushPlatform = Literal["ios", "android"]
class PushDeviceCreate(BaseModel):
    expo_token: str = Field(max_length=255)
    platform: PushPlatform
    @field_validator("expo_token")
    @classmethod
    def _token(cls, value: str) -> str:
        value = value.strip()
        if not is_valid_token(value):
            raise ValueError("expo_token must look like ExponentPushToken[...]")
        return value
class PushDeviceRead(BaseModel):
    """Never carries the token: only a masked suffix to tell devices apart."""
    model_config = ConfigDict(from_attributes=True)
    id: int
    platform: str
    token_suffix: str
    created_at: datetime
    last_seen_at: datetime
class NotificationSettingsWrite(BaseModel):
    push_enabled: bool = True
    in_app_enabled: bool = True
    quiet_start: time | None = None
    quiet_end: time | None = None
    timezone: str = "Europe/London"
    kinds: dict[str, bool] = Field(default_factory=dict)
    @field_validator("timezone")
    @classmethod
    def _timezone(cls, value: str) -> str:
        try:
            ZoneInfo(value)
        except (ZoneInfoNotFoundError, ValueError, OSError):
            raise ValueError("timezone must be an IANA name such as Europe/London") from None
        return value
    @field_validator("kinds")
    @classmethod
    def _kinds(cls, value: dict[str, bool]) -> dict[str, bool]:
        unknown = sorted(set(value) - set(SWITCHABLE_KINDS))
        if unknown:
            raise ValueError(f"unknown notification kinds: {', '.join(unknown)}")
        return value
    @model_validator(mode="after")
    def _quiet_pair(self) -> NotificationSettingsWrite:
        if (self.quiet_start is None) != (self.quiet_end is None):
            raise ValueError("quiet_start and quiet_end must be set together")
        return self
class NotificationSettingsRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    push_enabled: bool
    in_app_enabled: bool
    quiet_start: time | None = None
    quiet_end: time | None = None
    timezone: str
    kinds: dict[str, bool]
