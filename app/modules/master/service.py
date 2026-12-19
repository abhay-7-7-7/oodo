from decimal import ROUND_HALF_UP, Decimal
from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.orm import Session, selectinload

from app.core.audit import write_audit
from app.core.exceptions import ConflictError, ForbiddenError, NotFoundError
from app.core.types import normalize_phone, quantize_money
from app.modules.auth.models import User, UserRole
from app.modules.master.models import (
    Farmer,
    FarmerGroup,
    Field,
    GroupRate,
    Service,
    ServiceRequirement,
    Village,
)
from app.modules.master.schemas import (
    FarmerCreate,
    FarmerGroupCreate,
    FarmerGroupUpdate,
    FarmerHistoryItem,
    FarmerLedgerEntry,
    FarmerLedgerResponse,
    FarmerOut,
    FarmerUpdate,
    FieldCreate,
    FieldUpdate,
    GroupRateUpsert,
    ServiceCreate,
    ServiceUpdate,
    VillageCreate,
    VillageUpdate,
)

FOUR_PLACES = Decimal("0.0001")


def _convert_to_acres(value: Decimal, unit: str, village: Village) -> Decimal:
    if unit == "acre":
        return value.quantize(FOUR_PLACES, rounding=ROUND_HALF_UP)
    return (value * village.bigha_to_acre).quantize(FOUR_PLACES, rounding=ROUND_HALF_UP)


def _farmer_to_out(farmer: Farmer, user: User) -> FarmerOut:
    return FarmerOut(
        id=farmer.id,
        user_id=farmer.user_id,
        name=user.name,
        phone=user.phone,
        language=user.language,
        village_id=farmer.village_id,
        group_id=farmer.group_id,
        address_note=farmer.address_note,
        created_via=farmer.created_via,
        created_at=farmer.created_at,
        updated_at=farmer.updated_at,
    )


def get_farmer_by_user(db: Session, user_id: UUID) -> Farmer | None:
    return db.scalar(select(Farmer).where(Farmer.user_id == user_id))


def ensure_farmer_access(db: Session, current_user: User, farmer_id: UUID) -> Farmer:
    farmer = db.get(Farmer, farmer_id)
    if farmer is None:
        raise NotFoundError("Farmer not found")
    if current_user.role == UserRole.FARMER.value and farmer.user_id != current_user.id:
        raise ForbiddenError("Farmers can only access their own records")
    return farmer


# --- Villages ---
def list_villages(db: Session, limit: int, offset: int) -> tuple[list[Village], int]:
    total = db.scalar(select(func.count(Village.id)).where(Village.is_depot.is_(False))) or 0
    rows = db.scalars(
        select(Village)
        .where(Village.is_depot.is_(False))
        .order_by(Village.name.asc())
        .limit(limit)
        .offset(offset)
    ).all()
    return list(rows), total


def get_village(db: Session, village_id: UUID) -> Village:
    village = db.get(Village, village_id)
    if village is None:
        raise NotFoundError("Village not found")
    return village


def create_village(db: Session, payload: VillageCreate, actor: User) -> Village:
    village = Village(**payload.model_dump())
    db.add(village)
    db.flush()
    write_audit(
        db,
        actor_id=actor.id,
        entity="village",
        entity_id=village.id,
        action="created",
        after=payload.model_dump(),
    )
    db.commit()
    db.refresh(village)
    return village


def update_village(db: Session, village_id: UUID, payload: VillageUpdate, actor: User) -> Village:
    village = get_village(db, village_id)
    data = payload.model_dump(exclude_unset=True)
    before = {k: getattr(village, k) for k in data}
    for k, v in data.items():
        setattr(village, k, v)
    write_audit(
        db,
        actor_id=actor.id,
        entity="village",
        entity_id=village.id,
        action="updated",
        before=before,
        after=data,
    )
    db.commit()
    db.refresh(village)
    return village


