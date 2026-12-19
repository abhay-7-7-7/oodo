from datetime import timedelta
from decimal import Decimal
from uuid import UUID

from sqlalchemy import func, select, text
from sqlalchemy.orm import Session, selectinload

from app.core.audit import write_audit
from app.core.exceptions import ConflictError, ForbiddenError, NotFoundError, ValidationAppError
from app.core.strategies import Strategies
from app.core.time_utils import now_utc, today_business
from app.core.types import quantize_money
from app.modules.auth.models import User, UserRole
from app.modules.billing.models import Invoice, InvoiceLine, Payment
from app.modules.billing.schemas import (
    DueGroupItem,
    FarmerPaymentAllocationResponse,
    FarmerPaymentCreate,
    PaymentCreate,
    PaymentOut,
    ReminderDueItem,
)
from app.modules.bookings.models import Booking
from app.modules.jobs.models import Job
from app.modules.master.models import Farmer, Service, Village
from app.modules.master.service import get_effective_rate, get_farmer_by_user
from app.modules.notifications.service import render_template

NO_GST_NOTE = "Machine hire for farming: no GST"


def next_invoice_number(db: Session) -> str:
    seq = db.execute(text("SELECT nextval('invoice_number_seq')")).scalar_one()
    year = today_business().year
    return f"DH-{year}-{int(seq):06d}"


def create_invoice_record(
    db: Session,
    *,
    farmer_id: UUID,
    source_type: str,
    source_id: UUID | None,
    lines: list[tuple[str, Decimal, str, Decimal, Decimal]],
    note: str = NO_GST_NOTE,
    due_days: int = 7,
    actor_id: UUID | None = None,
    strategies: Strategies | None = None,
) -> Invoice:
    subtotal = quantize_money(sum((line[4] for line in lines), Decimal("0.00")))
    tax = Decimal("0.00")
    total = subtotal
    now = now_utc()
    due_date = today_business() + timedelta(days=due_days)

    inv = Invoice(
        number=next_invoice_number(db),
        farmer_id=farmer_id,
        source_type=source_type,
        source_id=source_id,
        status="issued",
        subtotal=subtotal,
        tax=tax,
        total=total,
        paid=Decimal("0.00"),
        balance=total,
        issued_at=now,
        due_date=due_date,
        note=note,
    )
    for desc, qty, unit, rate, amount in lines:
        inv.lines.append(
            InvoiceLine(
                description=desc,
                qty=qty,
                unit=unit,
                rate=quantize_money(rate),
                amount=quantize_money(amount),
            )
        )
    db.add(inv)
    db.flush()

    write_audit(
        db,
        actor_id=actor_id,
        entity="invoice",
        entity_id=inv.id,
        action="issued",
        after={"number": inv.number, "total": inv.total, "tax": inv.tax},
    )

    if strategies is not None:
        farmer = db.get(Farmer, farmer_id)
        farmer_user = db.get(User, farmer.user_id) if farmer else None
        if farmer and farmer_user:
            body = render_template(
                "invoice_issued",
                farmer_name=farmer_user.name,
                invoice_number=inv.number,
                amount=f"{inv.total:.2f}",
            )
            strategies.notifications.send(
                db,
                channel="whatsapp",
                template_key="invoice_issued",
                body=body,
                language="hi",
                farmer_id=farmer.id,
                user_id=farmer_user.id,
                related_type="invoice",
                related_id=inv.id,
            )
        strategies.events.publish(
            "invoice_generated",
            {
                "db": db,
                "module": "billing",
                "actor_id": actor_id,
                "entity_type": "invoice",
                "entity_id": str(inv.id),
                "farmer_id": farmer_id,
                "severity": "info",
                "title_en": f"Invoice {inv.number} generated (Rs {inv.total:.2f})",
                "title_hi": f"बिल {inv.number} जारी (₹{inv.total:.2f})",
                "detail_en": f"Source: {source_type} (0% GST)",
                "detail_hi": f"स्रोत: {source_type} (0% GST)",
            },
        )
    return inv


