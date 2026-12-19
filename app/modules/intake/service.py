from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.audit import write_audit
from app.core.exceptions import ConflictError, NotFoundError, ValidationAppError
from app.core.strategies import Strategies
from app.core.types import normalize_phone
from app.modules.auth.models import User
from app.modules.bookings.schemas import BookingCreate
from app.modules.bookings.service import create_booking_internal
from app.modules.intake.models import InboundRequest
from app.modules.intake.schemas import (
    InboundConvertResponse,
    InboundRequestConvert,
    InboundRequestCreate,
    InboundRequestOut,
)
from app.modules.master.models import Farmer
from app.modules.master.schemas import FarmerCreate, FieldCreate
from app.modules.master.service import create_field, get_or_create_farmer


def list_inbound_requests(
    db: Session,
    *,
    status: str | None = None,
    channel: str | None = None,
    limit: int = 50,
    offset: int = 0,
) -> tuple[list[InboundRequest], int]:
    stmt = select(InboundRequest)
    if status:
        stmt = stmt.where(InboundRequest.status == status)
    if channel:
        stmt = stmt.where(InboundRequest.channel == channel)
    total = db.scalar(select(func.count()).select_from(stmt.subquery())) or 0
    rows = db.scalars(
        stmt.order_by(InboundRequest.created_at.desc()).limit(limit).offset(offset)
    ).all()
    return list(rows), total


def create_inbound_request(
    db: Session, payload: InboundRequestCreate, actor: User
) -> InboundRequest:
    phone = normalize_phone(payload.phone)
    farmer_id = payload.farmer_id
    if farmer_id is None:
        user = db.scalar(select(User).where(User.phone == phone))
        if user is not None:
            farmer = db.scalar(select(Farmer).where(Farmer.user_id == user.id))
            if farmer is not None:
                farmer_id = farmer.id

    req = InboundRequest(
        channel=payload.channel,
        phone=phone,
        farmer_id=farmer_id,
        note=payload.note,
        media_url=payload.media_url,
        status="new",
    )
    db.add(req)
    db.flush()
    write_audit(
        db,
        actor_id=actor.id,
        entity="inbound_request",
        entity_id=req.id,
        action="created",
        after={"channel": req.channel, "phone": req.phone},
    )
    db.commit()
    db.refresh(req)
    return req


def convert_inbound_request(
    db: Session,
    request_id: UUID,
    payload: InboundRequestConvert,
    actor: User,
    strategies: Strategies,
) -> InboundConvertResponse:
    req = db.get(InboundRequest, request_id)
    if req is None:
        raise NotFoundError("Inbound request not found")
    if req.status != "new":
        raise ConflictError(
            f"Cannot convert inbound request with status '{req.status}'",
            code="INVALID_STATE_TRANSITION",
        )

    # Link or create farmer
    if req.farmer_id is not None:
        farmer = db.get(Farmer, req.farmer_id)
        if farmer is None:
            raise NotFoundError("Linked farmer not found")
    else:
        if not payload.village_id:
            raise ValidationAppError("village_id is required when creating a new farmer")
        farmer, _user, _created = get_or_create_farmer(
            db,
            FarmerCreate(
                name=payload.farmer_name or f"Farmer {req.phone[-4:]}",
                phone=req.phone,
                village_id=payload.village_id,
                created_via="phone" if "call" in req.channel else "walk_in",
            ),
            actor.id,
            commit=False,
        )

    # Resolve or create field
    field_id = payload.field_id
    if field_id is None:
        if payload.entered_value is None or payload.entered_unit is None:
            raise ValidationAppError(
                "Either field_id or (entered_value + entered_unit) must be provided"
            )
        field = create_field(
            db,
            FieldCreate(
                farmer_id=farmer.id,
                village_id=payload.village_id or farmer.village_id,
                name=payload.field_name or "Main Field",
                entered_value=payload.entered_value,
                entered_unit=payload.entered_unit,
                crop=payload.crop,
            ),
            actor,
            commit=False,
        )
        field_id = field.id

    booking = create_booking_internal(
        db,
        BookingCreate(
            farmer_id=farmer.id,
            field_id=field_id,
            service_id=payload.service_id,
            source=req.channel,
            requested_date=payload.requested_date,
            preferred_window_start=payload.preferred_window_start,
            preferred_window_end=payload.preferred_window_end,
            notes=payload.notes or req.note,
        ),
        actor=actor,
        strategies=strategies,
        commit=False,
    )

    req.farmer_id = farmer.id
    req.booking_id = booking.id
    req.status = "converted"
    write_audit(
        db,
        actor_id=actor.id,
        entity="inbound_request",
        entity_id=req.id,
        action="converted",
        before={"status": "new"},
        after={"status": "converted", "farmer_id": farmer.id, "booking_id": booking.id},
    )
    db.commit()
    db.refresh(req)
    return InboundConvertResponse(
        inbound_request=InboundRequestOut.model_validate(req),
        farmer_id=farmer.id,
        booking_id=booking.id,
    )


def dismiss_inbound_request(db: Session, request_id: UUID, actor: User) -> InboundRequest:
    req = db.get(InboundRequest, request_id)
    if req is None:
        raise NotFoundError("Inbound request not found")
    if req.status != "new":
        raise ConflictError(
            f"Cannot dismiss inbound request with status '{req.status}'",
            code="INVALID_STATE_TRANSITION",
        )
    req.status = "dismissed"
    write_audit(
        db,
        actor_id=actor.id,
        entity="inbound_request",
        entity_id=req.id,
        action="dismissed",
        before={"status": "new"},
        after={"status": "dismissed"},
    )
    db.commit()
    db.refresh(req)
    return req
