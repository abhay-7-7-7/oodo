from datetime import date, datetime, timedelta
from uuid import UUID

from sqlalchemy import and_, func, select
from sqlalchemy.dialects.postgresql import Range
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, selectinload

from app.core.audit import write_audit
from app.core.exceptions import (
    ConflictError,
    ForbiddenError,
    NotFoundError,
    ResourceConflictError,
    TravelInfeasibleError,
    ValidationAppError,
)
from app.core.strategies import CandidateBooking, Strategies, build_default_strategies
from app.core.time_utils import ensure_utc, is_within_business_window, to_business_tz
from app.modules.auth.models import User, UserRole
from app.modules.bookings.models import Booking, BookingAllocation
from app.modules.bookings.schemas import (
    AllocationOut,
    AvailabilityResponse,
    AvailableMachineOut,
    AvailableOperatorOut,
    BookingCreate,
    BookingOut,
    BookingScheduleRequest,
    BookingScheduleResponse,
    BookingUpdate,
    BulkBookingCreate,
    ScheduleBoardItem,
)
from app.modules.bookings.travel import (
    advisory_lock_resources,
    build_travel_infeasible_details,
    check_resource_travel,
    choose_primary_machine_obj,
)
from app.modules.fleet.models import Machine, Operator, OperatorLeave
from app.modules.jobs.models import Job
from app.modules.master.models import Farmer, Field, Service
from app.modules.master.service import get_farmer_by_user
from app.modules.notifications.service import render_template

ALLOWED_TRANSITIONS: dict[str, set[str]] = {
    "requested": {"scheduled", "cancelled"},
    "scheduled": {"in_progress", "requested", "cancelled"},
    "in_progress": {"completed"},
    "completed": {"verified"},
    "verified": set(),
    "cancelled": set(),
}


def transition_booking_status(
    db: Session,
    booking: Booking,
    target_status: str,
    actor_id: UUID | None,
    *,
    reason: str | None = None,
) -> None:
    if booking.status == target_status:
        return
    allowed = ALLOWED_TRANSITIONS.get(booking.status, set())
    if target_status not in allowed:
        raise ConflictError(
            f"Invalid booking transition: '{booking.status}' -> '{target_status}'",
            code="INVALID_STATE_TRANSITION",
        )
    before_status = booking.status
    booking.status = target_status
    write_audit(
        db,
        actor_id=actor_id,
        entity="booking",
        entity_id=booking.id,
        action="status_changed",
        before={"status": before_status},
        after={"status": target_status},
        reason=reason,
    )


def _alloc_to_out(a: BookingAllocation) -> AllocationOut:
    return AllocationOut(
        id=a.id,
        booking_id=a.booking_id,
        resource_type=a.resource_type,
        resource_id=a.resource_id,
        start=a.during.lower,
        end=a.during.upper,
        status=a.status,
    )


def _choose_primary_machine(machines: list[Machine]) -> UUID | None:
    if not machines:
        return None
    for preferred in ("tractor", "combine_harvester", "straw_reaper", "seed_drill"):
        for m in machines:
            if m.type == preferred:
                return m.id
    return machines[0].id


def _load_service_with_reqs(db: Session, service_id: UUID) -> Service:
    svc = db.scalar(
        select(Service).options(selectinload(Service.requirements)).where(Service.id == service_id)
    )
    if svc is None:
        raise NotFoundError("Service not found")
    return svc


def _busy_resource_ids(db: Session, start_utc: datetime, buffered_end_utc: datetime) -> set[UUID]:
    target_range = Range(start_utc, buffered_end_utc, bounds="[)")
    rows = db.scalars(
        select(BookingAllocation.resource_id).where(
            BookingAllocation.status == "active",
            BookingAllocation.during.op("&&")(target_range),
        )
    ).all()
    return set(rows)


def _eligible_operators(
    db: Session,
    required_types: set[str],
    start_utc: datetime,
    end_utc: datetime,
    busy_ids: set[UUID],
) -> list[tuple[Operator, User]]:
    start_local = to_business_tz(start_utc)
    end_local = to_business_tz(end_utc)
    work_date = start_local.date()
    weekday = start_local.weekday()

    rows = db.execute(
        select(Operator, User)
        .join(User, Operator.user_id == User.id)
        .where(Operator.is_active.is_(True), User.is_active.is_(True))
        .order_by(User.name.asc())
    ).all()

    on_leave_ids = set(
        db.scalars(
            select(OperatorLeave.operator_id).where(
                OperatorLeave.from_date <= work_date,
                OperatorLeave.to_date >= work_date,
            )
        ).all()
    )

    eligible: list[tuple[Operator, User]] = []
    for op, user in rows:
        if op.id in busy_ids or op.id in on_leave_ids:
            continue
        if weekday not in (op.works_days or []):
            continue
        op_skills = set(op.skills or [])
        if not required_types.issubset(op_skills):
            continue
        if start_local.time() < op.shift_start or end_local.time() > op.shift_end:
            continue
        eligible.append((op, user))
    return eligible


def _find_availability(
    db: Session,
    service: Service,
    start_utc: datetime,
    end_utc: datetime,
    strategies: Strategies,
    village_id: UUID | None = None,
) -> tuple[dict[str, list[Machine]], list[tuple[Operator, User]], datetime]:
    buffer = strategies.travel_time.buffer_after(village_id=village_id, service_id=service.id)
    buffered_end = end_utc + buffer
    busy_ids = _busy_resource_ids(db, start_utc, buffered_end)

    req_types = {r.machine_type for r in service.requirements}
    free_machines: dict[str, list[Machine]] = {t: [] for t in req_types}
    if req_types:
        machines = db.scalars(
            select(Machine)
            .where(Machine.type.in_(req_types), Machine.status == "available")
            .order_by(Machine.code.asc())
        ).all()
        for m in machines:
            if m.id not in busy_ids:
                free_machines.setdefault(m.type, []).append(m)

    free_ops: list[tuple[Operator, User]] = []
    if service.needs_operator:
        free_ops = _eligible_operators(db, req_types, start_utc, end_utc, busy_ids)
    return free_machines, free_ops, buffered_end


