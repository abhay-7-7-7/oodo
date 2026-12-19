from datetime import datetime
from decimal import Decimal
from typing import Any
from uuid import UUID

from pydantic import BaseModel, Field

from app.core.types import Money


class DashboardSummaryResponse(BaseModel):
    period: str
    from_date: str
    to_date: str
    total_bookings: int
    completed_jobs: int
    revenue_billed: Money
    payments_collected: Money
    total_dues: Money
    total_expenses: Money
    open_breakdowns: int
    overdue_tools: int


class MachineDashboardItem(BaseModel):
    machine_id: UUID
    code: str
    type: str
    status: str
    revenue: Money
    running_cost: Money
    hours_worked: Decimal
    utilisation_pct: Decimal


class VillageDueDashboardItem(BaseModel):
    village_id: UUID
    village_name: str
    invoice_count: int
    total_balance: Money


class ReportShareCreate(BaseModel):
    scope: str = Field(min_length=1, max_length=60)
    expires_in_hours: int = Field(default=72, ge=1, le=720)


class ReportShareOut(BaseModel):
    token: str
    scope: str
    expires_at: datetime


class PublicReportResponse(BaseModel):
    scope: str
    generated_at: datetime
    data: Any
