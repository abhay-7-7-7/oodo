from datetime import date, datetime
from decimal import Decimal
from typing import Any, Literal
from uuid import UUID

from app.core.types import Money, ORMModel
from pydantic import BaseModel, Field

EvidenceCategory = Literal["meter_start", "meter_end", "field_after", "other"]


class EvidenceUploadOut(BaseModel):
    id: int
    job_id: UUID
    category: str
    sha256: str
    size_bytes: int
    mime: str
    url: str
    gps_lat: Decimal | None = None
    gps_lng: Decimal | None = None
    gps_accuracy_m: Decimal | None = None
    captured_at_client: datetime | None = None
    uploaded_at: datetime
    duplicate_of_evidence_id: int | None = None
    duplicate_of_job_id: UUID | None = None


class JobRecordOut(ORMModel):
    id: UUID
    job_id: UUID
    version: int
    kind: str
    recorded_by: UUID
    recorded_by_role: str
    recorded_at: datetime
    client_recorded_at: datetime | None = None
    client_record_id: str | None = None
    start_meter: Decimal
    end_meter: Decimal
    area_acres: Decimal
    boundary_points: list[dict[str, Any]] | None = None
    gps_start: dict[str, Any] | None = None
    gps_end: dict[str, Any] | None = None
    evidence_ids: list[int]
    notes: str | None = None
    reason: str | None = None
    supersedes_id: UUID | None = None
    flags: list[dict[str, Any]]
    derived: dict[str, Any]
    content_hash: str
    prev_hash: str
    hash: str


class JobRecordVersionSummary(BaseModel):
    id: UUID
    version: int
    kind: str
    recorded_by_role: str
    recorded_at: datetime
    hash: str
    flag_count: int
    has_critical_flag: bool


class JobEventOut(ORMModel):
    id: UUID
    job_id: UUID
    seq: int
    event_type: str
    actor_id: UUID | None
    actor_role: str
    at: datetime
    client_at: datetime | None = None
    payload: dict[str, Any]
    record_id: UUID | None = None
    prev_hash: str
    hash: str


class ChainVerifyOut(BaseModel):
    valid: bool
    length: int
    head_hash: str
    broken_at_seq: int | None = None
    checked_at: datetime


class VerificationSummary(BaseModel):
    status: Literal["pending", "awaiting_farmer", "needs_review", "disputed", "verified"]
    verified_hours: Decimal | None = None
    verified_acres: Decimal | None = None
    verified_at: datetime | None = None
    basis: str


class ConfirmationSummary(BaseModel):
    state: Literal["none", "current", "stale"]
    at: datetime | None = None
    bound_hash: str | None = None


class CalcLinePreview(BaseModel):
    description: str
    formula: str
    inputs: dict[str, str]
    amount: Money


class CalcPreview(BaseModel):
    lines: list[CalcLinePreview]
    total: Money
    is_preview: bool


class InvoiceBriefOut(BaseModel):
    id: UUID
    number: str
    total: Money


class FieldProofJobDetailResponse(BaseModel):
    job: dict[str, Any]
    current_record: JobRecordOut | None = None
    versions: list[JobRecordVersionSummary]
    verification: VerificationSummary
    confirmation: ConfirmationSummary
    chain: ChainVerifyOut
    invoice: InvoiceBriefOut | None = None
    calc: CalcPreview | None = None


class AmendFieldsIn(BaseModel):
    start_meter: Decimal | None = Field(default=None, ge=0)
    end_meter: Decimal | None = Field(default=None, ge=0)
    area_acres: Decimal | None = Field(default=None, gt=0)
    boundary_points: list[dict[str, Any]] | None = None
    gps_end: dict[str, Any] | None = None
    evidence_ids: list[int] | None = None
    notes: str | None = None


class JobAmendRequest(BaseModel):
    fields: AmendFieldsIn
    reason: str = Field(min_length=10)
    client_record_id: str | None = None
    client_at: datetime | None = None


class StaffReviewAdjusted(BaseModel):
    area_acres: Decimal | None = Field(default=None, gt=0)
    end_meter: Decimal | None = Field(default=None, ge=0)


class RecordReviewRequest(BaseModel):
    decision: Literal["approve", "adjust", "reject"]
    adjusted: StaffReviewAdjusted | None = None
    reason: str = Field(min_length=1)


class AdjustBillingRequest(BaseModel):
    reason: str = Field(min_length=5)


class RecordDiffResponse(BaseModel):
    job_id: UUID
    from_version: int
    to_version: int
    changes: dict[str, dict[str, Any]]


class ReviewQueueItem(BaseModel):
    job_id: UUID
    booking_id: UUID
    status: str
    record_id: UUID | None = None
    record_version: int | None = None
    farmer_name: str
    service_name: str
    village_name: str
    flags: list[dict[str, Any]]
    updated_at: datetime


class FieldProofStatsOut(BaseModel):
    chains_checked: int
    chains_valid: int
    flagged_by_code: dict[str, int]
    review_queue_size: int
    jobs_verified_7d: int


class AnchorOut(ORMModel):
    date: date
    merkle_root: str
    leaf_count: int
    leaves: list[dict[str, Any]]
    computed_at: datetime
    notified_at: datetime | None = None


class AnchorProofResponse(BaseModel):
    date: date
    job_id: UUID
    leaf_hash: str
    merkle_root: str
    proof: list[list[str]]
    valid: bool


class AnchorVerifyResponse(BaseModel):
    date: date
    stored_root: str
    recomputed_root: str
    valid: bool
    leaf_count: int


class FieldProofSettingsUpdate(BaseModel):
    values: dict[str, Any]