def check_availability(
    db: Session,
    service_id: UUID,
    start: datetime,
    end: datetime,
    strategies: Strategies,
    *,
    village_id: UUID | None = None,
) -> AvailabilityResponse:
    start_utc = ensure_utc(start)
    end_utc = ensure_utc(end)
    if end_utc <= start_utc:
        raise ValidationAppError("end must be after start")
    service = _load_service_with_reqs(db, service_id)
    free_machines, free_ops, buffered_end = _find_availability(
        db, service, start_utc, end_utc, strategies, village_id=village_id
    )
    reqs = [(r.machine_type, r.qty) for r in service.requirements]
    selection = strategies.allocation.select(
        requirements=reqs,
        available_machines_by_type={k: [m.id for m in v] for k, v in free_machines.items()},
        available_operators=[op.id for op, _u in free_ops],
        needs_operator=service.needs_operator,
    )

    # Determine primary machine speed type for operator travel checks
    all_free_machines = [m for ms in free_machines.values() for m in ms]
    primary_for_op = choose_primary_machine_obj(all_free_machines)
    op_speed_type = primary_for_op.type if primary_for_op else "tractor"

    machines_out: dict[str, list[AvailableMachineOut]] = {}
    for mtype, mlist in free_machines.items():
        enriched: list[AvailableMachineOut] = []
        for m in mlist:
            out = AvailableMachineOut.model_validate(m)
            if village_id is not None:
                chk = check_resource_travel(
                    db,
                    resource_id=m.id,
                    resource_type="machine",
                    resource_label=m.code,
                    speed_machine_type=m.type,
                    target_village_id=village_id,
                    start_utc=start_utc,
                    end_utc=end_utc,
                    strategies=strategies,
                )
                out.travel_minutes_from_previous = chk.travel_minutes_from_previous
                out.earliest_feasible_start = chk.earliest_feasible_start
            enriched.append(out)
        machines_out[mtype] = enriched

    ops_out: list[AvailableOperatorOut] = []
    for op, u in free_ops:
        t_mins: float | None = None
        e_start: datetime | None = None
        if village_id is not None:
            chk = check_resource_travel(
                db,
                resource_id=op.id,
                resource_type="operator",
                resource_label=u.name,
                speed_machine_type=op_speed_type,
                target_village_id=village_id,
                start_utc=start_utc,
                end_utc=end_utc,
                strategies=strategies,
                shift_start=op.shift_start,
            )
            t_mins = chk.travel_minutes_from_previous
            e_start = chk.earliest_feasible_start
        ops_out.append(
            AvailableOperatorOut(
                id=op.id,
                name=u.name,
                skills=list(op.skills or []),
                travel_minutes_from_previous=t_mins,
                earliest_feasible_start=e_start,
            )
        )

    return AvailabilityResponse(
        service_id=service.id,
        start=start_utc,
        end=end_utc,
        buffered_end=buffered_end,
        free_machines=machines_out,
        free_operators=ops_out,
        can_schedule=selection is not None and is_within_business_window(start_utc, end_utc),
    )


def create_booking_internal(
    db: Session,
    payload: BookingCreate,
    *,
    actor: User,
    strategies: Strategies,
    parent_booking_id: UUID | None = None,
    commit: bool = True,
) -> Booking:
    farmer = db.get(Farmer, payload.farmer_id)
    if farmer is None:
        raise NotFoundError("Farmer not found")
    field = db.get(Field, payload.field_id)
    if field is None:
        raise NotFoundError("Field not found")
    if field.farmer_id != farmer.id:
        raise ValidationAppError("Field does not belong to this farmer")
    service = db.get(Service, payload.service_id)
    if service is None:
        raise NotFoundError("Service not found")
    if not service.active:
        raise ValidationAppError("Service is not active")

    est_minutes = strategies.duration.estimate_minutes(
        field.area_acres, service.throughput_acres_per_hour
    )
    deadline_utc: datetime | None = (
        ensure_utc(payload.deadline)
        if payload.deadline is not None
        else strategies.urgency.compute_deadline(
            db,
            crop=field.crop,
            service_id=service.id,
            requested_date=payload.requested_date,
        )
    )
    booking = Booking(
        farmer_id=farmer.id,
        field_id=field.id,
        service_id=service.id,
        group_id=payload.group_id if payload.group_id is not None else farmer.group_id,
        source=payload.source,
        requested_date=payload.requested_date,
        deadline=deadline_utc,
        preferred_window_start=(
            ensure_utc(payload.preferred_window_start) if payload.preferred_window_start else None
        ),
        preferred_window_end=(
            ensure_utc(payload.preferred_window_end) if payload.preferred_window_end else None
        ),
        area_acres=field.area_acres,
        est_duration_minutes=est_minutes,
        status="requested",
        notes=payload.notes,
        created_by=actor.id,
        parent_booking_id=parent_booking_id,
    )
    db.add(booking)
    db.flush()
    write_audit(
        db,
        actor_id=actor.id,
        entity="booking",
        entity_id=booking.id,
        action="created",
        after={
            "farmer_id": booking.farmer_id,
            "service_id": booking.service_id,
            "area_acres": str(booking.area_acres),
            "status": booking.status,
            "parent_booking_id": parent_booking_id,
        },
    )
    farmer_user = db.get(User, farmer.user_id)
    farmer_name = farmer_user.name if farmer_user else "Farmer"
    strategies.events.publish(
        "booking_created",
        {
            "db": db,
            "module": "bookings",
            "actor_id": actor.id,
            "actor_name": actor.name,
            "entity_type": "booking",
            "entity_id": str(booking.id),
            "farmer_id": farmer.id,
            "severity": "info",
            "title_en": f"Booking created for {farmer_name}",
            "title_hi": f"{farmer_name} की बुकिंग दर्ज हुई",
            "detail_en": f"{service.name} ({booking.area_acres} ac) on {booking.requested_date}",
            "detail_hi": f"{service.name} ({booking.area_acres} एकड़), तारीख {booking.requested_date}",
        },
    )
    if (
        commit
        and parent_booking_id is None
        and getattr(strategies.queue, "name", "") == "fairqueue"
    ):
        _emit_fairqueue_rank_activity(
            db,
            booking=booking,
            farmer_name=farmer_name,
            actor=actor,
            strategies=strategies,
        )
    if commit:
        db.commit()
        db.refresh(booking)
    return booking


