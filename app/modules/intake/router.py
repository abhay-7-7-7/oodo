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
from app.modules.auth.models import User
from app.modules.intake import service
from app.modules.intake.schemas import (
    InboundConvertResponse,
    InboundRequestConvert,
    InboundRequestCreate,
    InboundRequestOut,
)

router = APIRouter(prefix="/inbound-requests", tags=["Intake Inbox"])


@router.get("", response_model=PaginatedResponse[InboundRequestOut])
def list_inbound_requests(
    req_status: str | None = Query(default=None, alias="status"),
    channel: str | None = Query(default=None),
    pagination: PaginationParams = Depends(get_pagination),
    _user: User = Depends(require_roles(*ADMIN_ROLES)),
    db: Session = Depends(get_db),
) -> PaginatedResponse[InboundRequestOut]:
    rows, total = service.list_inbound_requests(
        db,
        status=req_status,
        channel=channel,
        limit=pagination.limit,
        offset=pagination.offset,
    )
    return PaginatedResponse(items=[InboundRequestOut.model_validate(r) for r in rows], total=total)


@router.post("", response_model=InboundRequestOut, status_code=status.HTTP_201_CREATED)
def create_inbound_request(
    payload: InboundRequestCreate,
    actor: User = Depends(require_roles(*ADMIN_ROLES)),
    db: Session = Depends(get_db),
) -> InboundRequestOut:
    return InboundRequestOut.model_validate(service.create_inbound_request(db, payload, actor))


@router.post("/{request_id}/convert", response_model=InboundConvertResponse)
def convert_inbound_request(
    request_id: UUID,
    payload: InboundRequestConvert,
    actor: User = Depends(require_roles(*ADMIN_ROLES)),
    strategies: Strategies = Depends(get_strategies),
    db: Session = Depends(get_db),
) -> InboundConvertResponse:
    return service.convert_inbound_request(db, request_id, payload, actor, strategies)


@router.post("/{request_id}/dismiss", response_model=InboundRequestOut)
def dismiss_inbound_request(
    request_id: UUID,
    actor: User = Depends(require_roles(*ADMIN_ROLES)),
    db: Session = Depends(get_db),
) -> InboundRequestOut:
    return InboundRequestOut.model_validate(service.dismiss_inbound_request(db, request_id, actor))