def delete_village(db: Session, village_id: UUID, actor: User) -> None:
    village = get_village(db, village_id)
    write_audit(
        db,
        actor_id=actor.id,
        entity="village",
        entity_id=village.id,
        action="deleted",
        before={"name": village.name},
    )
    db.delete(village)
    db.commit()


# --- Farmer Groups ---
def list_farmer_groups(db: Session, limit: int, offset: int) -> tuple[list[FarmerGroup], int]:
    total = db.scalar(select(func.count(FarmerGroup.id))) or 0
    rows = db.scalars(
        select(FarmerGroup)
        .options(selectinload(FarmerGroup.rates))
        .order_by(FarmerGroup.name.asc())
        .limit(limit)
        .offset(offset)
    ).all()
    return list(rows), total


def get_farmer_group(db: Session, group_id: UUID) -> FarmerGroup:
    group = db.scalar(
        select(FarmerGroup)
        .options(selectinload(FarmerGroup.rates))
        .where(FarmerGroup.id == group_id)
    )
    if group is None:
        raise NotFoundError("Farmer group not found")
    return group


def create_farmer_group(db: Session, payload: FarmerGroupCreate, actor: User) -> FarmerGroup:
    get_village(db, payload.village_id)
    group = FarmerGroup(**payload.model_dump())
    db.add(group)
    db.flush()
    write_audit(
        db,
        actor_id=actor.id,
        entity="farmer_group",
        entity_id=group.id,
        action="created",
        after=payload.model_dump(),
    )
    db.commit()
    return get_farmer_group(db, group.id)


def update_farmer_group(
    db: Session, group_id: UUID, payload: FarmerGroupUpdate, actor: User
) -> FarmerGroup:
    group = get_farmer_group(db, group_id)
    data = payload.model_dump(exclude_unset=True)
    if "village_id" in data and data["village_id"] is not None:
        get_village(db, data["village_id"])
    before = {k: getattr(group, k) for k in data}
    for k, v in data.items():
        setattr(group, k, v)
    write_audit(
        db,
        actor_id=actor.id,
        entity="farmer_group",
        entity_id=group.id,
        action="updated",
        before=before,
        after=data,
    )
    db.commit()
    return get_farmer_group(db, group.id)


def upsert_group_rate(
    db: Session, group_id: UUID, payload: GroupRateUpsert, actor: User
) -> GroupRate:
    get_farmer_group(db, group_id)
    get_service(db, payload.service_id)
    existing = db.scalar(
        select(GroupRate).where(
            GroupRate.group_id == group_id,
            GroupRate.service_id == payload.service_id,
        )
    )
    rate_val = quantize_money(payload.rate)
    if existing:
        before = {"rate": existing.rate}
        existing.rate = rate_val
        write_audit(
            db,
            actor_id=actor.id,
            entity="group_rate",
            entity_id=existing.id,
            action="updated",
            before=before,
            after={"rate": rate_val},
        )
        db.commit()
        db.refresh(existing)
        return existing
    row = GroupRate(group_id=group_id, service_id=payload.service_id, rate=rate_val)
    db.add(row)
    db.flush()
    write_audit(
        db,
        actor_id=actor.id,
        entity="group_rate",
        entity_id=row.id,
        action="created",
        after={"group_id": group_id, "service_id": payload.service_id, "rate": rate_val},
    )
    db.commit()
    db.refresh(row)
    return row


def list_group_rates(db: Session, group_id: UUID) -> list[GroupRate]:
    get_farmer_group(db, group_id)
    return list(db.scalars(select(GroupRate).where(GroupRate.group_id == group_id)).all())


def delete_group_rate(db: Session, group_id: UUID, service_id: UUID, actor: User) -> None:
    row = db.scalar(
        select(GroupRate).where(
            GroupRate.group_id == group_id,
            GroupRate.service_id == service_id,
        )
    )
    if row is None:
        raise NotFoundError("Group rate not found")
    write_audit(
        db,
        actor_id=actor.id,
        entity="group_rate",
        entity_id=row.id,
        action="deleted",
        before={"group_id": group_id, "service_id": service_id, "rate": row.rate},
    )
    db.delete(row)
    db.commit()