def _emit_fairqueue_rank_activity(
    db: Session,
    *,
    booking: Booking,
    farmer_name: str,
    actor: User,
    strategies: Strategies,
) -> None:
    try:
        from app.algorithms.fairqueue_scoring import FairQueueParams, FairQueueWeights, rank_queue
        from app.core.strategies import FixedTravelTimeProvider
        from app.core.time_utils import now_utc
        from app.modules.fairqueue.models import FairQueueConfig
        from app.modules.fairqueue.service import _build_entries_and_meta, _load_active_overrides

        cfg = db.scalar(select(FairQueueConfig).where(FairQueueConfig.is_active.is_(True)))
        if cfg is None:
            return
        ref_now = now_utc()
        fixed_provider = isinstance(strategies.travel_time, FixedTravelTimeProvider)
        weights = FairQueueWeights.from_dict(cfg.weights)
        params = FairQueueParams.from_dict(cfg.params, fixed_provider=fixed_provider)
        inputs_with, _ = _build_entries_and_meta(
            db, strategies=strategies, params=params, now=ref_now
        )
        overrides = _load_active_overrides(db, ref_now)
        ranked_with = rank_queue(inputs_with, params, weights, ref_now, overrides=overrides)
        inputs_without = [i for i in inputs_with if i.booking_id != str(booking.id)]
        ranked_without = rank_queue(inputs_without, params, weights, ref_now, overrides=overrides)
        old_ranks = {r.booking_id: r.rank for r in ranked_without}
        displaced = sum(
            1 for r in ranked_with if r.booking_id in old_ranks and r.rank > old_ranks[r.booking_id]
        )
        me = next((r for r in ranked_with if r.booking_id == str(booking.id)), None)
        if me is None:
            return
        q_size = len(ranked_with)
        strategies.events.publish(
            "fairqueue_ranked",
            {
                "db": db,
                "module": "fairqueue",
                "actor_id": actor.id,
                "actor_name": actor.name,
                "entity_type": "booking",
                "entity_id": str(booking.id),
                "farmer_id": booking.farmer_id,
                "severity": "info",
                "title_en": f"{farmer_name}'s booking ranked #{me.rank} of {q_size}, {displaced} bookings moved down",
                "title_hi": f"{farmer_name} की बुकिंग #{me.rank}/{q_size} पर आई, {displaced} बुकिंग नीचे गईं",
                "detail_en": f"FairQueue score {me.score:.2f} (displaced {displaced} queued booking(s))",
                "detail_hi": f"फेयरक्यू स्कोर {me.score:.2f} ({displaced} कतारबद्ध बुकिंग प्रभावित)",
            },
        )
    except Exception:
        return


def create_bulk_bookings(
    db: Session,
    payload: BulkBookingCreate,
    actor: User,
    strategies: Strategies,
) -> list[Booking]:
    created: list[Booking] = []
    for item in payload.items:
        b = create_booking_internal(
            db,
            BookingCreate(
                farmer_id=item.farmer_id,
                field_id=item.field_id,
                service_id=payload.service_id,
                group_id=payload.group_id,
                source=payload.source,
                requested_date=payload.requested_date,
                notes=item.notes,
            ),
            actor=actor,
            strategies=strategies,
            commit=False,
        )
        created.append(b)
    db.commit()
    for b in created:
        db.refresh(b)
    return created


def list_bookings(
    db: Session,
    current_user: User,
    *,
    status: str | None = None,
    village_id: UUID | None = None,
    service_id: UUID | None = None,
    farmer_id: UUID | None = None,
    from_date: date | None = None,
    to_date: date | None = None,
    limit: int = 50,
    offset: int = 0,
) -> tuple[list[Booking], int]:
    stmt = select(Booking)
    if current_user.role == UserRole.FARMER.value:
        farmer = get_farmer_by_user(db, current_user.id)
        if farmer is None:
            return [], 0
        stmt = stmt.where(Booking.farmer_id == farmer.id)
    elif farmer_id is not None:
        stmt = stmt.where(Booking.farmer_id == farmer_id)

    if status:
        stmt = stmt.where(Booking.status == status)
    if service_id:
        stmt = stmt.where(Booking.service_id == service_id)
    if from_date:
        stmt = stmt.where(Booking.requested_date >= from_date)
    if to_date:
        stmt = stmt.where(Booking.requested_date <= to_date)
    if village_id:
        stmt = stmt.join(Field, Booking.field_id == Field.id).where(Field.village_id == village_id)

    total = db.scalar(select(func.count()).select_from(stmt.subquery())) or 0
    rows = db.scalars(
        stmt.order_by(Booking.requested_date.asc(), Booking.created_at.asc())
        .limit(limit)
        .offset(offset)
    ).all()
    return list(rows), total


