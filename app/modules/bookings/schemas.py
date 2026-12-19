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