def issue_job_invoice(
    db: Session,
    *,
    job: Job,
    booking: Booking,
    actor: User,
    strategies: Strategies,
    verified_record: object | None = None,
) -> Invoice:
    from app.algorithms.billing_rules import compute_billing

    existing = db.scalar(
        select(Invoice).where(
            Invoice.source_type == "job",
            Invoice.source_id == job.id,
            Invoice.status != "void",
        )
    )
    if existing is not None:
        return existing

    service = db.get(Service, booking.service_id)
    if service is None:
        raise NotFoundError("Service not found for booking")

    rate, is_group_override = get_effective_rate(db, service, booking.group_id)
    group_rate = rate if is_group_override else None

    if verified_record is not None:
        rec_start = getattr(verified_record, "start_meter", job.start_meter)
        rec_end = getattr(verified_record, "end_meter", job.end_meter)
        rec_acres = getattr(verified_record, "area_acres", booking.area_acres)
        rec_derived = getattr(verified_record, "derived", {}) or {}
        downtime_h = Decimal(str(rec_derived.get("unbillable_downtime_hours", "0.00")))
        billable_h = Decimal(str(rec_derived.get("billable_hours", job.billable_hours or "0.00")))
        rec_id = getattr(verified_record, "id", None)
    else:
        rec_start = job.start_meter
        rec_end = job.end_meter
        rec_acres = (
            job.verified_area_acres if job.verified_area_acres is not None else booking.area_acres
        )
        downtime_h = Decimal("0.00")
        billable_h = job.billable_hours if job.billable_hours is not None else Decimal("0.00")
        rec_id = getattr(job, "current_record_id", None)

    calc = compute_billing(
        service_code=service.code,
        service_name=service.name,
        billing_basis=service.billing_basis,
        verified_hours=billable_h,
        verified_acres=rec_acres,
        rate=service.rate,
        group_rate=group_rate,
        unbillable_downtime_hours=downtime_h,
        start_meter=rec_start if verified_record is not None else None,
        end_meter=rec_end if verified_record is not None else None,
    )
    inv = create_invoice_record(
        db,
        farmer_id=booking.farmer_id,
        source_type="job",
        source_id=job.id,
        lines=[(ln.description, ln.qty, ln.unit, ln.rate, ln.amount) for ln in calc.lines],
        note=NO_GST_NOTE,
        actor_id=actor.id,
        strategies=strategies,
    )
    inv.fieldproof_record_id = rec_id
    inv.calc_breakdown = calc.calc_breakdown
    return inv


def list_invoices(
    db: Session,
    current_user: User,
    *,
    status: str | None = None,
    farmer_id: UUID | None = None,
    limit: int = 50,
    offset: int = 0,
) -> tuple[list[Invoice], int]:
    stmt = select(Invoice).options(selectinload(Invoice.lines))
    count_stmt = select(func.count(Invoice.id))
    if current_user.role == UserRole.FARMER.value:
        farmer = get_farmer_by_user(db, current_user.id)
        if farmer is None:
            return [], 0
        stmt = stmt.where(Invoice.farmer_id == farmer.id)
        count_stmt = count_stmt.where(Invoice.farmer_id == farmer.id)
    elif farmer_id is not None:
        stmt = stmt.where(Invoice.farmer_id == farmer_id)
        count_stmt = count_stmt.where(Invoice.farmer_id == farmer_id)

    if status:
        stmt = stmt.where(Invoice.status == status)
        count_stmt = count_stmt.where(Invoice.status == status)

    total = db.scalar(count_stmt) or 0
    rows = db.scalars(stmt.order_by(Invoice.issued_at.desc()).limit(limit).offset(offset)).all()
    return list(rows), total


