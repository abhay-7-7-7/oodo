from datetime import date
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
from app.modules.auth.models import User, UserRole
from app.modules.fleet import service
from app.modules.fleet.schemas import (
    BreakdownCreate,
    BreakdownOut,
    BreakdownReportResponse,
    BreakdownResolveRequest,
    FuelLogCreate,
    FuelLogOut,
    MachineCreate,
    MachineLocationUpdate,
    MachineOut,
    MachineServiceDueItem,
    MachineUpdate,
    OperatorCreate,
    OperatorLeaveCreate,
    OperatorLeaveOut,
    OperatorOut,
    OperatorPayrollPayRequest,
    OperatorPayrollResponse,
    OperatorUpdate,
    ServiceLogCreate,
    ServiceLogOut,
    SparePartAdjustRequest,
    SparePartCreate,
    SparePartOut,
    SparePartUpdate,
    ToolItemCreate,
    ToolItemOut,
    ToolItemUpdate,
)

router = APIRouter(tags=["Fleet & Fuel"])


# --- Machines ---
@router.get("/machines/service-due", response_model=list[MachineServiceDueItem])
def machines_service_due(
    _user: User = Depends(require_roles(*STAFF_ROLES)),
    db: Session = Depends(get_db),
) -> list[MachineServiceDueItem]:
    return service.get_machines_service_due(db)


@router.get("/machines", response_model=PaginatedResponse[MachineOut])
def list_machines(
    machine_type: str | None = Query(default=None, alias="type"),
    machine_status: str | None = Query(default=None, alias="status"),
    pagination: PaginationParams = Depends(get_pagination),
    _user: User = Depends(require_roles(*STAFF_ROLES)),
    db: Session = Depends(get_db),
) -> PaginatedResponse[MachineOut]:
    rows, total = service.list_machines(
        db,
        machine_type=machine_type,
        status=machine_status,
        limit=pagination.limit,
        offset=pagination.offset,
    )
    return PaginatedResponse(items=[MachineOut.model_validate(r) for r in rows], total=total)


@router.get("/machines/{machine_id}", response_model=MachineOut)
def get_machine(
    machine_id: UUID,
    _user: User = Depends(require_roles(*STAFF_ROLES)),
    db: Session = Depends(get_db),
) -> MachineOut:
    return MachineOut.model_validate(service.get_machine(db, machine_id))


@router.post("/machines", response_model=MachineOut, status_code=status.HTTP_201_CREATED)
def create_machine(
    payload: MachineCreate,
    actor: User = Depends(require_roles(*ADMIN_ROLES)),
    db: Session = Depends(get_db),
) -> MachineOut:
    return MachineOut.model_validate(service.create_machine(db, payload, actor))


@router.patch("/machines/{machine_id}", response_model=MachineOut)
def update_machine(
    machine_id: UUID,
    payload: MachineUpdate,
    actor: User = Depends(require_roles(*ADMIN_ROLES)),
    db: Session = Depends(get_db),
) -> MachineOut:
    return MachineOut.model_validate(service.update_machine(db, machine_id, payload, actor))


@router.put("/machines/{machine_id}/location", response_model=MachineOut)
def update_machine_location(
    machine_id: UUID,
    payload: MachineLocationUpdate,
    actor: User = Depends(require_roles(*ADMIN_ROLES)),
    strategies: Strategies = Depends(get_strategies),
    db: Session = Depends(get_db),
) -> MachineOut:
    return MachineOut.model_validate(
        service.update_machine_location(db, machine_id, payload, actor, strategies)
    )


# --- Operators ---
@router.get("/operators", response_model=PaginatedResponse[OperatorOut])
def list_operators(
    active_only: bool = Query(default=False),
    pagination: PaginationParams = Depends(get_pagination),
    current_user: User = Depends(require_roles(*STAFF_ROLES)),
    db: Session = Depends(get_db),
) -> PaginatedResponse[OperatorOut]:
    items, total = service.list_operators(
        db,
        current_user,
        active_only=active_only,
        limit=pagination.limit,
        offset=pagination.offset,
    )
    return PaginatedResponse(items=items, total=total)


@router.get("/operators/{operator_id}", response_model=OperatorOut)
def get_operator(
    operator_id: UUID,
    current_user: User = Depends(require_roles(*STAFF_ROLES)),
    db: Session = Depends(get_db),
) -> OperatorOut:
    return service.get_operator_out(db, current_user, operator_id)


@router.post("/operators", response_model=OperatorOut, status_code=status.HTTP_201_CREATED)
def create_operator(
    payload: OperatorCreate,
    actor: User = Depends(require_roles(*ADMIN_ROLES)),
    db: Session = Depends(get_db),
) -> OperatorOut:
    return service.create_operator(db, payload, actor)