# --- Farmers ---
def list_farmers(
    db: Session,
    current_user: User,
    *,
    village_id: UUID | None = None,
    group_id: UUID | None = None,
    search: str | None = None,
    limit: int = 50,
    offset: int = 0,
) -> tuple[list[FarmerOut], int]:
    stmt = select(Farmer, User).join(User, Farmer.user_id == User.id)
    if current_user.role == UserRole.FARMER.value:
        stmt = stmt.where(Farmer.user_id == current_user.id)
    if village_id is not None:
        stmt = stmt.where(Farmer.village_id == village_id)
    if group_id is not None:
        stmt = stmt.where(Farmer.group_id == group_id)
    if search:
        pattern = f"%{search.strip()}%"
        stmt = stmt.where((User.name.ilike(pattern)) | (User.phone.ilike(pattern)))

    total = db.scalar(select(func.count()).select_from(stmt.subquery())) or 0
    rows = db.execute(stmt.order_by(User.name.asc()).limit(limit).offset(offset)).all()
    return [_farmer_to_out(f, u) for f, u in rows], total


def get_farmer_out(db: Session, current_user: User, farmer_id: UUID) -> FarmerOut:
    farmer = ensure_farmer_access(db, current_user, farmer_id)
    user = db.get(User, farmer.user_id)
    if user is None:
        raise NotFoundError("Farmer user not found")
    return _farmer_to_out(farmer, user)


def get_or_create_farmer(
    db: Session,
    payload: FarmerCreate,
    actor_id: UUID | None,
    *,
    commit: bool = True,
) -> tuple[Farmer, User, bool]:
    """Create a farmer, or return the existing record if phone already exists."""
    normalized = normalize_phone(payload.phone)
    existing_user = db.scalar(select(User).where(User.phone == normalized))
    if existing_user is not None:
        existing_farmer = db.scalar(select(Farmer).where(Farmer.user_id == existing_user.id))
        if existing_farmer is not None:
            return existing_farmer, existing_user, False
        raise ConflictError(
            "Phone number is already registered to a non-farmer user",
            code="PHONE_CONFLICT",
        )

    get_village(db, payload.village_id)
    if payload.group_id is not None:
        get_farmer_group(db, payload.group_id)

    user = User(
        role=UserRole.FARMER.value,
        name=payload.name.strip(),
        phone=normalized,
        language=payload.language,
        is_active=True,
    )
    db.add(user)
    db.flush()

    farmer = Farmer(
        user_id=user.id,
        village_id=payload.village_id,
        group_id=payload.group_id,
        address_note=payload.address_note,
        created_via=payload.created_via,
    )
    db.add(farmer)
    db.flush()
    write_audit(
        db,
        actor_id=actor_id,
        entity="farmer",
        entity_id=farmer.id,
        action="created",
        after={"name": user.name, "phone": user.phone, "village_id": farmer.village_id},
    )
    if commit:
        db.commit()
        db.refresh(farmer)
        db.refresh(user)
    return farmer, user, True


def create_farmer(db: Session, payload: FarmerCreate, actor: User) -> FarmerOut:
    farmer, user, _created = get_or_create_farmer(db, payload, actor.id, commit=True)
    return _farmer_to_out(farmer, user)