def get_booking(db: Session, current_user: User, booking_id: UUID) -> Booking:
    booking = db.get(Booking, booking_id)
    if booking is None:
        raise NotFoundError("Booking not found")
    if current_user.role == UserRole.FARMER.value:
        farmer = get_farmer_by_user(db, current_user.id)
        if farmer is None or booking.farmer_id != farmer.id:
            raise ForbiddenError("Farmers can only view their own bookings")
    return booking


def update_booking(db: Session, booking_id: UUID, payload: BookingUpdate, actor: User) -> Booking:
    booking = db.get(Booking, booking_id)
    if booking is None:
        raise NotFoundError("Booking not found")
    if booking.status in {"completed", "verified", "cancelled"}:
        raise ConflictError(
            f"Cannot update booking in status '{booking.status}'",
            code="INVALID_STATE_TRANSITION",
        )
    data = payload.model_dump(exclude_unset=True)
    before = {k: getattr(booking, k) for k in data}
    for k, v in data.items():
        if k in {"deadline", "preferred_window_start", "preferred_window_end"} and v is not None:
            v = ensure_utc(v)
        setattr(booking, k, v)
    write_audit(
        db,
        actor_id=actor.id,
        entity="booking",
        entity_id=booking.id,
        action="updated",
        before=before,
        after=data,
    )
    db.commit()
    db.refresh(booking)
    return booking


def cancel_booking(
    db: Session,
    booking_id: UUID,
    actor: User,
    reason: str | None = None,
    *,
    strategies: Strategies | None = None,
) -> Booking:
    booking = db.get(Booking, booking_id)
    if booking is None:
        raise NotFoundError("Booking not found")
    transition_booking_status(db, booking, "cancelled", actor.id, reason=reason)
    active_allocs = db.scalars(
        select(BookingAllocation).where(
            BookingAllocation.booking_id == booking.id,
            BookingAllocation.status == "active",
        )
    ).all()
    for alloc in active_allocs:
        alloc.status = "released"
    strat = strategies or build_default_strategies()
    strat.events.publish(
        "booking_cancelled",
        {
            "db": db,
            "module": "bookings",
            "actor_id": actor.id,
            "actor_name": actor.name,
            "entity_type": "booking",
            "entity_id": str(booking.id),
            "farmer_id": booking.farmer_id,
            "severity": "warning",
            "title_en": f"Booking {str(booking.id)[:8]} cancelled",
            "title_hi": f"बुकिंग {str(booking.id)[:8]} रद्द की गई",
            "detail_en": reason or "Cancelled by staff/farmer",
            "detail_hi": reason or "बुकिंग रद्द कर दी गई",
        },
    )
    db.commit()
    db.refresh(booking)
    return booking


def get_booking_queue(
    db: Session,
    strategies: Strategies,
    *,
    limit: int = 50,
    offset: int = 0,
) -> tuple[list[BookingOut], int]:
    if getattr(strategies.queue, "name", "fifo") == "fairqueue":
        from app.algorithms.fairqueue_scoring import (
            FairQueueParams,
            FairQueueWeights,
            rank_queue,
        )
        from app.core.strategies import FixedTravelTimeProvider
        from app.core.time_utils import now_utc
        from app.modules.fairqueue.service import (
            _build_entries_and_meta,
            _load_active_overrides,
            get_active_config,
        )

        ref_now = now_utc()
        cfg = get_active_config(db)
        fixed_provider = isinstance(strategies.travel_time, FixedTravelTimeProvider)
        weights = FairQueueWeights.from_dict(cfg.weights)
        params = FairQueueParams.from_dict(cfg.params, fixed_provider=fixed_provider)
        inputs, meta = _build_entries_and_meta(
            db, strategies=strategies, params=params, now=ref_now
        )
        overrides = _load_active_overrides(db, ref_now)
        ranked = rank_queue(inputs, params, weights, ref_now, overrides=overrides)
        total = len(ranked)
        page = ranked[offset : offset + limit]
        items: list[BookingOut] = []
        for entry in page:
            m = meta.get(entry.booking_id, {})
            booking = m.get("booking") or db.get(Booking, UUID(entry.booking_id))
            if booking is None:
                continue
            out = BookingOut.model_validate(booking)
            u_src = m.get("urgency_source", "crop_window")
            out.score = entry.score
            out.rank = entry.rank
            out.factors = {
                k: ({**v.as_dict(), "source": u_src} if k == "U" else v.as_dict())
                for k, v in entry.factors.items()
            }
            out.flags = entry.flags
            out.explanation = entry.explanation
            out.explanation_hi = entry.explanation_hi
            out.urgency_source = u_src
            items.append(out)
        return items, total

    rows = db.scalars(select(Booking).where(Booking.status == "requested")).all()
    by_id = {b.id: b for b in rows}
    ordered_candidates = strategies.queue.order(
        [CandidateBooking(id=b.id, created_at=b.created_at) for b in rows]
    )
    ordered = [by_id[c.id] for c in ordered_candidates]
    total = len(ordered)
    page_rows = ordered[offset : offset + limit]
    return [BookingOut.model_validate(r) for r in page_rows], total


