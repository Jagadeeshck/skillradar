from __future__ import annotations

import re
from datetime import date, datetime
from typing import Any, Literal
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

WorkMode = Literal["remote", "hybrid", "onsite"]
EmploymentType = Literal["permanent", "contract", "freelance", "part_time", "internship"]
SeniorityLevel = Literal["Graduate", "Junior", "Mid", "Senior", "Lead", "Principal", "Architect"]
ItemStatus = Literal["pending", "approved", "dismissed", "applied", "expired"]
DismissReason = Literal["not_interested", "wrong_location", "salary_too_low", "wrong_seniority", "company", "visa", "other"]
AtsName = Literal["greenhouse", "lever", "ashby", "smartrecruiters", "workable", "workday", "oracle", "other"]
# D1: there is no API submission route. The user fills and submits the employer's own page.
ApplyRoute = Literal["extension", "open_apply_page", "copy_paste"]

MAX_LIST_ITEMS = 20
MAX_LIST_TEXT = 100
_COUNTRY = re.compile(r"^[A-Z]{2}$")
_CURRENCY = re.compile(r"^[A-Z]{3}$")


def _clean_list(values: list[str] | None) -> list[str] | None:
    if values is None:
        return None
    if len(values) > MAX_LIST_ITEMS:
        raise ValueError(f"at most {MAX_LIST_ITEMS} entries")
    seen: set[str] = set()
    cleaned: list[str] = []
    for raw in values:
        value = " ".join(str(raw).split())
        if not value:
            raise ValueError("entries must not be empty")
        if len(value) > MAX_LIST_TEXT:
            raise ValueError(f"entries must be at most {MAX_LIST_TEXT} characters")
        if value.lower() not in seen:
            seen.add(value.lower())
            cleaned.append(value)
    return cleaned


class ProfileAnswers(BaseModel):
    """Facts the user typed for screening questions. Nothing here is guessed or inferred."""

    model_config = ConfigDict(extra="forbid")
    right_to_work: dict[str, str] = Field(default_factory=dict)
    notice_period: str | None = Field(default=None, max_length=100)
    earliest_start: str | None = Field(default=None, max_length=100)
    willing_to_relocate: bool | None = None
    links: list[str] = Field(default_factory=list, max_length=10)
    salary_expectation_note: str | None = Field(default=None, max_length=200)

    @field_validator("right_to_work")
    @classmethod
    def _right_to_work(cls, value: dict[str, str]) -> dict[str, str]:
        if len(value) > 30:
            raise ValueError("at most 30 countries")
        cleaned: dict[str, str] = {}
        for code, text in value.items():
            key = code.strip().upper()
            if not _COUNTRY.match(key):
                raise ValueError("right_to_work keys must be ISO 3166 alpha-2 country codes")
            text = " ".join(str(text).split())
            if not text or len(text) > 200:
                raise ValueError("right_to_work answers must be 1 to 200 characters")
            cleaned[key] = text
        return cleaned

    @field_validator("links")
    @classmethod
    def _links(cls, value: list[str]) -> list[str]:
        cleaned = [v.strip() for v in value if v.strip()]
        for link in cleaned:
            if len(link) > 300 or not re.match(r"^https?://\S+$", link):
                raise ValueError("links must be http(s) URLs of at most 300 characters")
        return cleaned


class _PreferenceFields(BaseModel):
    @field_validator("titles", "role_families", "cities", "include_companies", "avoid_companies", check_fields=False)
    @classmethod
    def _lists(cls, value: list[str] | None) -> list[str] | None:
        return _clean_list(value)

    @field_validator("countries", check_fields=False)
    @classmethod
    def _countries(cls, value: list[str] | None) -> list[str] | None:
        cleaned = _clean_list(value)
        if cleaned is None:
            return None
        codes = [c.upper() for c in cleaned]
        if any(not _COUNTRY.match(c) for c in codes):
            raise ValueError("countries must be ISO 3166 alpha-2 codes")
        return list(dict.fromkeys(codes))

    @field_validator("currency", check_fields=False)
    @classmethod
    def _currency(cls, value: str | None) -> str | None:
        if value is None:
            return None
        code = value.strip().upper()
        if not _CURRENCY.match(code):
            raise ValueError("currency must be a 3 letter code")
        return code

    @field_validator("timezone", check_fields=False)
    @classmethod
    def _timezone(cls, value: str | None) -> str | None:
        if value is None:
            return None
        try:
            ZoneInfo(value)
        except (ZoneInfoNotFoundError, ValueError, OSError):
            raise ValueError("timezone must be an IANA name such as Europe/London") from None
        return value


class AgentPreferencesWrite(_PreferenceFields):
    """PUT body: replaces every setting. Omitted fields return to their defaults."""

    model_config = ConfigDict(extra="forbid")
    enabled: bool = True
    paused: bool = False
    titles: list[str] = Field(default_factory=list)
    role_families: list[str] = Field(default_factory=list)
    countries: list[str] = Field(default_factory=list)
    cities: list[str] = Field(default_factory=list)
    work_modes: list[WorkMode] = Field(default_factory=list, max_length=3)
    employment_types: list[EmploymentType] = Field(default_factory=list, max_length=5)
    seniority: list[SeniorityLevel] = Field(default_factory=list, max_length=7)
    include_companies: list[str] = Field(default_factory=list)
    avoid_companies: list[str] = Field(default_factory=list)
    salary_floor: int | None = Field(default=None, ge=0, le=10_000_000)
    currency: str = "GBP"
    needs_sponsorship: bool = False
    shortlist_size: int = Field(default=5, ge=1, le=10)
    timezone: str = "Europe/London"
    use_ai: bool = False
    followup_days: int = Field(default=7, ge=1, le=60)
    profile_answers: ProfileAnswers = Field(default_factory=ProfileAnswers)


