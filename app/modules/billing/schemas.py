from datetime import date, datetime
from decimal import Decimal
from typing import Any, Literal
from uuid import UUID

from pydantic import BaseModel, Field

from app.core.types import Money, ORMModel


class InvoiceLineOut(ORMModel):
    id: UUID
    description: str
    qty: Decimal
    unit: str
    rate: Money
    amount: Money


class InvoiceOut(ORMModel):
    id: UUID
    number: str
    farmer_id: UUID
    source_type: str
    source_id: UUID | None
    status: str
    subtotal: Money
    tax: Money
    total: Money
    paid: Money
    balance: Money
    issued_at: datetime
    due_date: date
    promised_date: date | None
    note: str | None
    fieldproof_record_id: UUID | None = None
    calc_breakdown: dict[str, Any] | None = None
    replaced_by_invoice_id: UUID | None = None
    lines: list[InvoiceLineOut] = []
    created_at: datetime
    updated_at: datetime


class InvoiceVoidRequest(BaseModel):
    reason: str = Field(min_length=1)


class InvoicePromiseRequest(BaseModel):
    date: date


class PaymentCreate(BaseModel):
    invoice_id: UUID
    amount: Decimal = Field(gt=0)
    method: Literal["cash", "upi", "bank", "other"]
    reference: str | None = None


class FarmerPaymentCreate(BaseModel):
    amount: Decimal = Field(gt=0)
    method: Literal["cash", "upi", "bank", "other"]
    reference: str | None = None


class PaymentReverseRequest(BaseModel):
    reason: str = Field(min_length=1)


class PaymentOut(ORMModel):
    id: UUID
    invoice_id: UUID
    farmer_id: UUID
    amount: Money
    method: str
    reference: str | None
    received_at: datetime
    received_by: UUID | None
    is_reversed: bool
    reversed_reason: str | None
    created_at: datetime
    updated_at: datetime


class FarmerPaymentAllocationResponse(BaseModel):
    farmer_id: UUID
    allocated_total: Money
    unallocated_amount: Money
    payments: list[PaymentOut]


class DueGroupItem(BaseModel):
    key_id: UUID
    key_name: str
    invoice_count: int
    total_balance: Money


class ReminderDueItem(BaseModel):
    invoice_id: UUID
    invoice_number: str
    farmer_id: UUID
    farmer_name: str
    farmer_phone: str
    balance: Money
    due_date: date
    promised_date: date | None
    reason: str
