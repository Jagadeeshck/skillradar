from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field, model_validator

Verdict = Literal["good", "bad"]
Reason = Literal["wrong_seniority", "wrong_domain", "wrong_skills", "wrong_location", "other"]


class FitFeedbackWrite(BaseModel):
    verdict: Verdict
    reason: Reason | None = Field(default=None, description="Why the job is not a fit; ignored for a good verdict")

    @model_validator(mode="after")
    def _good_has_no_reason(self) -> FitFeedbackWrite:
        if self.verdict == "good":
            self.reason = None
        return self


class FitFeedbackItem(BaseModel):
    job_id: int
    verdict: Verdict
    reason: Reason | None = None


class FitFeedbackList(BaseModel):
    items: list[FitFeedbackItem]


class FeedbackExportCell(BaseModel):
    verdict: Verdict
    reason: str
    role_family: str
    seniority: str
    votes: int


class FeedbackExport(BaseModel):
    k_anonymity: int
    suppressed_cells: int
    items: list[FeedbackExportCell]
