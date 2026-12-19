import csv
import io
import secrets
from datetime import timedelta
from decimal import ROUND_HALF_UP, Decimal
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.exceptions import NotFoundError, ValidationAppError
from app.core.time_utils import business_day_bounds_utc, now_utc, today_business
from app.core.types import quantize_money
from app.modules.billing.models import Invoice, Payment
from app.modules.billing.service import get_dues
from app.modules.bookings.models import Booking
from app.modules.fleet.models import Breakdown, FuelLog, Machine, ServiceLog
from app.modules.jobs.models import Job
from app.modules.master.models import Farmer, Field, Village
from app.modules.money.models import Expense
from app.modules.reports.models import ReportShare
from app.modules.reports.schemas import (
    DashboardSummaryResponse,
    MachineDashboardItem,
    PublicReportResponse,
    VillageDueDashboardItem,
)
from app.modules.tools.models import ToolRental


def _period_dates(period: str):
    today = today_business()
    if period == "today":
        return today, today
    if period == "week":
        return today - timedelta(days=6), today
    if period == "season":
        return today - timedelta(days=120), today
    raise ValidationAppError("period must be one of: today, week, season")


def get_dashboard_summary(db: Session, period: str = "today") -> DashboardSummaryResponse:
    from_date, to_date = _period_dates(period)
    start_utc, _ = business_day_bounds_utc(from_date)
    _, end_utc = business_day_bounds_utc(to_date)
    now = now_utc()

    total_bookings = (
        db.scalar(
            select(func.count(Booking.id)).where(
                Booking.requested_date >= from_date, Booking.requested_date <= to_date
            )
        )
        or 0
    )
    completed_jobs = (
        db.scalar(
            select(func.count(Job.id)).where(
                Job.status.in_(["completed", "confirmed", "verified"]),
                Job.ended_at >= start_utc,
                Job.ended_at < end_utc,
            )
        )
        or 0
    )
    revenue_billed = db.scalar(
        select(func.coalesce(func.sum(Invoice.total), 0)).where(
            Invoice.status != "void",
            Invoice.issued_at >= start_utc,
            Invoice.issued_at < end_utc,
        )
    ) or Decimal("0.00")
    payments_collected = db.scalar(
        select(func.coalesce(func.sum(Payment.amount), 0)).where(
            Payment.is_reversed.is_(False),
            Payment.received_at >= start_utc,
            Payment.received_at < end_utc,
        )
    ) or Decimal("0.00")
    total_dues = db.scalar(
        select(func.coalesce(func.sum(Invoice.balance), 0)).where(
            Invoice.status.in_(["issued", "partially_paid"]),
            Invoice.balance > 0,
        )
    ) or Decimal("0.00")
    total_expenses = db.scalar(
        select(func.coalesce(func.sum(Expense.amount), 0)).where(
            Expense.date >= from_date, Expense.date <= to_date
        )
    ) or Decimal("0.00")
    open_breakdowns = (
        db.scalar(select(func.count(Breakdown.id)).where(Breakdown.resolved_at.is_(None))) or 0
    )
    overdue_tools = (
        db.scalar(
            select(func.count(ToolRental.id)).where(
                ToolRental.returned_at.is_(None), ToolRental.due_at < now
            )
        )
        or 0
    )

    return DashboardSummaryResponse(
        period=period,
        from_date=from_date.isoformat(),
        to_date=to_date.isoformat(),
        total_bookings=int(total_bookings),
        completed_jobs=int(completed_jobs),
        revenue_billed=quantize_money(revenue_billed),
        payments_collected=quantize_money(payments_collected),
        total_dues=quantize_money(total_dues),
        total_expenses=quantize_money(total_expenses),
        open_breakdowns=int(open_breakdowns),
        overdue_tools=int(overdue_tools),
    )