def _resolve_explicit_or_strategy_resources(
    db: Session,
    service: Service,
    payload: BookingScheduleRequest,
    start_utc: datetime,
    end_utc: datetime,
    strategies: Strategies,
    village_id: UUID,
) -> tuple[list[Machine], Operator | None, datetime]:
    buffer = strategies.travel_time.buffer_after(village_id=village_id, service_id=service.id)
    buffered_end = end_utc + buffer
    req_map = {r.machine_type: r.qty for r in service.requirements}
    req_types = set(req_map.keys())

    if payload.machine_ids is not None or payload.operator_id is not None:
        selected_machines: list[Machine] = []
        if payload.machine_ids is not None:
            machines = list(
                db.scalars(select(Machine).where(Machine.id.in_(payload.machine_ids))).all()
            )
            if len(machines) != len(set(payload.machine_ids)):
                raise NotFoundError("One or more specified machines were not found")
            type_counts: dict[str, int] = {}
            for m in machines:
                if m.status != "available":
                    raise ConflictError(
                        f"Machine '{m.code}' is not available (status={m.status})",
                        code="RESOURCE_CONFLICT",
                    )
                type_counts[m.type] = type_counts.get(m.type, 0) + 1
            for mtype, qty in req_map.items():
                if type_counts.get(mtype, 0) < qty:
                    raise ValidationAppError(
                        f"Service requires {qty} '{mtype}' machine(s), got {type_counts.get(mtype, 0)}"
                    )
            selected_machines = machines
        else:
            free_machines, _free_ops, _ = _find_availability(
                db, service, start_utc, end_utc, strategies, village_id=village_id
            )
            sel = strategies.allocation.select(
                requirements=[(r.machine_type, r.qty) for r in service.requirements],
                available_machines_by_type={k: [m.id for m in v] for k, v in free_machines.items()},
                available_operators=[],
                needs_operator=False,
            )
            if sel is None:
                raise ResourceConflictError("No eligible machines available for this slot")
            id_map = {m.id: m for ms in free_machines.values() for m in ms}
            selected_machines = [id_map[mid] for mid in sel.machine_ids]

        selected_op: Operator | None = None
        if service.needs_operator:
            if payload.operator_id is not None:
                op = db.get(Operator, payload.operator_id)
                if op is None or not op.is_active:
                    raise NotFoundError("Specified operator not found or inactive")
                start_local = to_business_tz(start_utc)
                end_local = to_business_tz(end_utc)
                if not req_types.issubset(set(op.skills or [])):
                    raise ValidationAppError("Operator lacks required machine skills")
                if start_local.weekday() not in (op.works_days or []):
                    raise ValidationAppError("Operator does not work on this weekday")
                if start_local.time() < op.shift_start or end_local.time() > op.shift_end:
                    raise ValidationAppError("Slot is outside operator's shift hours")
                on_leave = db.scalar(
                    select(OperatorLeave).where(
                        OperatorLeave.operator_id == op.id,
                        OperatorLeave.from_date <= start_local.date(),
                        OperatorLeave.to_date >= start_local.date(),
                    )
                )
                if on_leave is not None:
                    raise ConflictError(
                        "Operator is on leave for the requested date",
                        code="RESOURCE_CONFLICT",
                    )
                selected_op = op
            else:
                busy_ids = _busy_resource_ids(db, start_utc, buffered_end)
                free_ops = _eligible_operators(db, req_types, start_utc, end_utc, busy_ids)
                if not free_ops:
                    raise ResourceConflictError("No eligible operator available for this slot")
                selected_op = free_ops[0][0]
        return selected_machines, selected_op, buffered_end

    # Strategy-based automatic selection
    free_machines, free_ops, buffered_end = _find_availability(
        db, service, start_utc, end_utc, strategies, village_id=village_id
    )
    avail_m_ids: dict[str, list[UUID]] = {k: [m.id for m in v] for k, v in free_machines.items()}
    avail_op_ids: list[UUID] = [op.id for op, _u in free_ops]

    if getattr(strategies.allocation, "name", "first") == "nearest":
        from app.core.time_utils import business_day_bounds_utc

        local_date = to_business_tz(start_utc).date()
        day_s, day_e = business_day_bounds_utc(local_date)
        all_cand_ids = [m.id for ms in free_machines.values() for m in ms] + [
            op.id for op, _u in free_ops
        ]
        load_map = (
            dict(
                db.execute(
                    select(BookingAllocation.resource_id, func.count(BookingAllocation.id))
                    .where(
                        BookingAllocation.resource_id.in_(all_cand_ids),
                        BookingAllocation.status == "active",
                        func.upper(BookingAllocation.during) > day_s,
                        func.lower(BookingAllocation.during) < day_e,
                    )
                    .group_by(BookingAllocation.resource_id)
                ).all()
            )
            if all_cand_ids
            else {}
        )

        # Rank feasible machines first by (incoming_travel_minutes, day_load, code)
        ranked_m: dict[str, list[UUID]] = {}
        for mtype, mlist in free_machines.items():
            feas_rows: list[tuple[UUID, float, int, str]] = []
            infeas_rows: list[tuple[UUID, float, int, str]] = []
            for m in mlist:
                chk = check_resource_travel(
                    db,
                    resource_id=m.id,
                    resource_type="machine",
                    resource_label=m.code,
                    speed_machine_type=m.type,
                    target_village_id=village_id,
                    start_utc=start_utc,
                    end_utc=end_utc,
                    strategies=strategies,
                )
                tup = (m.id, chk.travel_minutes_from_previous, int(load_map.get(m.id, 0)), m.code)
                (feas_rows if chk.feasible else infeas_rows).append(tup)
            chosen_rows = feas_rows if feas_rows else infeas_rows
            ranked_m[mtype] = [r[0] for r in sorted(chosen_rows, key=lambda c: (c[1], c[2], c[3]))]
        avail_m_ids = ranked_m

        primary_m = choose_primary_machine_obj(
            [
                m
                for ms in free_machines.values()
                for m in ms
                if m.id in {x for xs in ranked_m.values() for x in xs[:1]}
            ]
        )
        op_speed_type = primary_m.type if primary_m else "tractor"
        feas_ops: list[tuple[UUID, float, int, str]] = []
        infeas_ops: list[tuple[UUID, float, int, str]] = []
        for op, u in free_ops:
            chk = check_resource_travel(
                db,
                resource_id=op.id,
                resource_type="operator",
                resource_label=u.name,
                speed_machine_type=op_speed_type,
                target_village_id=village_id,
                start_utc=start_utc,
                end_utc=end_utc,
                strategies=strategies,
                shift_start=op.shift_start,
            )
            tup = (op.id, chk.travel_minutes_from_previous, int(load_map.get(op.id, 0)), u.name)
            (feas_ops if chk.feasible else infeas_ops).append(tup)
        chosen_ops = feas_ops if feas_ops else infeas_ops
        avail_op_ids = [r[0] for r in sorted(chosen_ops, key=lambda c: (c[1], c[2], c[3]))]

    sel = strategies.allocation.select(
        requirements=[(r.machine_type, r.qty) for r in service.requirements],
        available_machines_by_type=avail_m_ids,
        available_operators=avail_op_ids,
        needs_operator=service.needs_operator,
    )
    if sel is None:
        raise ResourceConflictError("No eligible machines and operator available for this slot")

    m_map = {m.id: m for ms in free_machines.values() for m in ms}
    op_map = {op.id: op for op, _u in free_ops}
    return (
        [m_map[mid] for mid in sel.machine_ids],
        op_map[sel.operator_id] if sel.operator_id else None,
        buffered_end,
    )


