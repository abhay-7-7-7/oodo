from datetime import date, datetime
from uuid import UUID

from fastapi import APIRouter, Depends, Query, status
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.deps import (
    ADMIN_ROLES,
    STAFF_ROLES,
    PaginationParams,
    get_current_user,
    get_pagination,
    get_strategies,
    require_roles,
)
from app.core.strategies import Strategies
from app.core.types import PaginatedResponse
from app.modules.auth.models import User
from app.modules.bookings import impact as impact_service
from app.modules.bookings import service
from app.modules.bookings.schemas import (
    AvailabilityResponse,
    BookingCancelRequest,
    BookingCreate,
    BookingImpactResponse,
    BookingOut,
    BookingScheduleRequest,
    BookingScheduleResponse,
    BookingUpdate,
    BulkBookingCreate,
    ScheduleBoardItem,
)

router = APIRouter(tags=["Bookings & Scheduling"])


@router.get("/availability", response_model=AvailabilityResponse)
def check_availability(
    service_id: UUID = Query(),
    start: datetime = Query(),
    end: datetime = Query(),
    village_id: UUID | None = Query(default=None),
    _user: User = Depends(require_roles(*STAFF_ROLES)),
    strategies: Strategies = Depends(get_strategies),
    db: Session = Depends(get_db),
) -> AvailabilityResponse:
    return service.check_availability(db, service_id, start, end, strategies, village_id=village_id)


@router.get("/schedule", response_model=list[ScheduleBoardItem])
def get_schedule(
    from_dt: datetime = Query(alias="from"),
    to_dt: datetime = Query(alias="to"),
    resource_type: str | None = Query(default=None),
    resource_id: UUID | None = Query(default=None),
    _user: User = Depends(require_roles(*STAFF_ROLES)),
    db: Session = Depends(get_db),
) -> list[ScheduleBoardItem]:
    return service.get_schedule_board(
        db,
        from_dt,
        to_dt,
        resource_type=resource_type,
        resource_id=resource_id,
    )


@router.get("/bookings/queue", response_model=PaginatedResponse[BookingOut])
def get_booking_queue(
    pagination: PaginationParams = Depends(get_pagination),
    _user: User = Depends(require_roles(*STAFF_ROLES)),
    strategies: Strategies = Depends(get_strategies),
    db: Session = Depends(get_db),
) -> PaginatedResponse[BookingOut]:
    items, total = service.get_booking_queue(
        db, strategies, limit=pagination.limit, offset=pagination.offset
    )
    return PaginatedResponse(items=items, total=total)


@router.post("/bookings/bulk", response_model=list[BookingOut], status_code=status.HTTP_201_CREATED)
def create_bulk_bookings(
    payload: BulkBookingCreate,
    actor: User = Depends(require_roles(*ADMIN_ROLES)),
    strategies: Strategies = Depends(get_strategies),
    db: Session = Depends(get_db),
) -> list[BookingOut]:
    rows = service.create_bulk_bookings(db, payload, actor, strategies)
    return [BookingOut.model_validate(r) for r in rows]


@router.post("/bookings", response_model=BookingOut, status_code=status.HTTP_201_CREATED)
def create_booking(
    payload: BookingCreate,
    actor: User = Depends(require_roles(*ADMIN_ROLES)),
    strategies: Strategies = Depends(get_strategies),
    db: Session = Depends(get_db),
) -> BookingOut:
    booking = service.create_booking_internal(db, payload, actor=actor, strategies=strategies)
    return BookingOut.model_validate(booking)


@router.get("/bookings", response_model=PaginatedResponse[BookingOut])
def list_bookings(
    booking_status: str | None = Query(default=None, alias="status"),
    village_id: UUID | None = Query(default=None, alias="village"),
    service_id: UUID | None = Query(default=None, alias="service"),
    farmer_id: UUID | None = Query(default=None, alias="farmer"),
    from_date: date | None = Query(default=None, alias="from"),
    to_date: date | None = Query(default=None, alias="to"),
    pagination: PaginationParams = Depends(get_pagination),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> PaginatedResponse[BookingOut]:
    rows, total = service.list_bookings(
        db,
        current_user,
        status=booking_status,
        village_id=village_id,
        service_id=service_id,
        farmer_id=farmer_id,
        from_date=from_date,
        to_date=to_date,
        limit=pagination.limit,
        offset=pagination.offset,
    )
    return PaginatedResponse(items=[BookingOut.model_validate(r) for r in rows], total=total)


@router.get("/bookings/{booking_id}", response_model=BookingOut)
def get_booking(
    booking_id: UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> BookingOut:
    return BookingOut.model_validate(service.get_booking(db, current_user, booking_id))


@router.get("/bookings/{booking_id}/impact", response_model=BookingImpactResponse)
def get_booking_impact(
    booking_id: UUID,
    _user: User = Depends(require_roles(*STAFF_ROLES)),
    strategies: Strategies = Depends(get_strategies),
    db: Session = Depends(get_db),
) -> BookingImpactResponse:
    return impact_service.get_booking_impact(db, booking_id, strategies)


@router.patch("/bookings/{booking_id}", response_model=BookingOut)
def update_booking(
    booking_id: UUID,
    payload: BookingUpdate,
    actor: User = Depends(require_roles(*ADMIN_ROLES)),
    db: Session = Depends(get_db),
) -> BookingOut:
    return BookingOut.model_validate(service.update_booking(db, booking_id, payload, actor))


@router.post("/bookings/{booking_id}/cancel", response_model=BookingOut)
def cancel_booking(
    booking_id: UUID,
    payload: BookingCancelRequest | None = None,
    actor: User = Depends(require_roles(*ADMIN_ROLES)),
    strategies: Strategies = Depends(get_strategies),
    db: Session = Depends(get_db),
) -> BookingOut:
    reason = payload.reason if payload else None
    return BookingOut.model_validate(
        service.cancel_booking(db, booking_id, actor, reason, strategies=strategies)
    )


@router.post("/bookings/{booking_id}/schedule", response_model=BookingScheduleResponse)
def schedule_booking(
    booking_id: UUID,
    payload: BookingScheduleRequest,
    actor: User = Depends(require_roles(*ADMIN_ROLES)),
    strategies: Strategies = Depends(get_strategies),
    db: Session = Depends(get_db),
) -> BookingScheduleResponse:
    return service.schedule_booking(db, booking_id, payload, actor, strategies)


@router.post("/bookings/{booking_id}/reschedule", response_model=BookingScheduleResponse)
def reschedule_booking(
    booking_id: UUID,
    payload: BookingScheduleRequest,
    actor: User = Depends(require_roles(*ADMIN_ROLES)),
    strategies: Strategies = Depends(get_strategies),
    db: Session = Depends(get_db),
) -> BookingScheduleResponse:
    return service.reschedule_booking(db, booking_id, payload, actor, strategies)


@router.post("/bookings/{booking_id}/unschedule", response_model=BookingOut)
def unschedule_booking(
    booking_id: UUID,
    actor: User = Depends(require_roles(*ADMIN_ROLES)),
    strategies: Strategies = Depends(get_strategies),
    db: Session = Depends(get_db),
) -> BookingOut:
    return BookingOut.model_validate(
        service.unschedule_booking(db, booking_id, actor, strategies=strategies)
    )
