from datetime import date, datetime
from decimal import Decimal
from typing import Any
from uuid import UUID

from pydantic import BaseModel, Field

from app.core.types import ORMModel


class BookingCreate(BaseModel):
    farmer_id: UUID
    field_id: UUID
    service_id: UUID
    group_id: UUID | None = None
    source: str = "phone"
    requested_date: date
    deadline: datetime | None = None
    preferred_window_start: datetime | None = None
    preferred_window_end: datetime | None = None
    notes: str | None = None


class BulkBookingItem(BaseModel):
    farmer_id: UUID
    field_id: UUID
    notes: str | None = None


class BulkBookingCreate(BaseModel):
    group_id: UUID | None = None
    service_id: UUID
    requested_date: date
    source: str = "phone"
    items: list[BulkBookingItem] = Field(min_length=1)


class BookingUpdate(BaseModel):
    requested_date: date | None = None
    deadline: datetime | None = None
    preferred_window_start: datetime | None = None
    preferred_window_end: datetime | None = None
    notes: str | None = None


class BookingCancelRequest(BaseModel):
    reason: str | None = None


class BookingScheduleRequest(BaseModel):
    start: datetime
    machine_ids: list[UUID] | None = None
    operator_id: UUID | None = None


class BookingOut(ORMModel):
    id: UUID
    farmer_id: UUID
    field_id: UUID
    service_id: UUID
    group_id: UUID | None
    source: str
    requested_date: date
    deadline: datetime | None = None
    preferred_window_start: datetime | None
    preferred_window_end: datetime | None
    area_acres: Decimal
    est_duration_minutes: int
    status: str
    notes: str | None
    created_by: UUID | None
    parent_booking_id: UUID | None
    created_at: datetime
    updated_at: datetime
    # Additive optional FairQueue fields (populated on /bookings/queue)
    score: float | None = None
    rank: int | None = None
    factors: dict[str, Any] | None = None
    flags: dict[str, Any] | None = None
    explanation: str | None = None
    explanation_hi: str | None = None
    urgency_source: str | None = None


class AllocationOut(BaseModel):
    id: UUID
    booking_id: UUID
    resource_type: str
    resource_id: UUID
    start: datetime
    end: datetime
    status: str


class BookingScheduleResponse(BaseModel):
    booking: BookingOut
    job_id: UUID
    allocations: list[AllocationOut]


class AvailableMachineOut(ORMModel):
    id: UUID
    code: str
    type: str
    engine_hours: Decimal
    travel_minutes_from_previous: float | None = None
    earliest_feasible_start: datetime | None = None


class AvailableOperatorOut(BaseModel):
    id: UUID
    name: str
    skills: list[str]
    travel_minutes_from_previous: float | None = None
    earliest_feasible_start: datetime | None = None


class AvailabilityResponse(BaseModel):
    service_id: UUID
    start: datetime
    end: datetime
    buffered_end: datetime
    free_machines: dict[str, list[AvailableMachineOut]]
    free_operators: list[AvailableOperatorOut]
    can_schedule: bool


class ScheduleBoardItem(BaseModel):
    allocation_id: UUID
    booking_id: UUID
    resource_type: str
    resource_id: UUID
    start: datetime
    end: datetime
    status: str
    booking_status: str
    farmer_id: UUID
    field_id: UUID
    service_id: UUID


class ImpactBookingSummary(BaseModel):
    id: UUID
    status: str
    service_id: UUID
    service_code: str
    service_name: str
    farmer_id: UUID
    farmer_name: str
    village_id: UUID
    village_name: str
    area_acres: Decimal
    entered_value: Decimal
    entered_unit: str
    requested_date: date
    est_duration_minutes: int
    est_amount: Decimal
    is_estimate: bool = True


class ImpactDisplacedBooking(BaseModel):
    booking_id: UUID
    farmer_name: str
    village_name: str
    old_rank: int
    new_rank: int


class ImpactFairQueueSummary(BaseModel):
    in_queue: bool
    rank: int | None = None
    queue_size: int
    score: float | None = None
    factors: dict[str, Any] = Field(default_factory=dict)
    urgency_source: str | None = None
    flags: dict[str, Any] = Field(default_factory=dict)
    displaced_count: int = 0
    displaced_top_5: list[ImpactDisplacedBooking] = Field(default_factory=list)


class ImpactNearestMachine(BaseModel):
    machine_id: UUID
    code: str
    type: str
    current_village_name: str | None = None
    travel_minutes: float
    feasible: bool
    earliest_feasible_start: datetime | None = None


class ImpactGeoRouteSummary(BaseModel):
    nearest_machines: list[ImpactNearestMachine] = Field(default_factory=list)
    depot_travel_minutes: float
    route: dict[str, Any] | None = None


class ImpactAgriPulseMetrics(BaseModel):
    known_acres: float
    expected_additional_acres: float
    shortage_days: int


class ImpactAgriPulseSummary(BaseModel):
    data_source: str
    village_status: str
    cumulative_mm: float
    threshold_mm: float
    expected_cross_date: date | None = None
    before: ImpactAgriPulseMetrics
    after: ImpactAgriPulseMetrics


class ImpactFieldProofSummary(BaseModel):
    billing_basis: str
    required_photo_categories: list[str]
    required_evidence: list[str]


class ImpactBillingLine(BaseModel):
    description: str
    formula: str
    qty: Decimal
    unit: str
    rate: Decimal
    amount: Decimal


class ImpactBillingSummary(BaseModel):
    lines: list[ImpactBillingLine]
    total: Decimal
    tax: Decimal = Decimal("0.00")
    group_rate_applied: bool
    group_name: str | None = None
    effective_rate: Decimal
    is_estimate: bool = True


class BookingImpactResponse(BaseModel):
    booking: ImpactBookingSummary
    fairqueue: ImpactFairQueueSummary
    georoute: ImpactGeoRouteSummary
    agripulse: ImpactAgriPulseSummary
    fieldproof: ImpactFieldProofSummary
    billing: ImpactBillingSummary
    notifications: list[dict[str, Any]]
    timeline: list[dict[str, Any]]