class AgentPreferencesPatch(_PreferenceFields):
    """PATCH body: only the fields sent change. null is allowed only for salary_floor."""

    model_config = ConfigDict(extra="forbid")
    enabled: bool | None = None
    paused: bool | None = None
    titles: list[str] | None = None
    role_families: list[str] | None = None
    countries: list[str] | None = None
    cities: list[str] | None = None
    work_modes: list[WorkMode] | None = Field(default=None, max_length=3)
    employment_types: list[EmploymentType] | None = Field(default=None, max_length=5)
    seniority: list[SeniorityLevel] | None = Field(default=None, max_length=7)
    include_companies: list[str] | None = None
    avoid_companies: list[str] | None = None
    salary_floor: int | None = Field(default=None, ge=0, le=10_000_000)
    currency: str | None = None
    needs_sponsorship: bool | None = None
    shortlist_size: int | None = Field(default=None, ge=1, le=10)
    timezone: str | None = None
    use_ai: bool | None = None
    followup_days: int | None = Field(default=None, ge=1, le=60)
    profile_answers: ProfileAnswers | None = None

    @model_validator(mode="after")
    def _no_nulls(self) -> AgentPreferencesPatch:
        for name in self.model_fields_set:
            if name != "salary_floor" and getattr(self, name) is None:
                raise ValueError(f"{name} cannot be null")
        return self


class AgentPreferencesRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    enabled: bool
    paused: bool
    titles: list[str]
    role_families: list[str]
    countries: list[str]
    cities: list[str]
    work_modes: list[str]
    employment_types: list[str]
    seniority: list[str]
    include_companies: list[str]
    avoid_companies: list[str]
    salary_floor: int | None
    currency: str
    needs_sponsorship: bool
    shortlist_size: int
    timezone: str
    use_ai: bool
    followup_days: int
    profile_answers: ProfileAnswers
    last_shortlist_on: date | None


# ------------------------------------------------------------------ queue
class AgentJobSummary(BaseModel):
    id: int
    title: str
    company_name: str | None = None
    city: str | None = None
    country: str | None = None
    work_mode: str | None = None
    apply_url: str | None = None
    is_open: bool = True
    closed_at: datetime | None = None


class ScreeningAnswer(BaseModel):
    key: str
    label: str
    answer: str | None = None
    needs_input: bool = False
    source: Literal["cv", "profile", "preferences", "job"]
    guardrail: dict[str, Any] = Field(default_factory=dict)
    edited: bool = False
    evidence: list[dict[str, str]] = Field(default_factory=list)
    missing: list[str] = Field(default_factory=list)
    suggested: bool = False
    approved: bool = False


class AgentPackRead(BaseModel):
    resume_document_id: int | None = None
    cover_letter: dict[str, Any] = Field(default_factory=dict)
    recruiter_email: dict[str, Any] = Field(default_factory=dict)
    screening_answers: list[ScreeningAnswer] = Field(default_factory=list)
    interview_link: str | None = None
    guardrail: dict[str, Any] = Field(default_factory=dict)
    needs_input: list[str] = Field(default_factory=list)
    mode: str = "rules"
    edited_at: datetime | None = None


class AgentAts(BaseModel):
    ats: AtsName
    route: ApplyRoute


class AgentItemRead(BaseModel):
    id: int
    job: AgentJobSummary
    run_date: date
    rank: int
    score: float
    explanation: dict[str, Any]
    status: ItemStatus
    dismiss_reason: str | None = None
    dismiss_note: str | None = None
    decided_at: datetime | None = None
    application_id: int | None = None
    ats: AgentAts
    pack: AgentPackRead | None = None


class PackLetterPatch(BaseModel):
    subject: str | None = Field(default=None, max_length=300)
    body: str | None = Field(default=None, max_length=6000)


class ScreeningAnswerPatch(BaseModel):
    key: str = Field(min_length=1, max_length=60)
    answer: str | None = Field(default=None, max_length=2000)
    approve: bool | None = None  # approve the stored text as it is (needs no answer)


class AgentPackPatch(BaseModel):
    model_config = ConfigDict(extra="forbid")
    cover_letter: PackLetterPatch | None = None
    recruiter_email: PackLetterPatch | None = None
    screening_answers: list[ScreeningAnswerPatch] | None = Field(default=None, max_length=30)


class PackFlag(BaseModel):
    part: str
    kind: str
    value: str


class AgentPackUpdated(AgentItemRead):
    flags: list[PackFlag] = Field(default_factory=list)


class AgentRegenerate(BaseModel):
    """use_ai only takes effect when the user has also turned use_ai on in the agent settings."""

    use_ai: bool = False


class AgentDismiss(BaseModel):
    reason: DismissReason
    note: str | None = Field(default=None, max_length=300)


class AgentRunResponse(BaseModel):
    created: int
    skipped_reason: str | None = None
    run_date: date | None = None
    manual_runs_left: int | None = None


# ------------------------------------------------------- dashboard, stats
class AgentDashboard(BaseModel):
    enabled: bool
    paused: bool
    last_shortlist_on: date | None
    today: date
    shortlisted_today: int
    queue: dict[str, int]
    pipeline: dict[str, int]
    manual_runs_left: int


class AgentActivityRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    kind: str
    item_id: int | None
    detail: dict[str, Any]
    created_at: datetime


class OutcomeGroup(BaseModel):
    group: str
    applied: int
    responded: int
    interviews: int
    response_rate: float | None
    interview_rate: float | None
    status: Literal["ok", "insufficient_data"]


class AgentOutcomes(BaseModel):
    min_sample: int
    by_role_family: list[OutcomeGroup]
    by_source: list[OutcomeGroup]