def get_invoice(db: Session, current_user: User, invoice_id: UUID) -> Invoice:
    inv = db.scalar(
        select(Invoice).options(selectinload(Invoice.lines)).where(Invoice.id == invoice_id)
    )
    if inv is None:
        raise NotFoundError("Invoice not found")
    if current_user.role == UserRole.FARMER.value:
        farmer = get_farmer_by_user(db, current_user.id)
        if farmer is None or inv.farmer_id != farmer.id:
            raise ForbiddenError("Farmers can only view their own invoices")
    return inv


def void_invoice(db: Session, invoice_id: UUID, reason: str, actor: User) -> Invoice:
    inv = db.scalar(
        select(Invoice).options(selectinload(Invoice.lines)).where(Invoice.id == invoice_id)
    )
    if inv is None:
        raise NotFoundError("Invoice not found")
    if inv.status == "void":
        raise ConflictError("Invoice is already void", code="INVALID_STATE_TRANSITION")
    if inv.paid > Decimal("0.00"):
        raise ConflictError(
            "Cannot void an invoice that already has payments recorded",
            code="INVALID_STATE_TRANSITION",
        )
    before = {"status": inv.status, "balance": inv.balance}
    inv.status = "void"
    inv.balance = Decimal("0.00")
    write_audit(
        db,
        actor_id=actor.id,
        entity="invoice",
        entity_id=inv.id,
        action="voided",
        before=before,
        after={"status": "void"},
        reason=reason,
    )
    db.commit()
    return get_invoice(db, actor, inv.id)


def promise_invoice_date(db: Session, invoice_id: UUID, promised_date, actor: User) -> Invoice:
    inv = db.scalar(
        select(Invoice).options(selectinload(Invoice.lines)).where(Invoice.id == invoice_id)
    )
    if inv is None:
        raise NotFoundError("Invoice not found")
    if inv.status in {"paid", "void"}:
        raise ConflictError(
            f"Cannot set promised date on invoice with status '{inv.status}'",
            code="INVALID_STATE_TRANSITION",
        )
    before = {"promised_date": inv.promised_date}
    inv.promised_date = promised_date
    write_audit(
        db,
        actor_id=actor.id,
        entity="invoice",
        entity_id=inv.id,
        action="promise_date_set",
        before=before,
        after={"promised_date": promised_date},
    )
    db.commit()
    return get_invoice(db, actor, inv.id)


def _apply_payment_to_invoice(
    db: Session,
    *,
    inv: Invoice,
    amount: Decimal,
    method: str,
    reference: str | None,
    actor: User,
    strategies: Strategies,
) -> Payment:
    if inv.status == "void":
        raise ConflictError(
            "Cannot record payment on a void invoice", code="INVALID_STATE_TRANSITION"
        )
    pay_amount = quantize_money(amount)
    if pay_amount <= Decimal("0.00"):
        raise ValidationAppError("Payment amount must be positive")
    if pay_amount > inv.balance:
        raise ValidationAppError(
            f"Overpayment rejected: payment {pay_amount:.2f} exceeds balance {inv.balance:.2f}"
        )

    payment = Payment(
        invoice_id=inv.id,
        farmer_id=inv.farmer_id,
        amount=pay_amount,
        method=method,
        reference=reference,
        received_at=now_utc(),
        received_by=actor.id,
        is_reversed=False,
    )
    db.add(payment)
    db.flush()

    before = {"paid": inv.paid, "balance": inv.balance, "status": inv.status}
    inv.paid = quantize_money(inv.paid + pay_amount)
    inv.balance = quantize_money(inv.total - inv.paid)
    inv.status = "paid" if inv.balance == Decimal("0.00") else "partially_paid"

    write_audit(
        db,
        actor_id=actor.id,
        entity="payment",
        entity_id=payment.id,
        action="received",
        before=before,
        after={
            "paid": inv.paid,
            "balance": inv.balance,
            "status": inv.status,
            "amount": pay_amount,
        },
    )

    farmer = db.get(Farmer, inv.farmer_id)
    farmer_user = db.get(User, farmer.user_id) if farmer else None
    if farmer and farmer_user:
        body = render_template(
            "payment_received",
            farmer_name=farmer_user.name,
            invoice_number=inv.number,
            amount=f"{pay_amount:.2f}",
            balance=f"{inv.balance:.2f}",
        )
        strategies.notifications.send(
            db,
            channel="whatsapp",
            template_key="payment_received",
            body=body,
            language="hi",
            farmer_id=farmer.id,
            user_id=farmer_user.id,
            related_type="payment",
            related_id=payment.id,
        )
    return payment