def update_farmer(db: Session, farmer_id: UUID, payload: FarmerUpdate, actor: User) -> FarmerOut:
    farmer = db.get(Farmer, farmer_id)
    if farmer is None:
        raise NotFoundError("Farmer not found")
    user = db.get(User, farmer.user_id)
    if user is None:
        raise NotFoundError("Farmer user not found")

    data = payload.model_dump(exclude_unset=True)
    if "village_id" in data and data["village_id"] is not None:
        get_village(db, data["village_id"])
    if "group_id" in data and data["group_id"] is not None:
        get_farmer_group(db, data["group_id"])

    before = {
        "name": user.name,
        "language": user.language,
        "village_id": farmer.village_id,
        "group_id": farmer.group_id,
        "address_note": farmer.address_note,
    }
    if "name" in data and data["name"] is not None:
        user.name = data["name"].strip()
    if "language" in data and data["language"] is not None:
        user.language = data["language"]
    for attr in ("village_id", "group_id", "address_note"):
        if attr in data:
            setattr(farmer, attr, data[attr])

    write_audit(
        db,
        actor_id=actor.id,
        entity="farmer",
        entity_id=farmer.id,
        action="updated",
        before=before,
        after=data,
    )
    db.commit()
    db.refresh(farmer)
    db.refresh(user)
    return _farmer_to_out(farmer, user)


def get_farmer_fields(db: Session, current_user: User, farmer_id: UUID) -> list[Field]:
    ensure_farmer_access(db, current_user, farmer_id)
    return list(
        db.scalars(
            select(Field).where(Field.farmer_id == farmer_id).order_by(Field.created_at.desc())
        ).all()
    )


def get_farmer_history(db: Session, current_user: User, farmer_id: UUID) -> list[FarmerHistoryItem]:
    from app.modules.billing.models import Invoice
    from app.modules.bookings.models import Booking
    from app.modules.jobs.models import Job

    ensure_farmer_access(db, current_user, farmer_id)
    bookings = db.scalars(
        select(Booking)
        .where(Booking.farmer_id == farmer_id)
        .order_by(Booking.requested_date.desc(), Booking.created_at.desc())
    ).all()
    if not bookings:
        return []

    service_ids = {b.service_id for b in bookings}
    services = {
        s.id: s for s in db.scalars(select(Service).where(Service.id.in_(service_ids))).all()
    }
    booking_ids = [b.id for b in bookings]
    jobs = {
        j.booking_id: j
        for j in db.scalars(select(Job).where(Job.booking_id.in_(booking_ids))).all()
    }
    job_ids = [j.id for j in jobs.values()]
    invoices = (
        {
            inv.source_id: inv
            for inv in db.scalars(
                select(Invoice).where(
                    Invoice.source_type == "job",
                    Invoice.source_id.in_(job_ids),
                )
            ).all()
        }
        if job_ids
        else {}
    )

    items: list[FarmerHistoryItem] = []
    for b in bookings:
        svc = services.get(b.service_id)
        job = jobs.get(b.id)
        inv = invoices.get(job.id) if job else None
        items.append(
            FarmerHistoryItem(
                booking_id=b.id,
                service_id=b.service_id,
                service_name=svc.name if svc else "Unknown",
                field_id=b.field_id,
                requested_date=b.requested_date,
                status=b.status,
                area_acres=b.area_acres,
                job_status=job.status if job else None,
                invoice_id=inv.id if inv else None,
                invoice_number=inv.number if inv else None,
                invoice_total=inv.total if inv else None,
                invoice_balance=inv.balance if inv else None,
            )
        )
    return items


