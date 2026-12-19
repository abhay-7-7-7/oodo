from datetime import timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.strategies import Strategies
from app.core.time_utils import now_utc, to_business_tz, today_business
from app.modules.auth.models import User, UserRole
from app.modules.billing.models import Invoice
from app.modules.bookings.models import Booking, BookingAllocation
from app.modules.fleet.models import ToolItem
from app.modules.fleet.service import get_machines_service_due
from app.modules.master.models import Farmer, Service
from app.modules.notifications.schemas import DailyTasksResult
from app.modules.notifications.service import render_template
from app.modules.tools.models import ToolRental


def run_daily_tasks(db: Session, strategies: Strategies) -> DailyTasksResult:
    today = today_business()
    tomorrow = today + timedelta(days=1)
    now = now_utc()

    # 1. Day-before job reminders (scheduled bookings whose active allocation starts tomorrow)
    job_reminders = 0
    bookings = db.scalars(
        select(Booking).where(
            Booking.status == "scheduled",
            Booking.requested_date == tomorrow,
        )
    ).all()
    for b in bookings:
        farmer = db.get(Farmer, b.farmer_id)
        farmer_user = db.get(User, farmer.user_id) if farmer else None
        service = db.get(Service, b.service_id)
        alloc = db.scalar(
            select(BookingAllocation).where(
                BookingAllocation.booking_id == b.id,
                BookingAllocation.status == "active",
            )
        )
        start_time = (
            to_business_tz(alloc.during.lower).strftime("%H:%M")
            if alloc and alloc.during
            else "08:00"
        )
        if farmer and farmer_user:
            body = render_template(
                "job_reminder_day_before",
                farmer_name=farmer_user.name,
                date=tomorrow.strftime("%d-%m-%Y"),
                start_time=start_time,
                service_name=service.name if service else "सेवा",
            )
            strategies.notifications.send(
                db,
                channel="whatsapp",
                template_key="job_reminder_day_before",
                body=body,
                language="hi",
                farmer_id=farmer.id,
                user_id=farmer_user.id,
                related_type="booking",
                related_id=b.id,
            )
            job_reminders += 1

    # 2. Overdue payment reminders
    overdue_pay_reminders = 0
    overdue_invoices = db.scalars(
        select(Invoice).where(
            Invoice.status.in_(["issued", "partially_paid"]),
            Invoice.balance > 0,
            Invoice.due_date < today,
        )
    ).all()
    for inv in overdue_invoices:
        farmer = db.get(Farmer, inv.farmer_id)
        farmer_user = db.get(User, farmer.user_id) if farmer else None
        if farmer and farmer_user:
            body = render_template(
                "payment_overdue_reminder",
                farmer_name=farmer_user.name,
                invoice_number=inv.number,
                balance=f"{inv.balance:.2f}",
                due_date=inv.due_date.strftime("%d-%m-%Y"),
            )
            strategies.notifications.send(
                db,
                channel="whatsapp",
                template_key="payment_overdue_reminder",
                body=body,
                language="hi",
                farmer_id=farmer.id,
                user_id=farmer_user.id,
                related_type="invoice",
                related_id=inv.id,
            )
            overdue_pay_reminders += 1

    # 3. Overdue tool alerts
    overdue_tool_alerts = 0
    overdue_rentals = db.scalars(
        select(ToolRental).where(
            ToolRental.returned_at.is_(None),
            ToolRental.due_at < now,
        )
    ).all()
    for rental in overdue_rentals:
        farmer = db.get(Farmer, rental.farmer_id)
        farmer_user = db.get(User, farmer.user_id) if farmer else None
        tool = db.get(ToolItem, rental.tool_item_id)
        if farmer and farmer_user:
            body = render_template(
                "tool_overdue_alert",
                farmer_name=farmer_user.name,
                tool_code=tool.code if tool else "",
                due_date=to_business_tz(rental.due_at).strftime("%d-%m-%Y"),
            )
            strategies.notifications.send(
                db,
                channel="whatsapp",
                template_key="tool_overdue_alert",
                body=body,
                language="hi",
                farmer_id=farmer.id,
                user_id=farmer_user.id,
                related_type="tool_rental",
                related_id=rental.id,
            )
            overdue_tool_alerts += 1

    # 4. Service-due alerts (notify mechanics & owner/manager for machines within 25h or overdue)
    service_due_alerts = 0
    admin_users = list(
        db.scalars(
            select(User).where(
                User.role.in_(
                    [UserRole.OWNER.value, UserRole.MANAGER.value, UserRole.MECHANIC.value]
                ),
                User.is_active.is_(True),
            )
        ).all()
    )
    due_items = [i for i in get_machines_service_due(db) if i.remaining_hours <= 25]
    for item in due_items:
        body = render_template(
            "service_due_alert",
            machine_code=item.code,
            remaining_hours=str(item.remaining_hours),
        )
        for u in admin_users:
            strategies.notifications.send(
                db,
                channel="in_app",
                template_key="service_due_alert",
                body=body,
                language="hi",
                user_id=u.id,
                related_type="machine",
                related_id=item.machine_id,
            )
        service_due_alerts += 1

    from app.modules.agripulse.service import evaluate_agripulse, get_settings_map, sync_open_meteo

    smap = get_settings_map(db)
    if str(smap["provider"][0]) == "open_meteo":
        sync_open_meteo(db)
    ag_eval = evaluate_agripulse(db, actor=None, strategies=strategies, commit=False)

    db.commit()
    return DailyTasksResult(
        day_before_job_reminders=job_reminders,
        overdue_payment_reminders=overdue_pay_reminders,
        overdue_tool_alerts=overdue_tool_alerts,
        service_due_alerts=service_due_alerts,
        agripulse_triggers_created=ag_eval.new_triggers_count,
    )