def _is_exclusion_violation(exc: IntegrityError) -> bool:
    orig = exc.orig
    sqlstate = getattr(orig, "sqlstate", None) or getattr(orig, "pgcode", None)
    if sqlstate == "23P01":
        return True
    return "excl_booking_allocations_no_overlap" in str(orig)


def _enforce_travel_feasibility(
    db: Session,
    *,
    service: Service,
    selected_machines: list[Machine],
    selected_op: Operator | None,
    target_village_id: UUID,
    start_utc: datetime,
    end_utc: datetime,
    duration_minutes: int,
    strategies: Strategies,
    exclude_booking_id: UUID | None = None,
) -> None:
    """Acquire advisory locks per resource and verify travel feasibility."""
    lock_ids = [m.id for m in selected_machines]
    if selected_op is not None:
        lock_ids.append(selected_op.id)
    advisory_lock_resources(db, lock_ids)

    primary = choose_primary_machine_obj(selected_machines)
    op_speed_type = primary.type if primary else "tractor"

    failed_check = None
    for m in selected_machines:
        chk = check_resource_travel(
            db,
            resource_id=m.id,
            resource_type="machine",
            resource_label=m.code,
            speed_machine_type=m.type,
            target_village_id=target_village_id,
            start_utc=start_utc,
            end_utc=end_utc,
            strategies=strategies,
            exclude_booking_id=exclude_booking_id,
        )
        if not chk.feasible:
            failed_check = chk
            break

    if failed_check is None and selected_op is not None:
        op_user = db.get(User, selected_op.user_id)
        chk = check_resource_travel(
            db,
            resource_id=selected_op.id,
            resource_type="operator",
            resource_label=op_user.name if op_user else str(selected_op.id),
            speed_machine_type=op_speed_type,
            target_village_id=target_village_id,
            start_utc=start_utc,
            end_utc=end_utc,
            strategies=strategies,
            shift_start=selected_op.shift_start,
            exclude_booking_id=exclude_booking_id,
        )
        if not chk.feasible:
            failed_check = chk

    if failed_check is not None:
        if failed_check.direction == "overlap":
            raise ResourceConflictError(
                message=failed_check.reason
                or "One or more requested resources are already booked in this window"
            )
        free_machines, free_ops, _ = _find_availability(
            db, service, start_utc, end_utc, strategies, village_id=target_village_id
        )
        details = build_travel_infeasible_details(
            db,
            failed_check=failed_check,
            service=service,
            machines=selected_machines,
            operator=selected_op,
            candidate_machines_by_type=free_machines,
            candidate_operators=free_ops,
            target_village_id=target_village_id,
            start_utc=start_utc,
            end_utc=end_utc,
            duration_minutes=duration_minutes,
            strategies=strategies,
            exclude_booking_id=exclude_booking_id,
        )
        strategies.events.publish(
            "travel_infeasible",
            {
                "db": db,
                "separate_tx": True,
                "module": "georoute",
                "entity_type": "resource",
                "entity_id": str(failed_check.resource_id),
                "severity": "warning",
                "title_en": f"Travel infeasible for {failed_check.resource_label}",
                "title_hi": f"{failed_check.resource_label} के लिए यात्रा समय अपर्याप्त",
                "detail_en": (
                    f"Needs {details.get('needed_minutes')} min, "
                    f"only {details.get('available_minutes')} min available"
                ),
                "detail_hi": (
                    f"{details.get('needed_minutes')} मिनट आवश्यक, "
                    f"केवल {details.get('available_minutes')} मिनट उपलब्ध"
                ),
            },
        )
        raise TravelInfeasibleError(
            message=failed_check.reason or "Resource cannot reach this village in time",
            details=details,
        )


