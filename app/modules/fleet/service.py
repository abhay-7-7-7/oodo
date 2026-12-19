from datetime import date
from decimal import ROUND_HALF_UP, Decimal
from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.audit import write_audit
from app.core.exceptions import ConflictError, ForbiddenError, NotFoundError, ValidationAppError
from app.core.strategies import Strategies
from app.core.time_utils import business_day_bounds_utc, ensure_utc, now_utc, today_business
from app.core.types import normalize_phone, quantize_money
from app.modules.auth.models import User, UserRole
from app.modules.fleet.models import (
    Breakdown,
    FuelLog,
    Machine,
    Operator,
    OperatorLeave,
    ServiceLog,
    ServiceLogPart,
    SparePart,
    ToolItem,
)
from app.modules.fleet.schemas import (
    BreakdownCreate,
    BreakdownReportResponse,
    BreakdownResolveRequest,
    FuelLogCreate,
    MachineCreate,
    MachineLocationUpdate,
    MachineServiceDueItem,
    MachineUpdate,
    OperatorCreate,
    OperatorLeaveCreate,
    OperatorOut,
    OperatorPayrollJobItem,
    OperatorPayrollPayRequest,
    OperatorPayrollResponse,
    OperatorUpdate,
    ServiceLogCreate,
    SparePartAdjustRequest,
    SparePartCreate,
    SparePartUpdate,
    ToolItemCreate,
    ToolItemUpdate,
)
from app.modules.notifications.service import render_template


def _operator_to_out(op: Operator, user: User) -> OperatorOut:
    return OperatorOut(
        id=op.id,
        user_id=op.user_id,
        name=user.name,
        phone=user.phone,
        skills=list(op.skills or []),
        hourly_rate=op.hourly_rate,
        shift_start=op.shift_start,
        shift_end=op.shift_end,
        works_days=list(op.works_days or []),
        is_active=op.is_active,
        home_village_id=op.home_village_id,
        created_at=op.created_at,
        updated_at=op.updated_at,
    )


def get_operator_by_user(db: Session, user_id: UUID) -> Operator | None:
    return db.scalar(select(Operator).where(Operator.user_id == user_id))


# --- Machines ---
def list_machines(
    db: Session,
    *,
    machine_type: str | None = None,
    status: str | None = None,
    limit: int = 50,
    offset: int = 0,
) -> tuple[list[Machine], int]:
    stmt = select(Machine)
    if machine_type:
        stmt = stmt.where(Machine.type == machine_type)
    if status:
        stmt = stmt.where(Machine.status == status)
    total = db.scalar(select(func.count()).select_from(stmt.subquery())) or 0
    rows = db.scalars(stmt.order_by(Machine.code.asc()).limit(limit).offset(offset)).all()
    return list(rows), total


def get_machine(db: Session, machine_id: UUID) -> Machine:
    machine = db.get(Machine, machine_id)
    if machine is None:
        raise NotFoundError("Machine not found")
    return machine


def _resolve_default_village_id(db: Session) -> UUID:
    from app.modules.master.models import Village

    depot = db.scalar(
        select(Village).where(Village.is_depot.is_(True)).order_by(Village.name.asc())
    )
    if depot is not None:
        return depot.id
    first_v = db.scalar(select(Village).order_by(Village.name.asc()))
    if first_v is None:
        raise ValidationAppError("No village or depot exists to assign machine location")
    return first_v.id


def create_machine(db: Session, payload: MachineCreate, actor: User) -> Machine:
    if db.scalar(select(Machine).where(Machine.code == payload.code)):
        raise ConflictError(f"Machine code '{payload.code}' already exists")
    data = payload.model_dump()
    if data.get("current_village_id") is None:
        data["current_village_id"] = _resolve_default_village_id(db)
    else:
        from app.modules.master.models import Village

        if db.get(Village, data["current_village_id"]) is None:
            raise NotFoundError("Village not found")
    data["location_updated_at"] = now_utc()
    machine = Machine(**data)
    db.add(machine)
    db.flush()
    write_audit(
        db,
        actor_id=actor.id,
        entity="machine",
        entity_id=machine.id,
        action="created",
        after=data,
    )
    db.commit()
    db.refresh(machine)
    return machine


