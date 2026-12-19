from uuid import UUID

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.deps import (
    ADMIN_ROLES,
    PaginationParams,
    get_current_user,
    get_pagination,
    get_strategies,
    require_roles,
)
from app.core.strategies import Strategies
from app.core.types import PaginatedResponse
from app.modules.auth.models import User
from app.modules.notifications import daily_tasks, service
from app.modules.notifications.schemas import AuditLogOut, DailyTasksResult, NotificationOut

router = APIRouter(tags=["Notifications & Audit"])


@router.get("/notifications", response_model=PaginatedResponse[NotificationOut])
def list_notifications(
    farmer_id: UUID | None = Query(default=None),
    pagination: PaginationParams = Depends(get_pagination),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> PaginatedResponse[NotificationOut]:
    rows, total = service.list_notifications(
        db,
        current_user=current_user,
        farmer_id=farmer_id,
        limit=pagination.limit,
        offset=pagination.offset,
    )
    return PaginatedResponse(
        items=[NotificationOut.model_validate(r) for r in rows],
        total=total,
    )


@router.get("/audit-log", response_model=PaginatedResponse[AuditLogOut])
def list_audit_log(
    entity: str | None = Query(default=None),
    entity_id: str | None = Query(default=None),
    pagination: PaginationParams = Depends(get_pagination),
    _user: User = Depends(require_roles(*ADMIN_ROLES)),
    db: Session = Depends(get_db),
) -> PaginatedResponse[AuditLogOut]:
    rows, total = service.list_audit_logs(
        db,
        entity=entity,
        entity_id=entity_id,
        limit=pagination.limit,
        offset=pagination.offset,
    )
    return PaginatedResponse(
        items=[AuditLogOut.model_validate(r) for r in rows],
        total=total,
    )


@router.post("/admin/run-daily-tasks", response_model=DailyTasksResult)
def run_daily_tasks_endpoint(
    _user: User = Depends(require_roles(*ADMIN_ROLES)),
    strategies: Strategies = Depends(get_strategies),
    db: Session = Depends(get_db),
) -> DailyTasksResult:
    return daily_tasks.run_daily_tasks(db, strategies)