def schedule_booking(
    db: Session,
    booking_id: UUID,
    payload: BookingScheduleRequest,
    actor: User,
    strategies: Strategies,
) -> BookingScheduleResponse:
    booking = db.get(Booking, booking_id)
    if booking is None:
        raise NotFoundError("Booking not found")
    if booking.status != "requested":
        raise ConflictError(
            f"Cannot schedule booking in status '{booking.status}'",
            code="INVALID_STATE_TRANSITION",
        )

    service = _load_service_with_reqs(db, booking.service_id)
    field = db.get(Field, booking.field_id)
    if field is None:
        raise NotFoundError("Booking field not found")

    start_utc = ensure_utc(payload.start)
    end_utc = start_utc + timedelta(minutes=booking.est_duration_minutes)
    if not is_within_business_window(start_utc, end_utc):
        raise ValidationAppError(
            "Scheduled slot must stay within business hours (06:00-20:00 Asia/Kolkata)"
        )

    selected_machines, selected_op, buffered_end = _resolve_explicit_or_strategy_resources(
        db, service, payload, start_utc, end_utc, strategies, field.village_id
    )

    _enforce_travel_feasibility(
        db,
        service=service,
        selected_machines=selected_machines,
        selected_op=selected_op,
        target_village_id=field.village_id,
        start_utc=start_utc,
        end_utc=end_utc,
        duration_minutes=booking.est_duration_minutes,
        strategies=strategies,
    )

    alloc_range = Range(start_utc, buffered_end, bounds="[)")
    new_allocs: list[BookingAllocation] = []
    for m in selected_machines:
        new_allocs.append(
            BookingAllocation(
                booking_id=booking.id,
                resource_type="machine",
                resource_id=m.id,
                village_id=field.village_id,
                during=alloc_range,
                status="active",
            )
        )
    if selected_op is not None:
        new_allocs.append(
            BookingAllocation(
                booking_id=booking.id,
                resource_type="operator",
                resource_id=selected_op.id,
                village_id=field.village_id,
                during=alloc_range,
                status="active",
            )
        )

    try:
        db.add_all(new_allocs)
        db.flush()

        existing_job = db.scalar(select(Job).where(Job.booking_id == booking.id))
        primary_machine_id = _choose_primary_machine(selected_machines)
        if existing_job is None:
            job = Job(
                booking_id=booking.id,
                operator_id=selected_op.id if selected_op else None,
                primary_machine_id=primary_machine_id,
                status="assigned",
            )
            db.add(job)
            db.flush()
        else:
            job = existing_job
            job.operator_id = selected_op.id if selected_op else None
            job.primary_machine_id = primary_machine_id
            job.status = "assigned"

        transition_booking_status(
            db,
            booking,
            "scheduled",
            actor.id,
            reason=f"Scheduled for {to_business_tz(start_utc).isoformat()}",
        )

        # Queue Hindi confirmation notification
        farmer = db.get(Farmer, booking.farmer_id)
        farmer_user = db.get(User, farmer.user_id) if farmer else None
        if farmer and farmer_user:
            start_local = to_business_tz(start_utc)
            end_local = to_business_tz(end_utc)
            body = render_template(
                "booking_scheduled",
                farmer_name=farmer_user.name,
                service_name=service.name,
                date=start_local.strftime("%d-%m-%Y"),
                start_time=start_local.strftime("%H:%M"),
                end_time=end_local.strftime("%H:%M"),
            )
            strategies.notifications.send(
                db,
                channel="whatsapp",
                template_key="booking_scheduled",
                body=body,
                language="hi",
                farmer_id=farmer.id,
                user_id=farmer_user.id,
                related_type="booking",
                related_id=booking.id,
            )

        strategies.events.publish(
            "booking_scheduled",
            {
                "db": db,
                "module": "bookings",
                "actor_id": actor.id,
                "actor_name": actor.name,
                "entity_type": "booking",
                "entity_id": str(booking.id),
                "farmer_id": booking.farmer_id,
                "severity": "success",
                "title_en": f"Booking {str(booking.id)[:8]} scheduled ({service.name})",
                "title_hi": f"बुकिंग {str(booking.id)[:8]} शेड्यूल हुई ({service.name})",
                "detail_en": f"Slot {to_business_tz(start_utc).strftime('%d %b %H:%M')} with {len(selected_machines)} machine(s)",
                "detail_hi": f"स्लॉट {to_business_tz(start_utc).strftime('%d %b %H:%M')}, {len(selected_machines)} मशीन आवंटित",
                "booking_id": str(booking.id),
                "job_id": str(job.id),
                "start": start_utc.isoformat(),
                "end": end_utc.isoformat(),
            },
        )
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        if _is_exclusion_violation(exc):
            raise ResourceConflictError() from exc
        raise

    db.refresh(booking)
    for a in new_allocs:
        db.refresh(a)

    return BookingScheduleResponse(
        booking=BookingOut.model_validate(booking),
        job_id=job.id,
        allocations=[_alloc_to_out(a) for a in new_allocs],
    )