def update_machine_location(
    db: Session,
    machine_id: UUID,
    payload: MachineLocationUpdate,
    actor: User,
    strategies: Strategies,
) -> Machine:
    from app.modules.master.models import Village

    machine = get_machine(db, machine_id)
    village = db.get(Village, payload.village_id)
    if village is None:
        raise NotFoundError("Village not found")

    before = {
        "current_village_id": machine.current_village_id,
        "location_note": machine.location_note,
    }
    machine.current_village_id = village.id
    machine.location_note = payload.note
    machine.location_updated_at = now_utc()
    write_audit(
        db,
        actor_id=actor.id,
        entity="machine",
        entity_id=machine.id,
        action="location_updated",
        before=before,
        after={
            "current_village_id": village.id,
            "village_name": village.name,
            "location_note": payload.note,
        },
        reason=payload.note,
    )
    strategies.events.publish(
        "machine_location_updated",
        {
            "db": db,
            "module": "georoute",
            "actor_id": actor.id,
            "actor_name": actor.name,
            "entity_type": "machine",
            "entity_id": str(machine.id),
            "severity": "info",
            "title_en": f"Machine {machine.code} moved to {village.name}",
            "title_hi": f"मशीन {machine.code} को {village.name} भेजा गया",
            "detail_en": payload.note or f"Location updated to {village.name}",
            "detail_hi": payload.note or f"स्थान {village.name} अपडेट हुआ",
            "machine_id": str(machine.id),
            "machine_code": machine.code,
            "village_id": str(village.id),
            "village_name": village.name,
            "note": payload.note,
        },
    )
    db.commit()
    db.refresh(machine)
    return machine


def update_machine(db: Session, machine_id: UUID, payload: MachineUpdate, actor: User) -> Machine:
    machine = get_machine(db, machine_id)
    data = payload.model_dump(exclude_unset=True)
    before = {k: getattr(machine, k) for k in data}
    for k, v in data.items():
        setattr(machine, k, v)
    write_audit(
        db,
        actor_id=actor.id,
        entity="machine",
        entity_id=machine.id,
        action="updated",
        before=before,
        after=data,
    )
    db.commit()
    db.refresh(machine)
    return machine


def get_machines_service_due(db: Session) -> list[MachineServiceDueItem]:
    machines = db.scalars(select(Machine).order_by(Machine.code.asc())).all()
    items: list[MachineServiceDueItem] = []
    for m in machines:
        next_due = m.last_service_at_hours + m.service_interval_hours
        remaining = next_due - m.engine_hours
        items.append(
            MachineServiceDueItem(
                machine_id=m.id,
                code=m.code,
                type=m.type,
                engine_hours=m.engine_hours,
                last_service_at_hours=m.last_service_at_hours,
                service_interval_hours=m.service_interval_hours,
                next_service_at_hours=next_due,
                remaining_hours=remaining,
                overdue=remaining <= Decimal("0.00"),
            )
        )
    items.sort(key=lambda i: i.remaining_hours)
    return items


# --- Operators ---
def list_operators(
    db: Session,
    current_user: User,
    *,
    active_only: bool = False,
    limit: int = 50,
    offset: int = 0,
) -> tuple[list[OperatorOut], int]:
    stmt = select(Operator, User).join(User, Operator.user_id == User.id)
    if current_user.role == UserRole.OPERATOR.value:
        stmt = stmt.where(Operator.user_id == current_user.id)
    if active_only:
        stmt = stmt.where(Operator.is_active.is_(True))
    total = db.scalar(select(func.count()).select_from(stmt.subquery())) or 0
    rows = db.execute(stmt.order_by(User.name.asc()).limit(limit).offset(offset)).all()
    return [_operator_to_out(op, u) for op, u in rows], total


def get_operator_out(db: Session, current_user: User, operator_id: UUID) -> OperatorOut:
    op = db.get(Operator, operator_id)
    if op is None:
        raise NotFoundError("Operator not found")
    if current_user.role == UserRole.OPERATOR.value and op.user_id != current_user.id:
        raise ForbiddenError("Operators can only view their own profile")
    user = db.get(User, op.user_id)
    if user is None:
        raise NotFoundError("Operator user not found")
    return _operator_to_out(op, user)


