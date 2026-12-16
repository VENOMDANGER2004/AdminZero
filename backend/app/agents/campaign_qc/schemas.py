"""Input and output models for the Campaign QC Agent."""

from __future__ import annotations

from datetime import date
from enum import Enum
from typing import Literal

from pydantic import BaseModel, Field, model_validator


class Channel(str, Enum):
    sms = "sms"
    whatsapp = "whatsapp"
    email = "email"


class DiscountType(str, Enum):
    none = "none"
    percent = "percent"
    flat = "flat"


class CampaignInput(BaseModel):
    merchant_name: str = Field(..., min_length=1, max_length=120)
    channel: Channel
    message: str = Field(..., min_length=1, max_length=5000)
    subject: str | None = Field(None, max_length=300, description="Email subject line")

    discount_type: DiscountType = DiscountType.none
    discount_value: float | None = Field(None, ge=0)
    original_price: float | None = Field(None, ge=0)
    final_price: float | None = Field(None, ge=0)
    promo_code: str | None = Field(None, max_length=40)

    start_date: date | None = None
    end_date: date | None = None

    run_llm_review: bool = True

    @model_validator(mode="after")
    def _clean(self) -> "CampaignInput":
        if self.promo_code is not None:
            self.promo_code = self.promo_code.strip() or None
        if self.subject is not None:
            self.subject = self.subject.strip() or None
        return self


Status = Literal["pass", "warn", "fail"]


class CheckResult(BaseModel):
    id: str
    name: str
    status: Status
    detail: str
    fix: str | None = None


class LLMReview(BaseModel):
    summary: str = ""
    issues: list[str] = Field(default_factory=list)
    suggested_subject: str | None = None
    suggested_copy: str | None = None


class QCReport(BaseModel):
    run_id: str
    verdict: Literal["approved", "needs_review", "blocked"]
    score: int
    counts: dict[str, int]
    checks: list[CheckResult]
    llm_review: LLMReview | None = None
    llm_used: bool = False
    notes: list[str] = Field(default_factory=list)
