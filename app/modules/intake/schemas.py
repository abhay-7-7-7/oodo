from datetime import date, datetime
from decimal import Decimal
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, Field

from app.core.types import ORMModel


class InboundRequestCreate(BaseModel):
    channel: Literal["call", "missed_call", "whatsapp_text", "whatsapp_voice", "walk_in", "app"]
    phone: str = Field(min_length=8, max_length=20)
    farmer_id: UUID | None = None
    note: str | None = None
    media_url: str | None = None


class InboundRequestConvert(BaseModel):
    farmer_name: str | None = None
    village_id: UUID | None = None
    field_id: UUID | None = None
    field_name: str | None = None
    entered_value: Decimal | None = Field(default=None, gt=0)
    entered_unit: Literal["acre", "bigha"] | None = None
    crop: Literal["soybean", "wheat", "other"] = "soybean"
    service_id: UUID
    requested_date: date
    preferred_window_start: datetime | None = None
    preferred_window_end: datetime | None = None
    notes: str | None = None


class InboundRequestOut(ORMModel):
    id: UUID
    channel: str
    phone: str
    farmer_id: UUID | None
    note: str | None
    media_url: str | None
    status: str
    booking_id: UUID | None
    created_at: datetime
    updated_at: datetime


class InboundConvertResponse(BaseModel):
    inbound_request: InboundRequestOut
    farmer_id: UUID
    booking_id: UUID
