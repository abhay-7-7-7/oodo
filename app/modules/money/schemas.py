import datetime as dt
from decimal import Decimal
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, Field

from app.core.types import Money, ORMModel


# --- Expenses ---
class ExpenseCreate(BaseModel):
    category: Literal["diesel", "maintenance", "operator_pay", "emi", "spare_parts", "other"]
    machine_id: UUID | None = None
    amount: Decimal = Field(gt=0)
    date: dt.date
    note: str | None = None


class ExpenseUpdate(BaseModel):
    category: (
        Literal["diesel", "maintenance", "operator_pay", "emi", "spare_parts", "other"] | None
    ) = None
    machine_id: UUID | None = None
    amount: Decimal | None = Field(default=None, gt=0)
    date: dt.date | None = None
    note: str | None = None


class ExpenseOut(ORMModel):
    id: UUID
    category: str
    machine_id: UUID | None
    amount: Money
    date: dt.date
    note: str | None
    created_at: dt.datetime
    updated_at: dt.datetime


# --- Loans ---
class LoanCreate(BaseModel):
    machine_id: UUID | None = None
    lender: str = Field(min_length=1, max_length=160)
    principal: Decimal = Field(gt=0)
    emi_amount: Decimal = Field(gt=0)
    due_day: int = Field(ge=1, le=31)
    emis_remaining: int = Field(ge=0)


class LoanUpdate(BaseModel):
    lender: str | None = None
    emi_amount: Decimal | None = Field(default=None, gt=0)
    due_day: int | None = Field(default=None, ge=1, le=31)
    emis_remaining: int | None = Field(default=None, ge=0)


class LoanPayRequest(BaseModel):
    amount: Decimal = Field(gt=0)
    paid_on: dt.date | None = None
    reference: str | None = None
    note: str | None = None


class LoanPaymentOut(ORMModel):
    id: UUID
    loan_id: UUID
    amount: Money
    paid_on: dt.date
    reference: str | None
    note: str | None
    created_at: dt.datetime
    updated_at: dt.datetime


class LoanOut(ORMModel):
    id: UUID
    machine_id: UUID | None
    lender: str
    principal: Money
    emi_amount: Money
    due_day: int
    emis_remaining: int
    created_at: dt.datetime
    updated_at: dt.datetime


# --- Subsidies ---
class SubsidyCreate(BaseModel):
    machine_id: UUID
    scheme: str = Field(min_length=1, max_length=160)
    claim_pct: Decimal = Field(gt=0, le=100, default=Decimal("40.00"))
    eligible_amount: Decimal = Field(gt=0)
    status: Literal["not_filed", "filed", "approved", "received"] = "not_filed"
    filed_on: dt.date | None = None
    received_on: dt.date | None = None
    received_amount: Decimal | None = Field(default=None, ge=0)


class SubsidyUpdate(BaseModel):
    status: Literal["not_filed", "filed", "approved", "received"] | None = None
    filed_on: dt.date | None = None
    received_on: dt.date | None = None
    received_amount: Decimal | None = Field(default=None, ge=0)


class SubsidyOut(ORMModel):
    id: UUID
    machine_id: UUID
    scheme: str
    claim_pct: Decimal
    eligible_amount: Money
    status: str
    filed_on: dt.date | None
    received_on: dt.date | None
    received_amount: Money | None
    created_at: dt.datetime
    updated_at: dt.datetime