@router.patch("/operators/{operator_id}", response_model=OperatorOut)
def update_operator(
    operator_id: UUID,
    payload: OperatorUpdate,
    actor: User = Depends(require_roles(*ADMIN_ROLES)),
    db: Session = Depends(get_db),
) -> OperatorOut:
    return service.update_operator(db, operator_id, payload, actor)


@router.get("/operators/{operator_id}/leaves", response_model=list[OperatorLeaveOut])
def list_operator_leaves(
    operator_id: UUID,
    _user: User = Depends(require_roles(*STAFF_ROLES)),
    db: Session = Depends(get_db),
) -> list[OperatorLeaveOut]:
    return [
        OperatorLeaveOut.model_validate(r) for r in service.list_operator_leaves(db, operator_id)
    ]


@router.post(
    "/operators/{operator_id}/leaves",
    response_model=OperatorLeaveOut,
    status_code=status.HTTP_201_CREATED,
)
def create_operator_leave(
    operator_id: UUID,
    payload: OperatorLeaveCreate,
    actor: User = Depends(require_roles(*ADMIN_ROLES)),
    db: Session = Depends(get_db),
) -> OperatorLeaveOut:
    return OperatorLeaveOut.model_validate(
        service.create_operator_leave(db, operator_id, payload, actor)
    )


@router.get("/operators/{operator_id}/payroll", response_model=OperatorPayrollResponse)
def get_operator_payroll(
    operator_id: UUID,
    from_date: date = Query(alias="from"),
    to_date: date = Query(alias="to"),
    current_user: User = Depends(
        require_roles(UserRole.OWNER, UserRole.MANAGER, UserRole.OPERATOR)
    ),
    db: Session = Depends(get_db),
) -> OperatorPayrollResponse:
    return service.compute_operator_payroll(db, current_user, operator_id, from_date, to_date)


@router.post("/operators/{operator_id}/payroll/pay")
def pay_operator_payroll(
    operator_id: UUID,
    payload: OperatorPayrollPayRequest,
    actor: User = Depends(require_roles(*ADMIN_ROLES)),
    db: Session = Depends(get_db),
) -> dict:
    return service.mark_operator_payroll_paid(db, operator_id, payload, actor)