def create_operator(db: Session, payload: OperatorCreate, actor: User) -> OperatorOut:
    normalized = normalize_phone(payload.phone)
    if db.scalar(select(User).where(User.phone == normalized)):
        raise ConflictError("Phone number is already registered", code="PHONE_CONFLICT")
    if payload.email and db.scalar(select(User).where(User.email == payload.email.lower())):
        raise ConflictError("Email is already registered", code="EMAIL_CONFLICT")

    user = User(
        role=UserRole.OPERATOR.value,
        name=payload.name.strip(),
        phone=normalized,
        email=payload.email.lower() if payload.email else None,
        language=payload.language,
        is_active=payload.is_active,
    )
    db.add(user)
    db.flush()

    op = Operator(
        user_id=user.id,
        skills=payload.skills,
        hourly_rate=quantize_money(payload.hourly_rate),
        shift_start=payload.shift_start,
        shift_end=payload.shift_end,
        works_days=payload.works_days,
        is_active=payload.is_active,
        home_village_id=payload.home_village_id,
    )
    db.add(op)
    db.flush()
    write_audit(
        db,
        actor_id=actor.id,
        entity="operator",
        entity_id=op.id,
        action="created",
        after={"name": user.name, "phone": user.phone, "skills": op.skills},
    )
    db.commit()
    db.refresh(op)
    db.refresh(user)
    return _operator_to_out(op, user)


def update_operator(
    db: Session, operator_id: UUID, payload: OperatorUpdate, actor: User
) -> OperatorOut:
    op = db.get(Operator, operator_id)
    if op is None:
        raise NotFoundError("Operator not found")
    user = db.get(User, op.user_id)
    if user is None:
        raise NotFoundError("Operator user not found")

    data = payload.model_dump(exclude_unset=True)
    before = {"skills": op.skills, "hourly_rate": op.hourly_rate, "is_active": op.is_active}
    if "name" in data and data["name"] is not None:
        user.name = data["name"].strip()
    if "skills" in data and data["skills"] is not None:
        op.skills = data["skills"]
    if "hourly_rate" in data and data["hourly_rate"] is not None:
        op.hourly_rate = quantize_money(data["hourly_rate"])
    if "shift_start" in data and data["shift_start"] is not None:
        op.shift_start = data["shift_start"]
    if "shift_end" in data and data["shift_end"] is not None:
        op.shift_end = data["shift_end"]
    if "works_days" in data and data["works_days"] is not None:
        op.works_days = data["works_days"]
    if "is_active" in data and data["is_active"] is not None:
        op.is_active = data["is_active"]
        user.is_active = data["is_active"]
    if "home_village_id" in data:
        op.home_village_id = data["home_village_id"]

    write_audit(
        db,
        actor_id=actor.id,
        entity="operator",
        entity_id=op.id,
        action="updated",
        before=before,
        after=data,
    )
    db.commit()
    db.refresh(op)
    db.refresh(user)
    return _operator_to_out(op, user)


def list_operator_leaves(db: Session, operator_id: UUID) -> list[OperatorLeave]:
    if db.get(Operator, operator_id) is None:
        raise NotFoundError("Operator not found")
    return list(
        db.scalars(
            select(OperatorLeave)
            .where(OperatorLeave.operator_id == operator_id)
            .order_by(OperatorLeave.from_date.desc())
        ).all()
    )


def create_operator_leave(
    db: Session, operator_id: UUID, payload: OperatorLeaveCreate, actor: User
) -> OperatorLeave:
    if db.get(Operator, operator_id) is None:
        raise NotFoundError("Operator not found")
    if payload.to_date < payload.from_date:
        raise ValidationAppError("to_date must be on or after from_date")
    leave = OperatorLeave(
        operator_id=operator_id,
        from_date=payload.from_date,
        to_date=payload.to_date,
        reason=payload.reason,
    )
    db.add(leave)
    db.flush()
    write_audit(
        db,
        actor_id=actor.id,
        entity="operator_leave",
        entity_id=leave.id,
        action="created",
        after=payload.model_dump(),
    )
    db.commit()
    db.refresh(leave)
    return leave