def get_dashboard_machines(db: Session, period_days: int = 30) -> list[MachineDashboardItem]:
    machines = db.scalars(select(Machine).order_by(Machine.code.asc())).all()
    available_capacity_hours = Decimal(period_days * 14)  # 06:00-20:00 daily window

    # Pre-aggregate per machine
    fuel_by_m = dict(
        db.execute(
            select(FuelLog.machine_id, func.coalesce(func.sum(FuelLog.amount), 0)).group_by(
                FuelLog.machine_id
            )
        ).all()
    )
    svc_by_m = dict(
        db.execute(
            select(ServiceLog.machine_id, func.coalesce(func.sum(ServiceLog.cost), 0)).group_by(
                ServiceLog.machine_id
            )
        ).all()
    )
    exp_by_m = dict(
        db.execute(
            select(Expense.machine_id, func.coalesce(func.sum(Expense.amount), 0))
            .where(Expense.machine_id.is_not(None))
            .group_by(Expense.machine_id)
        ).all()
    )
    rev_by_m = dict(
        db.execute(
            select(Job.primary_machine_id, func.coalesce(func.sum(Invoice.total), 0))
            .join(Invoice, (Invoice.source_type == "job") & (Invoice.source_id == Job.id))
            .where(Job.primary_machine_id.is_not(None), Invoice.status != "void")
            .group_by(Job.primary_machine_id)
        ).all()
    )
    hrs_by_m = dict(
        db.execute(
            select(Job.primary_machine_id, func.coalesce(func.sum(Job.billable_hours), 0))
            .where(Job.primary_machine_id.is_not(None), Job.billable_hours.is_not(None))
            .group_by(Job.primary_machine_id)
        ).all()
    )

    items: list[MachineDashboardItem] = []
    for m in machines:
        rev = quantize_money(rev_by_m.get(m.id, Decimal("0.00")))
        cost = quantize_money(
            Decimal(str(fuel_by_m.get(m.id, 0)))
            + Decimal(str(svc_by_m.get(m.id, 0)))
            + Decimal(str(exp_by_m.get(m.id, 0)))
        )
        hrs = Decimal(str(hrs_by_m.get(m.id, 0))).quantize(Decimal("0.01"))
        util = min(
            Decimal("100.00"),
            (hrs / available_capacity_hours * Decimal("100")).quantize(
                Decimal("0.01"), rounding=ROUND_HALF_UP
            ),
        )
        items.append(
            MachineDashboardItem(
                machine_id=m.id,
                code=m.code,
                type=m.type,
                status=m.status,
                revenue=rev,
                running_cost=cost,
                hours_worked=hrs,
                utilisation_pct=util,
            )
        )
    return items


def get_dashboard_dues_by_village(db: Session) -> list[VillageDueDashboardItem]:
    dues = get_dues(db, group_by="village")
    return [
        VillageDueDashboardItem(
            village_id=d.key_id,
            village_name=d.key_name,
            invoice_count=d.invoice_count,
            total_balance=d.total_balance,
        )
        for d in dues
    ]


def create_report_share(db: Session, scope: str, expires_in_hours: int = 72) -> ReportShare:
    token = secrets.token_urlsafe(24)
    share = ReportShare(
        token=token,
        scope=scope,
        expires_at=now_utc() + timedelta(hours=expires_in_hours),
    )
    db.add(share)
    db.commit()
    db.refresh(share)
    return share


def get_public_report(db: Session, token: str) -> PublicReportResponse:
    share = db.scalar(select(ReportShare).where(ReportShare.token == token))
    if share is None or share.expires_at < now_utc():
        raise NotFoundError("Report share token not found or expired")

    data: Any
    if share.scope == "summary":
        data = get_dashboard_summary(db, period="season").model_dump(mode="json")
    elif share.scope == "machines":
        data = [i.model_dump(mode="json") for i in get_dashboard_machines(db)]
    elif share.scope == "dues-by-village":
        data = [i.model_dump(mode="json") for i in get_dashboard_dues_by_village(db)]
    else:
        data = get_dashboard_summary(db, period="week").model_dump(mode="json")

    return PublicReportResponse(
        scope=share.scope,
        generated_at=now_utc(),
        data=data,
    )