def get_farmer_ledger(db: Session, current_user: User, farmer_id: UUID) -> FarmerLedgerResponse:
    from app.modules.billing.models import Invoice, Payment

    ensure_farmer_access(db, current_user, farmer_id)
    invoices = db.scalars(
        select(Invoice)
        .where(Invoice.farmer_id == farmer_id, Invoice.status != "void")
        .order_by(Invoice.issued_at.asc())
    ).all()
    payments = db.scalars(
        select(Payment)
        .where(Payment.farmer_id == farmer_id, Payment.is_reversed.is_(False))
        .order_by(Payment.received_at.asc())
    ).all()

    entries: list[FarmerLedgerEntry] = []
    total_billed = Decimal("0.00")
    total_paid = Decimal("0.00")

    for inv in invoices:
        total_billed += inv.total
        entries.append(
            FarmerLedgerEntry(
                kind="invoice",
                id=inv.id,
                reference=inv.number,
                date=inv.issued_at,
                debit=inv.total,
                credit=Decimal("0.00"),
                status=inv.status,
                note=inv.note,
            )
        )
    for pay in payments:
        total_paid += pay.amount
        entries.append(
            FarmerLedgerEntry(
                kind="payment",
                id=pay.id,
                reference=pay.reference or pay.method,
                date=pay.received_at,
                debit=Decimal("0.00"),
                credit=pay.amount,
                status="received",
                note=f"method={pay.method}",
            )
        )

    entries.sort(key=lambda e: e.date)
    return FarmerLedgerResponse(
        farmer_id=farmer_id,
        total_billed=quantize_money(total_billed),
        total_paid=quantize_money(total_paid),
        balance=quantize_money(total_billed - total_paid),
        entries=entries,
    )


# --- Fields ---
def list_fields(
    db: Session,
    current_user: User,
    *,
    farmer_id: UUID | None = None,
    village_id: UUID | None = None,
    limit: int = 50,
    offset: int = 0,
) -> tuple[list[Field], int]:
    stmt = select(Field)
    if current_user.role == UserRole.FARMER.value:
        farmer = get_farmer_by_user(db, current_user.id)
        if farmer is None:
            return [], 0
        stmt = stmt.where(Field.farmer_id == farmer.id)
    elif farmer_id is not None:
        stmt = stmt.where(Field.farmer_id == farmer_id)
    if village_id is not None:
        stmt = stmt.where(Field.village_id == village_id)

    total = db.scalar(select(func.count()).select_from(stmt.subquery())) or 0
    rows = db.scalars(stmt.order_by(Field.created_at.desc()).limit(limit).offset(offset)).all()
    return list(rows), total


def get_field(db: Session, current_user: User, field_id: UUID) -> Field:
    field = db.get(Field, field_id)
    if field is None:
        raise NotFoundError("Field not found")
    if current_user.role == UserRole.FARMER.value:
        ensure_farmer_access(db, current_user, field.farmer_id)
    return field


def create_field(db: Session, payload: FieldCreate, actor: User, *, commit: bool = True) -> Field:
    farmer = db.get(Farmer, payload.farmer_id)
    if farmer is None:
        raise NotFoundError("Farmer not found")
    village_id = payload.village_id or farmer.village_id
    village = get_village(db, village_id)
    area_acres = _convert_to_acres(payload.entered_value, payload.entered_unit, village)
    field = Field(
        farmer_id=farmer.id,
        village_id=village.id,
        name=payload.name.strip(),
        area_acres=area_acres,
        entered_value=payload.entered_value.quantize(FOUR_PLACES, rounding=ROUND_HALF_UP),
        entered_unit=payload.entered_unit,
        crop=payload.crop,
        lat=payload.lat,
        lng=payload.lng,
    )
    db.add(field)
    db.flush()
    write_audit(
        db,
        actor_id=actor.id,
        entity="field",
        entity_id=field.id,
        action="created",
        after={
            "farmer_id": field.farmer_id,
            "village_id": field.village_id,
            "entered_value": str(field.entered_value),
            "entered_unit": field.entered_unit,
            "area_acres": str(field.area_acres),
        },
    )
    if commit:
        db.commit()
        db.refresh(field)
    return field