def compute_operator_payroll(
    db: Session,
    current_user: User,
    operator_id: UUID,
    from_date: date,
    to_date: date,
) -> OperatorPayrollResponse:
    from app.modules.jobs.models import Job

    op = db.get(Operator, operator_id)
    if op is None:
        raise NotFoundError("Operator not found")
    if current_user.role == UserRole.OPERATOR.value and op.user_id != current_user.id:
        raise ForbiddenError("Operators can only view their own payroll")
    if to_date < from_date:
        raise ValidationAppError("to date must be on or after from date")

    user = db.get(User, op.user_id)
    start_utc, _ = business_day_bounds_utc(from_date)
    _, end_utc = business_day_bounds_utc(to_date)

    jobs = db.scalars(
        select(Job).where(
            Job.operator_id == op.id,
            Job.status.in_(["completed", "confirmed", "disputed", "verified"]),
            Job.ended_at >= start_utc,
            Job.ended_at < end_utc,
        )
    ).all()

    total_hours = Decimal("0.00")
    items: list[OperatorPayrollJobItem] = []
    for j in jobs:
        if j.billable_hours is not None:
            hrs = j.billable_hours
        elif j.end_meter is not None and j.start_meter is not None:
            hrs = (j.end_meter - j.start_meter).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
        elif j.started_at is not None and j.ended_at is not None:
            secs = Decimal(str((j.ended_at - j.started_at).total_seconds()))
            hrs = (secs / Decimal("3600")).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
        else:
            hrs = Decimal("0.00")
        total_hours += hrs
        items.append(
            OperatorPayrollJobItem(
                job_id=j.id,
                booking_id=j.booking_id,
                ended_at=j.ended_at,
                hours=hrs,
            )
        )

    total_pay = quantize_money(total_hours * op.hourly_rate)
    return OperatorPayrollResponse(
        operator_id=op.id,
        operator_name=user.name if user else "Unknown",
        from_date=from_date,
        to_date=to_date,
        hourly_rate=op.hourly_rate,
        total_hours=total_hours.quantize(Decimal("0.01")),
        total_pay=total_pay,
        jobs=items,
    )


def mark_operator_payroll_paid(
    db: Session,
    operator_id: UUID,
    payload: OperatorPayrollPayRequest,
    actor: User,
) -> dict:
    from app.modules.money.models import Expense

    payroll = compute_operator_payroll(db, actor, operator_id, payload.from_date, payload.to_date)
    if payroll.total_pay <= Decimal("0.00"):
        raise ValidationAppError("Payroll total is zero; nothing to pay")
    expense = Expense(
        category="operator_pay",
        machine_id=None,
        amount=payroll.total_pay,
        date=today_business(),
        note=(
            payload.note
            or f"Operator payroll: {payroll.operator_name} "
            f"({payload.from_date} to {payload.to_date}, {payroll.total_hours}h)"
        ),
    )
    db.add(expense)
    db.flush()
    write_audit(
        db,
        actor_id=actor.id,
        entity="expense",
        entity_id=expense.id,
        action="payroll_paid",
        after={
            "operator_id": operator_id,
            "amount": expense.amount,
            "hours": str(payroll.total_hours),
        },
    )
    db.commit()
    db.refresh(expense)
    return {"expense_id": str(expense.id), "amount": f"{expense.amount:.2f}"}


# --- Tool Items ---
def list_tool_items(
    db: Session,
    *,
    tool_type: str | None = None,
    status: str | None = None,
    limit: int = 50,
    offset: int = 0,
) -> tuple[list[ToolItem], int]:
    stmt = select(ToolItem)
    if tool_type:
        stmt = stmt.where(ToolItem.type == tool_type)
    if status:
        stmt = stmt.where(ToolItem.status == status)
    total = db.scalar(select(func.count()).select_from(stmt.subquery())) or 0
    rows = db.scalars(stmt.order_by(ToolItem.code.asc()).limit(limit).offset(offset)).all()
    return list(rows), total


def get_tool_item(db: Session, tool_item_id: UUID) -> ToolItem:
    item = db.get(ToolItem, tool_item_id)
    if item is None:
        raise NotFoundError("Tool item not found")
    return item


def create_tool_item(db: Session, payload: ToolItemCreate, actor: User) -> ToolItem:
    if db.scalar(select(ToolItem).where(ToolItem.code == payload.code)):
        raise ConflictError(f"Tool item code '{payload.code}' already exists")
    item = ToolItem(**payload.model_dump())
    db.add(item)
    db.flush()
    write_audit(
        db,
        actor_id=actor.id,
        entity="tool_item",
        entity_id=item.id,
        action="created",
        after=payload.model_dump(),
    )
    db.commit()
    db.refresh(item)
    return item