def export_dataset_csv(db: Session, dataset: str) -> str:
    buf = io.StringIO()
    writer = csv.writer(buf)

    if dataset == "villages":
        writer.writerow(["id", "name", "district", "lat", "lng", "bigha_to_acre"])
        for v in db.scalars(select(Village).order_by(Village.name.asc())).all():
            writer.writerow([v.id, v.name, v.district, v.lat, v.lng, v.bigha_to_acre])
    elif dataset == "farmers":
        from app.modules.auth.models import User

        writer.writerow(["id", "name", "phone", "village_id", "group_id", "created_via"])
        for f, u in db.execute(select(Farmer, User).join(User, Farmer.user_id == User.id)).all():
            writer.writerow([f.id, u.name, u.phone, f.village_id, f.group_id, f.created_via])
    elif dataset == "fields":
        writer.writerow(
            [
                "id",
                "farmer_id",
                "village_id",
                "name",
                "area_acres",
                "entered_value",
                "entered_unit",
                "crop",
            ]
        )
        for f in db.scalars(select(Field)).all():
            writer.writerow(
                [
                    f.id,
                    f.farmer_id,
                    f.village_id,
                    f.name,
                    f.area_acres,
                    f.entered_value,
                    f.entered_unit,
                    f.crop,
                ]
            )
    elif dataset == "bookings":
        writer.writerow(
            [
                "id",
                "farmer_id",
                "field_id",
                "service_id",
                "requested_date",
                "area_acres",
                "status",
                "source",
            ]
        )
        for b in db.scalars(select(Booking).order_by(Booking.created_at.desc())).all():
            writer.writerow(
                [
                    b.id,
                    b.farmer_id,
                    b.field_id,
                    b.service_id,
                    b.requested_date,
                    b.area_acres,
                    b.status,
                    b.source,
                ]
            )
    elif dataset == "invoices":
        writer.writerow(
            [
                "id",
                "number",
                "farmer_id",
                "source_type",
                "status",
                "subtotal",
                "tax",
                "total",
                "paid",
                "balance",
                "due_date",
            ]
        )
        for i in db.scalars(select(Invoice).order_by(Invoice.issued_at.desc())).all():
            writer.writerow(
                [
                    i.id,
                    i.number,
                    i.farmer_id,
                    i.source_type,
                    i.status,
                    i.subtotal,
                    i.tax,
                    i.total,
                    i.paid,
                    i.balance,
                    i.due_date,
                ]
            )
    elif dataset == "payments":
        writer.writerow(
            [
                "id",
                "invoice_id",
                "farmer_id",
                "amount",
                "method",
                "reference",
                "received_at",
                "is_reversed",
            ]
        )
        for p in db.scalars(select(Payment).order_by(Payment.received_at.desc())).all():
            writer.writerow(
                [
                    p.id,
                    p.invoice_id,
                    p.farmer_id,
                    p.amount,
                    p.method,
                    p.reference,
                    p.received_at,
                    p.is_reversed,
                ]
            )
    elif dataset == "expenses":
        writer.writerow(["id", "category", "machine_id", "amount", "date", "note"])
        for e in db.scalars(select(Expense).order_by(Expense.date.desc())).all():
            writer.writerow([e.id, e.category, e.machine_id, e.amount, e.date, e.note])
    elif dataset == "machines":
        writer.writerow(
            [
                "id",
                "code",
                "type",
                "status",
                "engine_hours",
                "service_interval_hours",
                "last_service_at_hours",
            ]
        )
        for m in db.scalars(select(Machine).order_by(Machine.code.asc())).all():
            writer.writerow(
                [
                    m.id,
                    m.code,
                    m.type,
                    m.status,
                    m.engine_hours,
                    m.service_interval_hours,
                    m.last_service_at_hours,
                ]
            )
    else:
        raise NotFoundError(
            f"Unknown export dataset '{dataset}'. Supported: villages, farmers, fields, "
            "bookings, invoices, payments, expenses, machines"
        )
    return buf.getvalue()
