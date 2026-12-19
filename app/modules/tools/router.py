from typing import Literal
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
from app.modules.tools import service
from app.modules.tools.schemas import (
    ToolCheckoutRequest,
    ToolRentalOut,
    ToolReturnRequest,
    ToolReturnResponse,
)

router = APIRouter(prefix="/tool-rentals", tags=["Small Tool Rentals"])


@router.get("", response_model=PaginatedResponse[ToolRentalOut])
def list_tool_rentals(
    rental_status: Literal["out", "overdue", "returned"] | None = Query(
        default=None, alias="status"
    ),
    pagination: PaginationParams = Depends(get_pagination),
    _user: User = Depends(require_roles(*ADMIN_ROLES)),
    db: Session = Depends(get_db),
) -> PaginatedResponse[ToolRentalOut]:
    rows, total = service.list_tool_rentals(
        db,
        status=rental_status,
        limit=pagination.limit,
        offset=pagination.offset,
    )
    return PaginatedResponse(items=[ToolRentalOut.model_validate(r) for r in rows], total=total)


@router.post("/checkout", response_model=ToolRentalOut, status_code=status.HTTP_201_CREATED)
def checkout_tool(
    payload: ToolCheckoutRequest,
    actor: User = Depends(require_roles(*ADMIN_ROLES)),
    strategies: Strategies = Depends(get_strategies),
    db: Session = Depends(get_db),
) -> ToolRentalOut:
    return ToolRentalOut.model_validate(
        service.checkout_tool(db, payload, actor, strategies=strategies)
    )


@router.post("/{rental_id}/return", response_model=ToolReturnResponse)
def return_tool(
    rental_id: UUID,
    payload: ToolReturnRequest,
    actor: User = Depends(require_roles(*ADMIN_ROLES)),
    strategies: Strategies = Depends(get_strategies),
    db: Session = Depends(get_db),
) -> ToolReturnResponse:
    return service.return_tool(db, rental_id, payload, actor, strategies)