def update_field(db: Session, field_id: UUID, payload: FieldUpdate, actor: User) -> Field:
    field = db.get(Field, field_id)
    if field is None:
        raise NotFoundError("Field not found")
    data = payload.model_dump(exclude_unset=True)
    before = {
        "name": field.name,
        "village_id": field.village_id,
        "entered_value": str(field.entered_value),
        "entered_unit": field.entered_unit,
        "area_acres": str(field.area_acres),
        "crop": field.crop,
    }
    for attr in ("name", "village_id", "entered_value", "entered_unit", "crop", "lat", "lng"):
        if attr in data and data[attr] is not None:
            setattr(field, attr, data[attr])
    if any(k in data for k in ("village_id", "entered_value", "entered_unit")):
        village = get_village(db, field.village_id)
        field.area_acres = _convert_to_acres(field.entered_value, field.entered_unit, village)

    write_audit(
        db,
        actor_id=actor.id,
        entity="field",
        entity_id=field.id,
        action="updated",
        before=before,
        after={
            "entered_value": str(field.entered_value),
            "entered_unit": field.entered_unit,
            "area_acres": str(field.area_acres),
        },
    )
    db.commit()
    db.refresh(field)
    return field


# --- Services ---
def list_services(
    db: Session,
    *,
    active_only: bool = False,
    limit: int = 50,
    offset: int = 0,
) -> tuple[list[Service], int]:
    stmt = select(Service).options(selectinload(Service.requirements))
    if active_only:
        stmt = stmt.where(Service.active.is_(True))
    total = (
        db.scalar(
            select(func.count(Service.id)).where(Service.active.is_(True))
            if active_only
            else select(func.count(Service.id))
        )
        or 0
    )
    rows = db.scalars(stmt.order_by(Service.code.asc()).limit(limit).offset(offset)).all()
    return list(rows), total


def get_service(db: Session, service_id: UUID) -> Service:
    service = db.scalar(
        select(Service).options(selectinload(Service.requirements)).where(Service.id == service_id)
    )
    if service is None:
        raise NotFoundError("Service not found")
    return service


def create_service(db: Session, payload: ServiceCreate, actor: User) -> Service:
    existing = db.scalar(select(Service).where(Service.code == payload.code))
    if existing:
        raise ConflictError(f"Service code '{payload.code}' already exists")
    service = Service(
        code=payload.code,
        name=payload.name,
        billing_basis=payload.billing_basis,
        rate=quantize_money(payload.rate),
        throughput_acres_per_hour=payload.throughput_acres_per_hour,
        needs_operator=payload.needs_operator,
        active=payload.active,
    )
    for req in payload.requirements:
        service.requirements.append(ServiceRequirement(machine_type=req.machine_type, qty=req.qty))
    db.add(service)
    db.flush()
    write_audit(
        db,
        actor_id=actor.id,
        entity="service",
        entity_id=service.id,
        action="created",
        after={"code": service.code, "rate": service.rate},
    )
    db.commit()
    return get_service(db, service.id)


def update_service(db: Session, service_id: UUID, payload: ServiceUpdate, actor: User) -> Service:
    service = get_service(db, service_id)
    data = payload.model_dump(exclude_unset=True)
    before = {"rate": service.rate, "active": service.active, "name": service.name}
    for attr in (
        "name",
        "billing_basis",
        "throughput_acres_per_hour",
        "needs_operator",
        "active",
    ):
        if attr in data and data[attr] is not None:
            setattr(service, attr, data[attr])
    if "rate" in data and data["rate"] is not None:
        service.rate = quantize_money(data["rate"])
    if "requirements" in data and data["requirements"] is not None:
        service.requirements.clear()
        db.flush()
        for req in payload.requirements or []:
            service.requirements.append(
                ServiceRequirement(machine_type=req.machine_type, qty=req.qty)
            )
    write_audit(
        db,
        actor_id=actor.id,
        entity="service",
        entity_id=service.id,
        action="updated",
        before=before,
        after=data,
    )
    db.commit()
    return get_service(db, service.id)


def get_effective_rate(
    db: Session, service: Service, group_id: UUID | None
) -> tuple[Decimal, bool]:
    """Return (rate, is_group_override)."""
    if group_id is not None:
        gr = db.scalar(
            select(GroupRate).where(
                GroupRate.group_id == group_id,
                GroupRate.service_id == service.id,
            )
        )
        if gr is not None:
            return quantize_money(gr.rate), True
    return quantize_money(service.rate), False
