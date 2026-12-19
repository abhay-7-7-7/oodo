from datetime import datetime
from decimal import Decimal
from uuid import UUID

from pydantic import BaseModel, Field

from app.core.types import Money, ORMModel


class ToolCheckoutRequest(BaseModel):
    tool_item_id: UUID
    farmer_id: UUID
    due_at: datetime
    out_condition: str = Field(default="good", max_length=40)
    notes: str | None = None


class ToolReturnRequest(BaseModel):
    in_condition: str = Field(min_length=1, max_length=40)
    damage_deduction: Decimal = Field(ge=0, default=Decimal("0.00"))
    returned_at: datetime | None = None
    notes: str | None = None


class ToolRentalOut(ORMModel):
    id: UUID
    tool_item_id: UUID
    farmer_id: UUID
    checked_out_at: datetime
    due_at: datetime
    returned_at: datetime | None
    out_condition: str
    in_condition: str | None
    deposit_amount: Money
    damage_deduction: Money
    late_days: int
    late_fee: Money
    deposit_refunded: Money
    notes: str | None
    created_at: datetime
    updated_at: datetime


class ToolReturnResponse(BaseModel):
    rental: ToolRentalOut
    late_fee_invoice_id: UUID | None = None
    late_fee_invoice_number: str | None = None
