from datetime import datetime
from decimal import Decimal
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, Field

from app.core.types import ORMModel


class JobStartRequest(BaseModel):
    start_meter: Decimal = Field(ge=0)


class JobDowntimeCreate(BaseModel):
    minutes: int = Field(gt=0)
    reason: Literal["stuck", "breakdown", "weather", "other"]
    note: str | None = None
    billable: bool = False


class JobDowntimeOut(ORMModel):
    id: UUID
    job_id: UUID
    minutes: int
    reason: str
    note: str | None
    billable: bool
    created_at: datetime
    updated_at: datetime


class JobCompleteRequest(BaseModel):
    end_meter: Decimal = Field(ge=0)
    area_done_acres: Decimal = Field(gt=0)


class JobConfirmRequest(BaseModel):
    accept: bool
    farmer_note: str | None = None


class JobResolveRequest(BaseModel):
    verified_area_acres: Decimal = Field(gt=0)
    billable_hours: Decimal = Field(ge=0)
    reason: str = Field(min_length=1)


class JobOut(ORMModel):
    id: UUID
    booking_id: UUID
    operator_id: UUID | None
    primary_machine_id: UUID | None
    started_at: datetime | None
    ended_at: datetime | None
    start_meter: Decimal | None
    end_meter: Decimal | None
    area_done_acres: Decimal | None
    photo_urls: list[str]
    status: str
    farmer_confirmed_at: datetime | None
    confirm_method: str | None
    farmer_note: str | None
    verified_area_acres: Decimal | None
    billable_hours: Decimal | None
    created_at: datetime
    updated_at: datetime


class JobVerificationResponse(BaseModel):
    job: JobOut
    invoice_id: UUID | None = None
    invoice_number: str | None = None
    followup_booking_id: UUID | None = None