# --- Tool Items ---
@router.get("/tool-items/availability", response_model=list[ToolItemOut])
def tool_items_availability(
    tool_type: str | None = Query(default=None, alias="type"),
    _user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[ToolItemOut]:
    rows, _total = service.list_tool_items(
        db, tool_type=tool_type, status="in_store", limit=500, offset=0
    )
    return [ToolItemOut.model_validate(r) for r in rows]


@router.get("/tool-items", response_model=PaginatedResponse[ToolItemOut])
def list_tool_items(
    tool_type: str | None = Query(default=None, alias="type"),
    tool_status: str | None = Query(default=None, alias="status"),
    pagination: PaginationParams = Depends(get_pagination),
    _user: User = Depends(require_roles(*STAFF_ROLES)),
    db: Session = Depends(get_db),
) -> PaginatedResponse[ToolItemOut]:
    rows, total = service.list_tool_items(
        db,
        tool_type=tool_type,
        status=tool_status,
        limit=pagination.limit,
        offset=pagination.offset,
    )
    return PaginatedResponse(items=[ToolItemOut.model_validate(r) for r in rows], total=total)


@router.post("/tool-items", response_model=ToolItemOut, status_code=status.HTTP_201_CREATED)
def create_tool_item(
    payload: ToolItemCreate,
    actor: User = Depends(require_roles(*ADMIN_ROLES)),
    db: Session = Depends(get_db),
) -> ToolItemOut:
    return ToolItemOut.model_validate(service.create_tool_item(db, payload, actor))


@router.patch("/tool-items/{tool_item_id}", response_model=ToolItemOut)
def update_tool_item(
    tool_item_id: UUID,
    payload: ToolItemUpdate,
    actor: User = Depends(require_roles(*ADMIN_ROLES)),
    db: Session = Depends(get_db),
) -> ToolItemOut:
    return ToolItemOut.model_validate(service.update_tool_item(db, tool_item_id, payload, actor))


# --- Fuel Logs ---
@router.get("/fuel-logs", response_model=PaginatedResponse[FuelLogOut])
def list_fuel_logs(
    machine_id: UUID | None = Query(default=None),
    pagination: PaginationParams = Depends(get_pagination),
    _user: User = Depends(require_roles(*STAFF_ROLES)),
    db: Session = Depends(get_db),
) -> PaginatedResponse[FuelLogOut]:
    rows, total = service.list_fuel_logs(
        db, machine_id=machine_id, limit=pagination.limit, offset=pagination.offset
    )
    return PaginatedResponse(items=[FuelLogOut.model_validate(r) for r in rows], total=total)


@router.post("/fuel-logs", response_model=FuelLogOut, status_code=status.HTTP_201_CREATED)
def create_fuel_log(
    payload: FuelLogCreate,
    actor: User = Depends(require_roles(*STAFF_ROLES)),
    strategies: Strategies = Depends(get_strategies),
    db: Session = Depends(get_db),
) -> FuelLogOut:
    return FuelLogOut.model_validate(service.create_fuel_log(db, payload, actor, strategies))


# --- Breakdowns ---
@router.post(
    "/machines/{machine_id}/breakdowns",
    response_model=BreakdownReportResponse,
    status_code=status.HTTP_201_CREATED,
)
def report_breakdown(
    machine_id: UUID,
    payload: BreakdownCreate,
    actor: User = Depends(require_roles(*STAFF_ROLES)),
    strategies: Strategies = Depends(get_strategies),
    db: Session = Depends(get_db),
) -> BreakdownReportResponse:
    return service.report_breakdown(db, machine_id, payload, actor, strategies)


@router.post("/breakdowns/{breakdown_id}/resolve", response_model=BreakdownOut)
def resolve_breakdown(
    breakdown_id: UUID,
    payload: BreakdownResolveRequest,
    actor: User = Depends(require_roles(UserRole.OWNER, UserRole.MANAGER, UserRole.MECHANIC)),
    db: Session = Depends(get_db),
) -> BreakdownOut:
    return BreakdownOut.model_validate(service.resolve_breakdown(db, breakdown_id, payload, actor))


# --- Service Logs ---
@router.get("/machines/{machine_id}/service-logs", response_model=PaginatedResponse[ServiceLogOut])
def list_service_logs(
    machine_id: UUID,
    pagination: PaginationParams = Depends(get_pagination),
    _user: User = Depends(require_roles(*STAFF_ROLES)),
    db: Session = Depends(get_db),
) -> PaginatedResponse[ServiceLogOut]:
    rows, total = service.list_service_logs(
        db, machine_id, limit=pagination.limit, offset=pagination.offset
    )
    return PaginatedResponse(items=[ServiceLogOut.model_validate(r) for r in rows], total=total)


@router.post(
    "/machines/{machine_id}/service-logs",
    response_model=ServiceLogOut,
    status_code=status.HTTP_201_CREATED,
)
def create_service_log(
    machine_id: UUID,
    payload: ServiceLogCreate,
    actor: User = Depends(require_roles(UserRole.OWNER, UserRole.MANAGER, UserRole.MECHANIC)),
    db: Session = Depends(get_db),
) -> ServiceLogOut:
    return ServiceLogOut.model_validate(service.create_service_log(db, machine_id, payload, actor))


# --- Spare Parts ---
@router.get("/spare-parts", response_model=PaginatedResponse[SparePartOut])
def list_spare_parts(
    pagination: PaginationParams = Depends(get_pagination),
    _user: User = Depends(require_roles(*STAFF_ROLES)),
    db: Session = Depends(get_db),
) -> PaginatedResponse[SparePartOut]:
    rows, total = service.list_spare_parts(db, pagination.limit, pagination.offset)
    return PaginatedResponse(items=[SparePartOut.model_validate(r) for r in rows], total=total)


@router.post("/spare-parts", response_model=SparePartOut, status_code=status.HTTP_201_CREATED)
def create_spare_part(
    payload: SparePartCreate,
    actor: User = Depends(require_roles(UserRole.OWNER, UserRole.MANAGER, UserRole.MECHANIC)),
    db: Session = Depends(get_db),
) -> SparePartOut:
    return SparePartOut.model_validate(service.create_spare_part(db, payload, actor))


@router.patch("/spare-parts/{part_id}", response_model=SparePartOut)
def update_spare_part(
    part_id: UUID,
    payload: SparePartUpdate,
    actor: User = Depends(require_roles(UserRole.OWNER, UserRole.MANAGER, UserRole.MECHANIC)),
    db: Session = Depends(get_db),
) -> SparePartOut:
    return SparePartOut.model_validate(service.update_spare_part(db, part_id, payload, actor))


@router.post("/spare-parts/{part_id}/adjust", response_model=SparePartOut)
def adjust_spare_part(
    part_id: UUID,
    payload: SparePartAdjustRequest,
    actor: User = Depends(require_roles(UserRole.OWNER, UserRole.MANAGER, UserRole.MECHANIC)),
    db: Session = Depends(get_db),
) -> SparePartOut:
    return SparePartOut.model_validate(service.adjust_spare_part(db, part_id, payload, actor))