def record_payment(
    db: Session,
    payload: PaymentCreate,
    actor: User,
    strategies: Strategies,
) -> Payment:
    inv = db.scalar(select(Invoice).where(Invoice.id == payload.invoice_id).with_for_update())
    if inv is None:
        raise NotFoundError("Invoice not found")
    payment = _apply_payment_to_invoice(
        db,
        inv=inv,
        amount=payload.amount,
        method=payload.method,
        reference=payload.reference,
        actor=actor,
        strategies=strategies,
    )
    strategies.events.publish(
        "payment_received",
        {
            "db": db,
            "module": "billing",
            "actor_id": actor.id,
            "actor_name": actor.name,
            "entity_type": "payment",
            "entity_id": str(payment.id),
            "farmer_id": inv.farmer_id,
            "severity": "success",
            "title_en": f"Payment received for {inv.number} (Rs {payment.amount:.2f})",
            "title_hi": f"{inv.number} का भुगतान प्राप्त (₹{payment.amount:.2f})",
            "detail_en": f"Method: {payment.method}; remaining balance Rs {inv.balance:.2f}",
            "detail_hi": f"माध्यम: {payment.method}; शेष बकाया ₹{inv.balance:.2f}",
            "payment_id": str(payment.id),
            "invoice_id": str(inv.id),
            "amount": f"{payment.amount:.2f}",
        },
    )
    db.commit()
    db.refresh(payment)
    return payment


def allocate_farmer_payment(
    db: Session,
    farmer_id: UUID,
    payload: FarmerPaymentCreate,
    actor: User,
    strategies: Strategies,
) -> FarmerPaymentAllocationResponse:
    farmer = db.get(Farmer, farmer_id)
    if farmer is None:
        raise NotFoundError("Farmer not found")
    open_invoices = db.scalars(
        select(Invoice)
        .where(
            Invoice.farmer_id == farmer_id,
            Invoice.status.in_(["issued", "partially_paid"]),
            Invoice.balance > Decimal("0.00"),
        )
        .order_by(Invoice.due_date.asc(), Invoice.issued_at.asc())
        .with_for_update()
    ).all()

    remaining = quantize_money(payload.amount)
    payments: list[Payment] = []
    for inv in open_invoices:
        if remaining <= Decimal("0.00"):
            break
        alloc_amt = min(remaining, inv.balance)
        p = _apply_payment_to_invoice(
            db,
            inv=inv,
            amount=alloc_amt,
            method=payload.method,
            reference=payload.reference,
            actor=actor,
            strategies=strategies,
        )
        payments.append(p)
        remaining = quantize_money(remaining - alloc_amt)

    allocated_total = quantize_money(payload.amount - remaining)
    for p in payments:
        strategies.events.publish(
            "payment_received",
            {
                "db": db,
                "module": "billing",
                "actor_id": actor.id,
                "actor_name": actor.name,
                "entity_type": "payment",
                "entity_id": str(p.id),
                "farmer_id": farmer_id,
                "severity": "success",
                "title_en": f"FIFO payment received (Rs {p.amount:.2f})",
                "title_hi": f"भुगतान प्राप्त (₹{p.amount:.2f})",
                "detail_en": f"Method: {p.method}",
                "detail_hi": f"माध्यम: {p.method}",
                "payment_id": str(p.id),
                "invoice_id": str(p.invoice_id),
                "amount": f"{p.amount:.2f}",
            },
        )
    db.commit()
    for p in payments:
        db.refresh(p)
    return FarmerPaymentAllocationResponse(
        farmer_id=farmer_id,
        allocated_total=allocated_total,
        unallocated_amount=remaining,
        payments=[PaymentOut.model_validate(p) for p in payments],
    )


