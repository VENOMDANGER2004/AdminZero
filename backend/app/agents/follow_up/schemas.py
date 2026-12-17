from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field

Channel = Literal["whatsapp", "email"]


class FollowUpRequest(BaseModel):
    feature: str | None = Field(None, description="Only this feature, e.g. loyalty_program")
    account_manager: str | None = None
    city: str | None = None
    plan: str | None = None
    channel: Channel = "whatsapp"
    limit: int = Field(5, ge=1, le=10)
    use_llm: bool = True


class Check(BaseModel):
    name: str
    status: Literal["pass", "warn", "fail"]
    detail: str


class Draft(BaseModel):
    merchant_id: str
    business_name: str
    category: str
    city: str
    plan: str
    account_manager: str
    feature: str
    feature_label: str
    unused_features: list[str]
    orders_30d: int
    gmv_30d: float
    channel: Channel
    subject: str | None = None
    message: str
    written_by: Literal["llm", "template"]
    checks: list[Check]
    verdict: Literal["ready", "needs_edits"]


class FollowUpResult(BaseModel):
    run_id: str
    as_of: str
    drafts: list[Draft]
    matched: int
    skipped_new: int
    skipped_inactive: int
    fully_adopted: int
    llm_used: bool = False
    notes: list[str] = Field(default_factory=list)


class Decision(BaseModel):
    merchant_id: str
    feature: str
    channel: Channel = "whatsapp"
    subject: str | None = None
    message: str = Field(..., min_length=10, max_length=3000)
    decision: Literal["approve", "reject"]
    edited: bool = False


class DecisionResult(BaseModel):
    run_id: str
    status: Literal["queued", "rejected", "blocked"]
    message: str
    checks: list[Check]
    detail: str