def reschedule_booking(
    db: Session,
    booking_id: UUID,
    payload: BookingScheduleRequest,
    actor: User,
    strategies: Strategies,
) -> BookingScheduleResponse:
    booking = db.get(Booking, booking_id)
    if booking is None:
        raise NotFoundError("Booking not found")
    if booking.status != "scheduled":
        raise ConflictError(
            f"Only 'scheduled' bookings can be rescheduled (current='{booking.status}')",
            code="INVALID_STATE_TRANSITION",
        )

    service = _load_service_with_reqs(db, booking.service_id)
    field = db.get(Field, booking.field_id)
    if field is None:
        raise NotFoundError("Booking field not found")

    start_utc = ensure_utc(payload.start)
    end_utc = start_utc + timedelta(minutes=booking.est_duration_minutes)
    if not is_within_business_window(start_utc, end_utc):
        raise ValidationAppError(
            "Scheduled slot must stay within business hours (06:00-20:00 Asia/Kolkata)"
        )

    try:
        # Release old allocations within the same transaction so any conflict rolls back cleanly
        old_allocs = db.scalars(
            select(BookingAllocation).where(
                BookingAllocation.booking_id == booking.id,
                BookingAllocation.status == "active",
            )
        ).all()
        for a in old_allocs:
            a.status = "released"
        db.flush()

        selected_machines, selected_op, buffered_end = _resolve_explicit_or_strategy_resources(
            db, service, payload, start_utc, end_utc, strategies, field.village_id
        )
        _enforce_travel_feasibility(
            db,
            service=service,
            selected_machines=selected_machines,
            selected_op=selected_op,
            target_village_id=field.village_id,
            start_utc=start_utc,
            end_utc=end_utc,
            duration_minutes=booking.est_duration_minutes,
            strategies=strategies,
            exclude_booking_id=booking.id,
        )
        alloc_range = Range(start_utc, buffered_end, bounds="[)")
        new_allocs: list[BookingAllocation] = []
        for m in selected_machines:
            new_allocs.append(
                BookingAllocation(
                    booking_id=booking.id,
                    resource_type="machine",
                    resource_id=m.id,
                    village_id=field.village_id,
                    during=alloc_range,
                    status="active",
                )
            )
        if selected_op is not None:
            new_allocs.append(
                BookingAllocation(
                    booking_id=booking.id,
                    resource_type="operator",
                    resource_id=selected_op.id,
                    village_id=field.village_id,
                    during=alloc_range,
                    status="active",
                )
            )
        db.add_all(new_allocs)
        db.flush()

        job = db.scalar(select(Job).where(Job.booking_id == booking.id))
        primary_machine_id = _choose_primary_machine(selected_machines)
        if job is not None:
            job.operator_id = selected_op.id if selected_op else None
            job.primary_machine_id = primary_machine_id
        write_audit(
            db,
            actor_id=actor.id,
            entity="booking",
            entity_id=booking.id,
            action="rescheduled",
            after={"start": start_utc.isoformat(), "end": end_utc.isoformat()},
        )
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        if _is_exclusion_violation(exc):
            raise ResourceConflictError() from exc
        raise
    except Exception:
        db.rollback()
        raise

    db.refresh(booking)
    for a in new_allocs:
        db.refresh(a)
    return BookingScheduleResponse(
        booking=BookingOut.model_validate(booking),
        job_id=job.id if job else booking.id,
        allocations=[_alloc_to_out(a) for a in new_allocs],
    )


def unschedule_booking(
    db: Session,
    booking_id: UUID,
    actor: User,
    *,
    strategies: Strategies | None = None,
) -> Booking:
    booking = db.get(Booking, booking_id)
    if booking is None:
        raise NotFoundError("Booking not found")
    if booking.status != "scheduled":
        raise ConflictError(
            f"Only 'scheduled' bookings can be unscheduled (current='{booking.status}')",
            code="INVALID_STATE_TRANSITION",
        )
    old_allocs = db.scalars(
        select(BookingAllocation).where(
            BookingAllocation.booking_id == booking.id,
            BookingAllocation.status == "active",
        )
    ).all()
    for a in old_allocs:
        a.status = "released"
    transition_booking_status(db, booking, "requested", actor.id, reason="Unscheduled by staff")
    strat = strategies or build_default_strategies()
    strat.events.publish(
        "booking_unscheduled",
        {
            "db": db,
            "module": "bookings",
            "actor_id": actor.id,
            "actor_name": actor.name,
            "entity_type": "booking",
            "entity_id": str(booking.id),
            "farmer_id": booking.farmer_id,
            "severity": "warning",
            "title_en": f"Booking {str(booking.id)[:8]} unscheduled",
            "title_hi": f"बुकिंग {str(booking.id)[:8]} अन-शेड्यूल की गई",
            "detail_en": "Allocations released back to queue",
            "detail_hi": "आवंटन रद्द कर कतार में वापस भेजा गया",
        },
    )
    db.commit()
    db.refresh(booking)
    return booking


def get_schedule_board(
    db: Session,
    from_dt: datetime,
    to_dt: datetime,
    *,
    resource_type: str | None = None,
    resource_id: UUID | None = None,
) -> list[ScheduleBoardItem]:
    start_utc = ensure_utc(from_dt)
    end_utc = ensure_utc(to_dt)
    query_range = Range(start_utc, end_utc, bounds="[)")

    stmt = (
        select(BookingAllocation, Booking)
        .join(Booking, BookingAllocation.booking_id == Booking.id)
        .where(
            and_(
                BookingAllocation.status == "active",
                BookingAllocation.during.op("&&")(query_range),
            )
        )
    )
    if resource_type:
        stmt = stmt.where(BookingAllocation.resource_type == resource_type)
    if resource_id:
        stmt = stmt.where(BookingAllocation.resource_id == resource_id)

    rows = db.execute(stmt.order_by(func.lower(BookingAllocation.during).asc())).all()
    return [
        ScheduleBoardItem(
            allocation_id=a.id,
            booking_id=b.id,
            resource_type=a.resource_type,
            resource_id=a.resource_id,
            start=a.during.lower,
            end=a.during.upper,
            status=a.status,
            booking_status=b.status,
            farmer_id=b.farmer_id,
            field_id=b.field_id,
            service_id=b.service_id,
        )
        for a, b in rows
    ]
