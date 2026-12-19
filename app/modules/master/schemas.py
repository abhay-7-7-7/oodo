from datetime import date, datetime
from decimal import Decimal
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, Field

from app.core.types import Money, ORMModel


# --- Villages ---
class VillageCreate(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    district: str = Field(default="Indore", max_length=120)
    lat: Decimal
    lng: Decimal
    bigha_to_acre: Decimal = Field(gt=0)


class VillageUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=120)
    district: str | None = None
    lat: Decimal | None = None
    lng: Decimal | None = None
    bigha_to_acre: Decimal | None = Field(default=None, gt=0)


class VillageOut(ORMModel):
    id: UUID
    name: str
    district: str
    lat: Decimal
    lng: Decimal
    bigha_to_acre: Decimal
    is_depot: bool = False
    created_at: datetime
    updated_at: datetime


# --- Farmer Groups ---
class FarmerGroupCreate(BaseModel):
    name: str = Field(min_length=1, max_length=160)
    village_id: UUID
    sarpanch_farmer_id: UUID | None = None


class FarmerGroupUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=160)
    village_id: UUID | None = None
    sarpanch_farmer_id: UUID | None = None


class GroupRateUpsert(BaseModel):
    service_id: UUID
    rate: Decimal = Field(gt=0)


class GroupRateOut(ORMModel):
    id: UUID
    group_id: UUID
    service_id: UUID
    rate: Money
    created_at: datetime
    updated_at: datetime


class FarmerGroupOut(ORMModel):
    id: UUID
    name: str
    village_id: UUID
    sarpanch_farmer_id: UUID | None
    rates: list[GroupRateOut] = []
    created_at: datetime
    updated_at: datetime


# --- Farmers ---
class FarmerCreate(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    phone: str = Field(min_length=8, max_length=20)
    village_id: UUID
    group_id: UUID | None = None
    address_note: str | None = None
    created_via: Literal["app", "phone", "walk_in"] = "phone"
    language: Literal["hi", "en"] = "hi"


class FarmerUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=120)
    village_id: UUID | None = None
    group_id: UUID | None = None
    address_note: str | None = None
    language: Literal["hi", "en"] | None = None


class FarmerOut(ORMModel):
    id: UUID
    user_id: UUID
    name: str
    phone: str
    language: str
    village_id: UUID
    group_id: UUID | None
    address_note: str | None
    created_via: str
    created_at: datetime
    updated_at: datetime


class FarmerHistoryItem(BaseModel):
    booking_id: UUID
    service_id: UUID
    service_name: str
    field_id: UUID
    requested_date: date
    status: str
    area_acres: Decimal
    job_status: str | None = None
    invoice_id: UUID | None = None
    invoice_number: str | None = None
    invoice_total: Money | None = None
    invoice_balance: Money | None = None


class FarmerLedgerEntry(BaseModel):
    kind: Literal["invoice", "payment"]
    id: UUID
    reference: str
    date: datetime
    debit: Money
    credit: Money
    status: str
    note: str | None = None


class FarmerLedgerResponse(BaseModel):
    farmer_id: UUID
    total_billed: Money
    total_paid: Money
    balance: Money
    entries: list[FarmerLedgerEntry]


# --- Fields ---
class FieldCreate(BaseModel):
    farmer_id: UUID
    village_id: UUID | None = None
    name: str = Field(min_length=1, max_length=120)
    entered_value: Decimal = Field(gt=0)
    entered_unit: Literal["acre", "bigha"]
    crop: Literal["soybean", "wheat", "other"] = "soybean"
    lat: Decimal | None = None
    lng: Decimal | None = None


class FieldUpdate(BaseModel):
    village_id: UUID | None = None
    name: str | None = Field(default=None, min_length=1, max_length=120)
    entered_value: Decimal | None = Field(default=None, gt=0)
    entered_unit: Literal["acre", "bigha"] | None = None
    crop: Literal["soybean", "wheat", "other"] | None = None
    lat: Decimal | None = None
    lng: Decimal | None = None


class FieldOut(ORMModel):
    id: UUID
    farmer_id: UUID
    village_id: UUID
    name: str
    area_acres: Decimal
    entered_value: Decimal
    entered_unit: str
    crop: str
    lat: Decimal | None
    lng: Decimal | None
    created_at: datetime
    updated_at: datetime


# --- Services ---
class ServiceRequirementIn(BaseModel):
    machine_type: str = Field(min_length=1, max_length=30)
    qty: int = Field(ge=1, default=1)


class ServiceRequirementOut(ORMModel):
    id: UUID
    machine_type: str
    qty: int


class ServiceCreate(BaseModel):
    code: str = Field(min_length=1, max_length=50)
    name: str = Field(min_length=1, max_length=120)
    billing_basis: Literal["hour", "acre", "day"]
    rate: Decimal = Field(gt=0)
    throughput_acres_per_hour: Decimal = Field(gt=0, default=Decimal("1.00"))
    needs_operator: bool = True
    active: bool = True
    requirements: list[ServiceRequirementIn] = []


class ServiceUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=120)
    billing_basis: Literal["hour", "acre", "day"] | None = None
    rate: Decimal | None = Field(default=None, gt=0)
    throughput_acres_per_hour: Decimal | None = Field(default=None, gt=0)
    needs_operator: bool | None = None
    active: bool | None = None
    requirements: list[ServiceRequirementIn] | None = None


class ServiceOut(ORMModel):
    id: UUID
    code: str
    name: str
    billing_basis: str
    rate: Money
    throughput_acres_per_hour: Decimal
    needs_operator: bool
    active: bool
    requirements: list[ServiceRequirementOut] = []
    created_at: datetime
    updated_at: datetime
