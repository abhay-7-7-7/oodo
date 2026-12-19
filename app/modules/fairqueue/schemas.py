import datetime as dt
from decimal import Decimal
from typing import Any, Literal
from uuid import UUID

from pydantic import BaseModel, Field

from app.core.types import ORMModel


class FactorDetailOut(BaseModel):
    raw: float | None = None
    normalised: float
    weight: float
    contribution: float
    source: str | None = None


class FairQueueFlagsOut(BaseModel):
    at_risk: bool
    starvation_guard: bool
    override: str | None = None


class FairQueueOverrideBrief(BaseModel):
    override_id: UUID
    action: str
    reason: str
    created_by: str
    created_at: dt.datetime
    expires_at: dt.datetime | None = None


class FairQueueEntryOut(BaseModel):
    booking_id: UUID
    short_code: str
    farmer_id: UUID
    farmer_name: str
    village_id: UUID
    village_name: str
    service_id: UUID
    service_name: str
    group_id: UUID | None = None
    requested_date: dt.date
    deadline: dt.datetime | None = None
    rank: int
    score: float
    wait_hours: float
    laxity_hours: float | None = None
    served_jobs: int
    factors: dict[str, FactorDetailOut]
    flags: FairQueueFlagsOut
    override: FairQueueOverrideBrief | None = None
    explanation: str
    explanation_hi: str
    urgency_source: str = "crop_window"


class FairQueueListResponse(BaseModel):
    config_version: int
    queue_size: int
    computed_at: dt.datetime
    items: list[FairQueueEntryOut]


class WhyNotHigherOut(BaseModel):
    above_booking_id: UUID
    above_rank: int
    above_score: float
    score_gap: float
    factor_diffs: dict[str, float]
    summary: str


class FairQueueExplainResponse(BaseModel):
    config_version: int
    queue_size: int
    entry: FairQueueEntryOut
    why_not_higher: WhyNotHigherOut | None = None


class FairQueueCompareResponse(BaseModel):
    config_version: int
    a: FairQueueEntryOut
    b: FairQueueEntryOut
    score_diff_a_minus_b: float
    factor_diffs_a_minus_b: dict[str, float]
    winner_booking_id: UUID
    winning_factors: list[str]


class FairQueueSimulateRequest(BaseModel):
    weights: dict[str, float] | None = None
    params: dict[str, Any] | None = None
    service_id: UUID | None = None


class SimulateEntryOut(BaseModel):
    booking_id: UUID
    village_name: str
    service_name: str
    active_rank: int
    simulated_rank: int
    rank_delta: int  # positive means moved UP
    active_score: float
    simulated_score: float
    flags: FairQueueFlagsOut
    urgency_source: str = "crop_window"


class FairQueueSimulateResponse(BaseModel):
    active_config_version: int
    candidate_weights: dict[str, float]
    candidate_params: dict[str, Any]
    items: list[SimulateEntryOut]


class FairQueueConfigOut(ORMModel):
    id: UUID
    version: int
    weights: dict[str, float]
    params: dict[str, Any]
    is_active: bool
    created_by: UUID | None
    created_at: dt.datetime
    note: str | None


class FairQueueConfigUpdateRequest(BaseModel):
    weights: dict[str, float]
    params: dict[str, Any] | None = None
    note: str | None = None


class OverrideCreateRequest(BaseModel):
    booking_id: UUID
    action: Literal["pin_top", "demote"]
    reason: str = Field(min_length=10)
    expires_at: dt.datetime | None = None


class OverrideRevokeRequest(BaseModel):
    reason: str = Field(min_length=5)


class OverrideOut(ORMModel):
    id: UUID
    booking_id: UUID
    action: str
    reason: str
    created_by: UUID | None
    created_at: dt.datetime
    expires_at: dt.datetime | None
    revoked_at: dt.datetime | None
    revoked_by: UUID | None
    revoke_reason: str | None


class AllocateNextRequest(BaseModel):
    service_id: UUID | None = None
    date: dt.date | None = None
    max_bookings: int = Field(default=10, ge=1, le=200)
    dry_run: bool = False


class AllocateNextItemResult(BaseModel):
    booking_id: UUID
    rank: int
    score: float
    outcome: Literal["scheduled", "skipped"]
    skip_reason: str | None = None
    slot_start: dt.datetime | None = None
    slot_end: dt.datetime | None = None
    job_id: UUID | None = None
    resource_ids: list[UUID] = []


class AllocateNextResponse(BaseModel):
    config_version: int
    dry_run: bool
    scheduled_count: int
    skipped_count: int
    results: list[AllocateNextItemResult]


class FairQueueDecisionOut(ORMModel):
    id: UUID
    booking_id: UUID
    config_version: int
    score: Decimal
    factors: dict[str, Any]
    rank: int
    queue_size: int
    decided_at: dt.datetime
    outcome: str
    skip_reason: str | None


class FarmerPositionItem(BaseModel):
    booking_id: UUID
    short_code: str
    service_name: str
    requested_date: dt.date
    rank: int
    queue_size: int
    explanation: str
    explanation_hi: str
    urgency_source: str = "crop_window"
    flags: FairQueueFlagsOut


class PublicQueueItem(BaseModel):
    short_code: str
    village_name: str
    service_name: str
    requested_date: dt.date
    rank: int
    approx_wait_hours: int
    reason: str
    starvation_guard: bool
    override: bool


class PublicQueueResponse(BaseModel):
    generated_at: dt.datetime
    queue_size: int
    items: list[PublicQueueItem]
