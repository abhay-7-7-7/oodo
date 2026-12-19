from datetime import date, datetime, time
from decimal import Decimal
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, Field

from app.core.types import Money, ORMModel


# --- Machines ---
class MachineCreate(BaseModel):
    code: str = Field(min_length=1, max_length=40)
    type: Literal["tractor", "rotavator", "seed_drill", "combine_harvester", "straw_reaper"]
    status: Literal["available", "broken", "in_service"] = "available"
    engine_hours: Decimal = Field(ge=0, default=Decimal("0.00"))
    service_interval_hours: Decimal = Field(gt=0, default=Decimal("250.00"))
    last_service_at_hours: Decimal = Field(ge=0, default=Decimal("0.00"))
    purchase_date: date | None = None
    notes: str | None = None
    current_village_id: UUID | None = None
    location_note: str | None = None


class MachineUpdate(BaseModel):
    type: (
        Literal["tractor", "rotavator", "seed_drill", "combine_harvester", "straw_reaper"] | None
    ) = None
    status: Literal["available", "broken", "in_service"] | None = None
    engine_hours: Decimal | None = Field(default=None, ge=0)
    service_interval_hours: Decimal | None = Field(default=None, gt=0)
    last_service_at_hours: Decimal | None = Field(default=None, ge=0)
    purchase_date: date | None = None
    notes: str | None = None
    current_village_id: UUID | None = None
    location_note: str | None = None


class MachineOut(ORMModel):
    id: UUID
    code: str
    type: str
    status: str
    engine_hours: Decimal
    service_interval_hours: Decimal
    last_service_at_hours: Decimal
    purchase_date: date | None
    notes: str | None
    current_village_id: UUID | None = None
    location_note: str | None = None
    location_updated_at: datetime | None = None
    created_at: datetime
    updated_at: datetime


class MachineLocationUpdate(BaseModel):
    village_id: UUID
    note: str | None = None


class MachineServiceDueItem(BaseModel):
    machine_id: UUID
    code: str
    type: str
    engine_hours: Decimal
    last_service_at_hours: Decimal
    service_interval_hours: Decimal
    next_service_at_hours: Decimal
    remaining_hours: Decimal
    overdue: bool


# --- Operators ---
class OperatorCreate(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    phone: str = Field(min_length=8, max_length=20)
    email: str | None = None
    language: Literal["hi", "en"] = "hi"
    skills: list[str] = Field(default_factory=list)
    hourly_rate: Decimal = Field(ge=0, default=Decimal("150.00"))
    shift_start: time = Field(default=time(6, 0))
    shift_end: time = Field(default=time(20, 0))
    works_days: list[int] = Field(default_factory=lambda: [0, 1, 2, 3, 4, 5, 6])
    is_active: bool = True
    home_village_id: UUID | None = None


class OperatorUpdate(BaseModel):
    name: str | None = None
    skills: list[str] | None = None
    hourly_rate: Decimal | None = Field(default=None, ge=0)
    shift_start: time | None = None
    shift_end: time | None = None
    works_days: list[int] | None = None
    is_active: bool | None = None
    home_village_id: UUID | None = None


class OperatorOut(ORMModel):
    id: UUID
    user_id: UUID
    name: str
    phone: str
    skills: list[str]
    hourly_rate: Money
    shift_start: time
    shift_end: time
    works_days: list[int]
    is_active: bool
    home_village_id: UUID | None = None
    created_at: datetime
    updated_at: datetime


class OperatorLeaveCreate(BaseModel):
    from_date: date
    to_date: date
    reason: str | None = None


class OperatorLeaveOut(ORMModel):
    id: UUID
    operator_id: UUID
    from_date: date
    to_date: date
    reason: str | None
    created_at: datetime
    updated_at: datetime


class OperatorPayrollJobItem(BaseModel):
    job_id: UUID
    booking_id: UUID
    ended_at: datetime | None
    hours: Decimal


class OperatorPayrollResponse(BaseModel):
    operator_id: UUID
    operator_name: str
    from_date: date
    to_date: date
    hourly_rate: Money
    total_hours: Decimal
    total_pay: Money
    jobs: list[OperatorPayrollJobItem]


class OperatorPayrollPayRequest(BaseModel):
    from_date: date
    to_date: date
    note: str | None = None


# --- Tool Items ---
class ToolItemCreate(BaseModel):
    code: str = Field(min_length=1, max_length=40)
    type: Literal["sprayer", "pump"]
    condition: str = Field(default="good", max_length=40)
    status: Literal["in_store", "out", "repair"] = "in_store"


class ToolItemUpdate(BaseModel):
    condition: str | None = Field(default=None, max_length=40)
    status: Literal["in_store", "out", "repair"] | None = None


class ToolItemOut(ORMModel):
    id: UUID
    code: str
    type: str
    condition: str
    status: str
    created_at: datetime
    updated_at: datetime


# --- Fuel Logs ---
class FuelLogCreate(BaseModel):
    machine_id: UUID
    job_id: UUID | None = None
    litres: Decimal = Field(gt=0)
    amount: Decimal = Field(gt=0)
    meter_reading: Decimal = Field(ge=0)
    filled_at: datetime | None = None


class FuelLogOut(ORMModel):
    id: UUID
    machine_id: UUID
    job_id: UUID | None
    litres: Decimal
    amount: Money
    meter_reading: Decimal
    filled_at: datetime
    filled_by: UUID
    created_at: datetime
    updated_at: datetime


# --- Breakdowns ---
class BreakdownCreate(BaseModel):
    job_id: UUID | None = None
    description: str = Field(min_length=1)
    mechanic_id: UUID | None = None


class BreakdownResolveRequest(BaseModel):
    notes: str | None = None
    mechanic_id: UUID | None = None


class BreakdownOut(ORMModel):
    id: UUID
    machine_id: UUID
    job_id: UUID | None
    reported_by: UUID
    description: str
    reported_at: datetime
    mechanic_id: UUID | None
    resolved_at: datetime | None
    notes: str | None
    created_at: datetime
    updated_at: datetime


class BreakdownReportResponse(BaseModel):
    breakdown: BreakdownOut
    released_booking_ids: list[UUID]


# --- Service Logs & Spare Parts ---
class SparePartCreate(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    sku: str = Field(min_length=1, max_length=60)
    qty_on_hand: int = Field(ge=0, default=0)
    reorder_level: int = Field(ge=0, default=5)


class SparePartUpdate(BaseModel):
    name: str | None = None
    reorder_level: int | None = Field(default=None, ge=0)


class SparePartAdjustRequest(BaseModel):
    delta: int
    reason: str | None = None


class SparePartOut(ORMModel):
    id: UUID
    name: str
    sku: str
    qty_on_hand: int
    reorder_level: int
    created_at: datetime
    updated_at: datetime


class ServiceLogPartIn(BaseModel):
    spare_part_id: UUID
    qty_used: int = Field(ge=1)


class ServiceLogCreate(BaseModel):
    kind: Literal["service", "repair"]
    at_engine_hours: Decimal = Field(ge=0)
    cost: Decimal = Field(ge=0, default=Decimal("0.00"))
    notes: str | None = None
    performed_at: datetime | None = None
    parts: list[ServiceLogPartIn] = []


class ServiceLogOut(ORMModel):
    id: UUID
    machine_id: UUID
    kind: str
    at_engine_hours: Decimal
    cost: Money
    notes: str | None
    performed_at: datetime
    created_at: datetime
    updated_at: datetime