def reverse_payment(db: Session, payment_id: UUID, reason: str, actor: User) -> Payment:
    payment = db.get(Payment, payment_id)
    if payment is None:
        raise NotFoundError("Payment not found")
    if payment.is_reversed:
        raise ConflictError("Payment is already reversed", code="INVALID_STATE_TRANSITION")
    inv = db.scalar(select(Invoice).where(Invoice.id == payment.invoice_id).with_for_update())
    if inv is None:
        raise NotFoundError("Invoice not found")

    before = {"paid": inv.paid, "balance": inv.balance, "status": inv.status}
    payment.is_reversed = True
    payment.reversed_reason = reason
    inv.paid = quantize_money(max(Decimal("0.00"), inv.paid - payment.amount))
    inv.balance = quantize_money(inv.total - inv.paid)
    if inv.paid == Decimal("0.00"):
        inv.status = "issued"
    elif inv.balance > Decimal("0.00"):
        inv.status = "partially_paid"

    write_audit(
        db,
        actor_id=actor.id,
        entity="payment",
        entity_id=payment.id,
        action="reversed",
        before=before,
        after={"paid": inv.paid, "balance": inv.balance, "status": inv.status},
        reason=reason,
    )
    db.commit()
    db.refresh(payment)
    return payment


def get_dues(db: Session, group_by: str = "farmer") -> list[DueGroupItem]:
    if group_by == "village":
        rows = db.execute(
            select(
                Village.id,
                Village.name,
                func.count(Invoice.id),
                func.coalesce(func.sum(Invoice.balance), 0),
            )
            .join(Farmer, Farmer.village_id == Village.id)
            .join(Invoice, Invoice.farmer_id == Farmer.id)
            .where(Invoice.status.in_(["issued", "partially_paid"]), Invoice.balance > 0)
            .group_by(Village.id, Village.name)
            .order_by(func.sum(Invoice.balance).desc())
        ).all()
    else:
        rows = db.execute(
            select(
                Farmer.id,
                User.name,
                func.count(Invoice.id),
                func.coalesce(func.sum(Invoice.balance), 0),
            )
            .join(User, Farmer.user_id == User.id)
            .join(Invoice, Invoice.farmer_id == Farmer.id)
            .where(Invoice.status.in_(["issued", "partially_paid"]), Invoice.balance > 0)
            .group_by(Farmer.id, User.name)
            .order_by(func.sum(Invoice.balance).desc())
        ).all()

    return [
        DueGroupItem(
            key_id=r[0],
            key_name=r[1],
            invoice_count=int(r[2]),
            total_balance=quantize_money(r[3]),
        )
        for r in rows
    ]


def get_reminders_due(db: Session) -> list[ReminderDueItem]:
    today = today_business()
    rows = db.execute(
        select(Invoice, Farmer, User)
        .join(Farmer, Invoice.farmer_id == Farmer.id)
        .join(User, Farmer.user_id == User.id)
        .where(
            Invoice.status.in_(["issued", "partially_paid"]),
            Invoice.balance > 0,
            (Invoice.due_date <= today) | (Invoice.promised_date <= today),
        )
        .order_by(Invoice.due_date.asc())
    ).all()
    items: list[ReminderDueItem] = []
    for inv, farmer, user in rows:
        reason = (
            "promised_date_due" if inv.promised_date and inv.promised_date <= today else "overdue"
        )
        items.append(
            ReminderDueItem(
                invoice_id=inv.id,
                invoice_number=inv.number,
                farmer_id=farmer.id,
                farmer_name=user.name,
                farmer_phone=user.phone,
                balance=inv.balance,
                due_date=inv.due_date,
                promised_date=inv.promised_date,
                reason=reason,
            )
        )
    return items