def update_tool_item(
    db: Session, tool_item_id: UUID, payload: ToolItemUpdate, actor: User
) -> ToolItem:
    item = get_tool_item(db, tool_item_id)
    data = payload.model_dump(exclude_unset=True)
    before = {k: getattr(item, k) for k in data}
    for k, v in data.items():
        setattr(item, k, v)
    write_audit(
        db,
        actor_id=actor.id,
        entity="tool_item",
        entity_id=item.id,
        action="updated",
        before=before,
        after=data,
    )
    db.commit()
    db.refresh(item)
    return item


# --- Fuel Logs ---
def list_fuel_logs(
    db: Session,
    *,
    machine_id: UUID | None = None,
    limit: int = 50,
    offset: int = 0,
) -> tuple[list[FuelLog], int]:
    stmt = select(FuelLog)
    if machine_id:
        stmt = stmt.where(FuelLog.machine_id == machine_id)
    total = db.scalar(select(func.count()).select_from(stmt.subquery())) or 0
    rows = db.scalars(stmt.order_by(FuelLog.filled_at.desc()).limit(limit).offset(offset)).all()
    return list(rows), total


def create_fuel_log(
    db: Session,
    payload: FuelLogCreate,
    actor: User,
    strategies: Strategies,
) -> FuelLog:
    machine = get_machine(db, payload.machine_id)
    filled_at = ensure_utc(payload.filled_at) if payload.filled_at else now_utc()
    log = FuelLog(
        machine_id=machine.id,
        job_id=payload.job_id,
        litres=payload.litres,
        amount=quantize_money(payload.amount),
        meter_reading=payload.meter_reading,
        filled_at=filled_at,
        filled_by=actor.id,
    )
    db.add(log)
    db.flush()
    write_audit(
        db,
        actor_id=actor.id,
        entity="fuel_log",
        entity_id=log.id,
        action="created",
        after={
            "machine_id": machine.id,
            "litres": str(log.litres),
            "amount": log.amount,
        },
    )
    db.commit()
    db.refresh(log)
    strategies.events.publish(
        "fuel_logged",
        {
            "fuel_log_id": str(log.id),
            "machine_id": str(machine.id),
            "litres": str(log.litres),
            "amount": f"{log.amount:.2f}",
        },
    )
    return log


