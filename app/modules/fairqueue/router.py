from uuid import UUID

from fastapi import APIRouter, Depends, Query, status
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.deps import (
    ADMIN_ROLES,
    PaginationParams,
    get_pagination,
    get_strategies,
    require_roles,
)
from app.core.strategies import Strategies
from app.core.types import PaginatedResponse
from app.modules.auth.models import User, UserRole
from app.modules.fairqueue import service
from app.modules.fairqueue.schemas import (
    AllocateNextRequest,
    AllocateNextResponse,
    FairQueueCompareResponse,
    FairQueueConfigOut,
    FairQueueConfigUpdateRequest,
    FairQueueDecisionOut,
    FairQueueExplainResponse,
    FairQueueListResponse,
    FairQueueSimulateRequest,
    FairQueueSimulateResponse,
    FarmerPositionItem,
    OverrideCreateRequest,
    OverrideOut,
    OverrideRevokeRequest,
    PublicQueueResponse,
)

router = APIRouter(tags=["FairQueue"])


@router.get("/fairqueue/queue", response_model=FairQueueListResponse)
def get_fairqueue_queue(
    service_id: UUID | None = Query(default=None),
    village_id: UUID | None = Query(default=None),
    limit: int = Query(default=100, ge=1, le=500),
    _user: User = Depends(require_roles(*ADMIN_ROLES)),
    strategies: Strategies = Depends(get_strategies),
    db: Session = Depends(get_db),
) -> FairQueueListResponse:
    return service.get_fairqueue_list(
        db,
        strategies=strategies,
        service_id=service_id,
        village_id=village_id,
        limit=limit,
    )


@router.get("/fairqueue/bookings/{booking_id}/explain", response_model=FairQueueExplainResponse)
def explain_booking(
    booking_id: UUID,
    _user: User = Depends(require_roles(*ADMIN_ROLES)),
    strategies: Strategies = Depends(get_strategies),
    db: Session = Depends(get_db),
) -> FairQueueExplainResponse:
    return service.explain_booking(db, booking_id, strategies=strategies)


@router.get("/fairqueue/compare", response_model=FairQueueCompareResponse)
def compare_bookings(
    a: UUID = Query(),
    b: UUID = Query(),
    _user: User = Depends(require_roles(*ADMIN_ROLES)),
    strategies: Strategies = Depends(get_strategies),
    db: Session = Depends(get_db),
) -> FairQueueCompareResponse:
    return service.compare_bookings(db, a, b, strategies=strategies)


@router.post("/fairqueue/simulate", response_model=FairQueueSimulateResponse)
def simulate_queue(
    payload: FairQueueSimulateRequest,
    _user: User = Depends(require_roles(*ADMIN_ROLES)),
    strategies: Strategies = Depends(get_strategies),
    db: Session = Depends(get_db),
) -> FairQueueSimulateResponse:
    return service.simulate_queue(db, payload, strategies=strategies)


@router.get("/fairqueue/config", response_model=FairQueueConfigOut)
def get_config(
    _user: User = Depends(require_roles(*ADMIN_ROLES)),
    db: Session = Depends(get_db),
) -> FairQueueConfigOut:
    return FairQueueConfigOut.model_validate(service.get_active_config(db))


@router.get("/fairqueue/config/history", response_model=list[FairQueueConfigOut])
def get_config_history(
    _user: User = Depends(require_roles(*ADMIN_ROLES)),
    db: Session = Depends(get_db),
) -> list[FairQueueConfigOut]:
    return [FairQueueConfigOut.model_validate(c) for c in service.list_config_history(db)]


@router.put("/fairqueue/config", response_model=FairQueueConfigOut)
def put_config(
    payload: FairQueueConfigUpdateRequest,
    actor: User = Depends(require_roles(UserRole.OWNER)),
    db: Session = Depends(get_db),
) -> FairQueueConfigOut:
    return FairQueueConfigOut.model_validate(service.update_config(db, payload, actor))


@router.get("/fairqueue/overrides", response_model=list[OverrideOut])
def list_overrides(
    include_revoked: bool = Query(default=False),
    _user: User = Depends(require_roles(UserRole.OWNER)),
    db: Session = Depends(get_db),
) -> list[OverrideOut]:
    return [
        OverrideOut.model_validate(r)
        for r in service.list_overrides(db, include_revoked=include_revoked)
    ]


@router.post(
    "/fairqueue/overrides", response_model=OverrideOut, status_code=status.HTTP_201_CREATED
)
def create_override(
    payload: OverrideCreateRequest,
    actor: User = Depends(require_roles(UserRole.OWNER)),
    db: Session = Depends(get_db),
) -> OverrideOut:
    return OverrideOut.model_validate(service.create_override(db, payload, actor))


@router.delete("/fairqueue/overrides/{override_id}", response_model=OverrideOut)
def revoke_override(
    override_id: UUID,
    payload: OverrideRevokeRequest,
    actor: User = Depends(require_roles(UserRole.OWNER)),
    db: Session = Depends(get_db),
) -> OverrideOut:
    return OverrideOut.model_validate(
        service.revoke_override(db, override_id, payload.reason, actor)
    )


@router.post("/fairqueue/allocate-next", response_model=AllocateNextResponse)
def allocate_next(
    payload: AllocateNextRequest,
    actor: User = Depends(require_roles(*ADMIN_ROLES)),
    strategies: Strategies = Depends(get_strategies),
    db: Session = Depends(get_db),
) -> AllocateNextResponse:
    return service.allocate_next(db, payload, actor, strategies)


@router.get("/fairqueue/decisions", response_model=PaginatedResponse[FairQueueDecisionOut])
def list_decisions(
    booking_id: UUID | None = Query(default=None),
    pagination: PaginationParams = Depends(get_pagination),
    _user: User = Depends(require_roles(*ADMIN_ROLES)),
    db: Session = Depends(get_db),
) -> PaginatedResponse[FairQueueDecisionOut]:
    rows, total = service.list_decisions(
        db,
        booking_id=booking_id,
        limit=pagination.limit,
        offset=pagination.offset,
    )
    return PaginatedResponse(
        items=[FairQueueDecisionOut.model_validate(r) for r in rows],
        total=total,
    )


@router.get("/fairqueue/my-position", response_model=list[FarmerPositionItem])
def my_position(
    current_user: User = Depends(require_roles(UserRole.FARMER)),
    strategies: Strategies = Depends(get_strategies),
    db: Session = Depends(get_db),
) -> list[FarmerPositionItem]:
    return service.get_my_position(db, current_user, strategies=strategies)


@router.get("/public/queue", response_model=PublicQueueResponse)
def public_queue(
    service_id: UUID | None = Query(default=None),
    strategies: Strategies = Depends(get_strategies),
    db: Session = Depends(get_db),
) -> PublicQueueResponse:
    return service.get_public_queue(db, strategies=strategies, service_id=service_id)