# --- Breakdowns ---
def report_breakdown(
    db: Session,
    machine_id: UUID,
    payload: BreakdownCreate,
    actor: User,
    strategies: Strategies,
) -> BreakdownReportResponse:
    from app.modules.bookings.models import Booking, BookingAllocation
    from app.modules.master.models import Farmer, Service

    machine = get_machine(db, machine_id)
    now = now_utc()

    prev_status = machine.status
    machine.status = "broken"

    breakdown = Breakdown(
        machine_id=machine.id,
        job_id=payload.job_id,
        reported_by=actor.id,
        description=payload.description,
        reported_at=now,
        mechanic_id=payload.mechanic_id,
        engine_hours_at_report=machine.engine_hours,
    )
    db.add(breakdown)
    db.flush()

    # Find active future/overlapping allocations for this machine
    affected_allocs = db.scalars(
        select(BookingAllocation).where(
            BookingAllocation.resource_id == machine.id,
            BookingAllocation.status == "active",
            func.upper(BookingAllocation.during) > now,
        )
    ).all()
    affected_booking_ids = sorted({a.booking_id for a in affected_allocs}, key=str)
    released_booking_ids: list[UUID] = []

    for bid in affected_booking_ids:
        booking = db.get(Booking, bid)
        if booking is None or booking.status in {
            "in_progress",
            "completed",
            "verified",
            "cancelled",
        }:
            continue
        # Release ALL allocations belonging to this booking so paired resources are freed
        booking_allocs = db.scalars(
            select(BookingAllocation).where(
                BookingAllocation.booking_id == booking.id,
                BookingAllocation.status == "active",
            )
        ).all()
        for alloc in booking_allocs:
            alloc.status = "released"
        before_status = booking.status
        booking.status = "requested"
        released_booking_ids.append(booking.id)
        write_audit(
            db,
            actor_id=actor.id,
            entity="booking",
            entity_id=booking.id,
            action="breakdown_released",
            before={"status": before_status},
            after={"status": "requested", "breakdown_id": breakdown.id},
            reason=f"Machine {machine.code} broke down: {payload.description}",
        )
        # Notify affected farmer in Hindi
        farmer = db.get(Farmer, booking.farmer_id)
        farmer_user = db.get(User, farmer.user_id) if farmer else None
        service = db.get(Service, booking.service_id)
        if farmer and farmer_user:
            body = render_template(
                "booking_breakdown_reschedule",
                farmer_name=farmer_user.name,
                service_name=service.name if service else "सेवा",
            )
            strategies.notifications.send(
                db,
                channel="whatsapp",
                template_key="booking_breakdown_reschedule",
                body=body,
                language="hi",
                farmer_id=farmer.id,
                user_id=farmer_user.id,
                related_type="booking",
                related_id=booking.id,
            )

    # Notify mechanic(s)
    mechanic_users: list[User] = []
    if payload.mechanic_id is not None:
        mech = db.get(User, payload.mechanic_id)
        if mech:
            mechanic_users.append(mech)
    else:
        mechanic_users = list(
            db.scalars(
                select(User).where(User.role == UserRole.MECHANIC.value, User.is_active.is_(True))
            ).all()
        )
    for mech in mechanic_users:
        body = render_template(
            "mechanic_breakdown_alert",
            machine_code=machine.code,
            description=payload.description,
        )
        strategies.notifications.send(
            db,
            channel="sms",
            template_key="mechanic_breakdown_alert",
            body=body,
            language="hi",
            user_id=mech.id,
            related_type="breakdown",
            related_id=breakdown.id,
        )

    write_audit(
        db,
        actor_id=actor.id,
        entity="machine",
        entity_id=machine.id,
        action="breakdown_reported",
        before={"status": prev_status},
        after={"status": "broken", "breakdown_id": breakdown.id},
    )
    strategies.events.publish(
        "breakdown_reported",
        {
            "db": db,
            "module": "fleet",
            "actor_id": actor.id,
            "actor_name": actor.name,
            "entity_type": "breakdown",
            "entity_id": str(breakdown.id),
            "severity": "critical",
            "title_en": f"Breakdown reported on {machine.code}",
            "title_hi": f"मशीन {machine.code} में खराबी दर्ज हुई",
            "detail_en": f"{payload.description} ({len(released_booking_ids)} booking(s) released)",
            "detail_hi": f"{payload.description} ({len(released_booking_ids)} बुकिंग री-शेड्यूल के लिए मुक्त)",
            "breakdown_id": str(breakdown.id),
            "machine_id": str(machine.id),
            "released_booking_ids": [str(bid) for bid in released_booking_ids],
        },
    )
    db.commit()
    db.refresh(breakdown)
    return BreakdownReportResponse(
        breakdown=breakdown,
        released_booking_ids=released_booking_ids,
    )


def resolve_breakdown(
    db: Session,
    breakdown_id: UUID,
    payload: BreakdownResolveRequest,
    actor: User,
) -> Breakdown:
    breakdown = db.get(Breakdown, breakdown_id)
    if breakdown is None:
        raise NotFoundError("Breakdown not found")
    if breakdown.resolved_at is not None:
        raise ConflictError("Breakdown is already resolved", code="INVALID_STATE_TRANSITION")
    machine = get_machine(db, breakdown.machine_id)
    breakdown.resolved_at = now_utc()
    if payload.notes is not None:
        breakdown.notes = payload.notes
    if payload.mechanic_id is not None:
        breakdown.mechanic_id = payload.mechanic_id
    prev_status = machine.status
    machine.status = "available"
    write_audit(
        db,
        actor_id=actor.id,
        entity="breakdown",
        entity_id=breakdown.id,
        action="resolved",
        before={"machine_status": prev_status},
        after={"machine_status": "available", "resolved_at": breakdown.resolved_at},
    )
    db.commit()
    db.refresh(breakdown)
    return breakdown


# --- Service Logs & Spare Parts ---
def list_service_logs(
    db: Session, machine_id: UUID, limit: int = 50, offset: int = 0
) -> tuple[list[ServiceLog], int]:
    get_machine(db, machine_id)
    stmt = select(ServiceLog).where(ServiceLog.machine_id == machine_id)
    total = db.scalar(select(func.count()).select_from(stmt.subquery())) or 0
    rows = db.scalars(
        stmt.order_by(ServiceLog.performed_at.desc()).limit(limit).offset(offset)
    ).all()
    return list(rows), total


def create_service_log(
    db: Session, machine_id: UUID, payload: ServiceLogCreate, actor: User
) -> ServiceLog:
    machine = get_machine(db, machine_id)
    performed_at = ensure_utc(payload.performed_at) if payload.performed_at else now_utc()
    log = ServiceLog(
        machine_id=machine.id,
        kind=payload.kind,
        at_engine_hours=payload.at_engine_hours,
        cost=quantize_money(payload.cost),
        notes=payload.notes,
        performed_at=performed_at,
    )
    db.add(log)
    db.flush()

    for p in payload.parts:
        part = db.get(SparePart, p.spare_part_id)
        if part is None:
            raise NotFoundError(f"Spare part {p.spare_part_id} not found")
        if part.qty_on_hand < p.qty_used:
            raise ValidationAppError(
                f"Insufficient stock for spare part '{part.sku}' (on hand: {part.qty_on_hand})"
            )
        part.qty_on_hand -= p.qty_used
        db.add(
            ServiceLogPart(
                service_log_id=log.id,
                spare_part_id=part.id,
                qty_used=p.qty_used,
            )
        )

    if payload.kind == "service":
        machine.last_service_at_hours = payload.at_engine_hours
    write_audit(
        db,
        actor_id=actor.id,
        entity="service_log",
        entity_id=log.id,
        action="created",
        after={"machine_id": machine.id, "kind": log.kind, "cost": log.cost},
    )
    db.commit()
    db.refresh(log)
    return log


def list_spare_parts(db: Session, limit: int = 50, offset: int = 0) -> tuple[list[SparePart], int]:
    total = db.scalar(select(func.count(SparePart.id))) or 0
    rows = db.scalars(
        select(SparePart).order_by(SparePart.sku.asc()).limit(limit).offset(offset)
    ).all()
    return list(rows), total


def create_spare_part(db: Session, payload: SparePartCreate, actor: User) -> SparePart:
    if db.scalar(select(SparePart).where(SparePart.sku == payload.sku)):
        raise ConflictError(f"Spare part SKU '{payload.sku}' already exists")
    part = SparePart(**payload.model_dump())
    db.add(part)
    db.flush()
    write_audit(
        db,
        actor_id=actor.id,
        entity="spare_part",
        entity_id=part.id,
        action="created",
        after=payload.model_dump(),
    )
    db.commit()
    db.refresh(part)
    return part


def update_spare_part(
    db: Session, part_id: UUID, payload: SparePartUpdate, actor: User
) -> SparePart:
    part = db.get(SparePart, part_id)
    if part is None:
        raise NotFoundError("Spare part not found")
    data = payload.model_dump(exclude_unset=True)
    before = {k: getattr(part, k) for k in data}
    for k, v in data.items():
        setattr(part, k, v)
    write_audit(
        db,
        actor_id=actor.id,
        entity="spare_part",
        entity_id=part.id,
        action="updated",
        before=before,
        after=data,
    )
    db.commit()
    db.refresh(part)
    return part


def adjust_spare_part(
    db: Session, part_id: UUID, payload: SparePartAdjustRequest, actor: User
) -> SparePart:
    part = db.get(SparePart, part_id)
    if part is None:
        raise NotFoundError("Spare part not found")
    new_qty = part.qty_on_hand + payload.delta
    if new_qty < 0:
        raise ValidationAppError("Spare part quantity cannot be negative")
    before_qty = part.qty_on_hand
    part.qty_on_hand = new_qty
    write_audit(
        db,
        actor_id=actor.id,
        entity="spare_part",
        entity_id=part.id,
        action="adjusted",
        before={"qty_on_hand": before_qty},
        after={"qty_on_hand": new_qty, "delta": payload.delta},
        reason=payload.reason,
    )
    db.commit()
    db.refresh(part)
    return part
