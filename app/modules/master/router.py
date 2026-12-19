from uuid import UUID

from fastapi import APIRouter, Depends, Query, Response, status
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.deps import (
    ADMIN_ROLES,
    STAFF_ROLES,
    PaginationParams,
    get_current_user,
    get_pagination,
    require_roles,
)
from app.core.types import PaginatedResponse
from app.modules.auth.models import User
from app.modules.master import service
from app.modules.master.schemas import (
    FarmerCreate,
    FarmerGroupCreate,
    FarmerGroupOut,
    FarmerGroupUpdate,
    FarmerHistoryItem,
    FarmerLedgerResponse,
    FarmerOut,
    FarmerUpdate,
    FieldCreate,
    FieldOut,
    FieldUpdate,
    GroupRateOut,
    GroupRateUpsert,
    ServiceCreate,
    ServiceOut,
    ServiceUpdate,
    VillageCreate,
    VillageOut,
    VillageUpdate,
)

router = APIRouter(tags=["Master Data"])


# --- Villages ---
@router.get("/villages", response_model=PaginatedResponse[VillageOut])
def list_villages(
    pagination: PaginationParams = Depends(get_pagination),
    _user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> PaginatedResponse[VillageOut]:
    rows, total = service.list_villages(db, pagination.limit, pagination.offset)
    return PaginatedResponse(items=[VillageOut.model_validate(r) for r in rows], total=total)


@router.get("/villages/{village_id}", response_model=VillageOut)
def get_village(
    village_id: UUID,
    _user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> VillageOut:
    return VillageOut.model_validate(service.get_village(db, village_id))


@router.post("/villages", response_model=VillageOut, status_code=status.HTTP_201_CREATED)
def create_village(
    payload: VillageCreate,
    actor: User = Depends(require_roles(*ADMIN_ROLES)),
    db: Session = Depends(get_db),
) -> VillageOut:
    return VillageOut.model_validate(service.create_village(db, payload, actor))


@router.patch("/villages/{village_id}", response_model=VillageOut)
def update_village(
    village_id: UUID,
    payload: VillageUpdate,
    actor: User = Depends(require_roles(*ADMIN_ROLES)),
    db: Session = Depends(get_db),
) -> VillageOut:
    return VillageOut.model_validate(service.update_village(db, village_id, payload, actor))


@router.delete("/villages/{village_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_village(
    village_id: UUID,
    actor: User = Depends(require_roles(*ADMIN_ROLES)),
    db: Session = Depends(get_db),
) -> Response:
    service.delete_village(db, village_id, actor)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


# --- Farmer Groups ---
@router.get("/farmer-groups", response_model=PaginatedResponse[FarmerGroupOut])
def list_farmer_groups(
    pagination: PaginationParams = Depends(get_pagination),
    _user: User = Depends(require_roles(*STAFF_ROLES)),
    db: Session = Depends(get_db),
) -> PaginatedResponse[FarmerGroupOut]:
    rows, total = service.list_farmer_groups(db, pagination.limit, pagination.offset)
    return PaginatedResponse(items=[FarmerGroupOut.model_validate(r) for r in rows], total=total)


@router.get("/farmer-groups/{group_id}", response_model=FarmerGroupOut)
def get_farmer_group(
    group_id: UUID,
    _user: User = Depends(require_roles(*STAFF_ROLES)),
    db: Session = Depends(get_db),
) -> FarmerGroupOut:
    return FarmerGroupOut.model_validate(service.get_farmer_group(db, group_id))


@router.post("/farmer-groups", response_model=FarmerGroupOut, status_code=status.HTTP_201_CREATED)
def create_farmer_group(
    payload: FarmerGroupCreate,
    actor: User = Depends(require_roles(*ADMIN_ROLES)),
    db: Session = Depends(get_db),
) -> FarmerGroupOut:
    return FarmerGroupOut.model_validate(service.create_farmer_group(db, payload, actor))


@router.patch("/farmer-groups/{group_id}", response_model=FarmerGroupOut)
def update_farmer_group(
    group_id: UUID,
    payload: FarmerGroupUpdate,
    actor: User = Depends(require_roles(*ADMIN_ROLES)),
    db: Session = Depends(get_db),
) -> FarmerGroupOut:
    return FarmerGroupOut.model_validate(service.update_farmer_group(db, group_id, payload, actor))


@router.get("/farmer-groups/{group_id}/rates", response_model=list[GroupRateOut])
def list_group_rates(
    group_id: UUID,
    _user: User = Depends(require_roles(*STAFF_ROLES)),
    db: Session = Depends(get_db),
) -> list[GroupRateOut]:
    return [GroupRateOut.model_validate(r) for r in service.list_group_rates(db, group_id)]


@router.post("/farmer-groups/{group_id}/rates", response_model=GroupRateOut)
def upsert_group_rate(
    group_id: UUID,
    payload: GroupRateUpsert,
    actor: User = Depends(require_roles(*ADMIN_ROLES)),
    db: Session = Depends(get_db),
) -> GroupRateOut:
    return GroupRateOut.model_validate(service.upsert_group_rate(db, group_id, payload, actor))


@router.delete(
    "/farmer-groups/{group_id}/rates/{service_id}",
    status_code=status.HTTP_204_NO_CONTENT,
)
def delete_group_rate(
    group_id: UUID,
    service_id: UUID,
    actor: User = Depends(require_roles(*ADMIN_ROLES)),
    db: Session = Depends(get_db),
) -> Response:
    service.delete_group_rate(db, group_id, service_id, actor)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


# --- Farmers ---
@router.get("/farmers", response_model=PaginatedResponse[FarmerOut])
def list_farmers(
    village_id: UUID | None = Query(default=None),
    group_id: UUID | None = Query(default=None),
    search: str | None = Query(default=None),
    pagination: PaginationParams = Depends(get_pagination),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> PaginatedResponse[FarmerOut]:
    items, total = service.list_farmers(
        db,
        current_user,
        village_id=village_id,
        group_id=group_id,
        search=search,
        limit=pagination.limit,
        offset=pagination.offset,
    )
    return PaginatedResponse(items=items, total=total)


@router.get("/farmers/{farmer_id}", response_model=FarmerOut)
def get_farmer(
    farmer_id: UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> FarmerOut:
    return service.get_farmer_out(db, current_user, farmer_id)


@router.post("/farmers", response_model=FarmerOut, status_code=status.HTTP_201_CREATED)
def create_farmer(
    payload: FarmerCreate,
    actor: User = Depends(require_roles(*ADMIN_ROLES)),
    db: Session = Depends(get_db),
) -> FarmerOut:
    return service.create_farmer(db, payload, actor)


@router.patch("/farmers/{farmer_id}", response_model=FarmerOut)
def update_farmer(
    farmer_id: UUID,
    payload: FarmerUpdate,
    actor: User = Depends(require_roles(*ADMIN_ROLES)),
    db: Session = Depends(get_db),
) -> FarmerOut:
    return service.update_farmer(db, farmer_id, payload, actor)


@router.get("/farmers/{farmer_id}/fields", response_model=list[FieldOut])
def get_farmer_fields(
    farmer_id: UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[FieldOut]:
    return [
        FieldOut.model_validate(f) for f in service.get_farmer_fields(db, current_user, farmer_id)
    ]


@router.get("/farmers/{farmer_id}/history", response_model=list[FarmerHistoryItem])
def get_farmer_history(
    farmer_id: UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[FarmerHistoryItem]:
    return service.get_farmer_history(db, current_user, farmer_id)


@router.get("/farmers/{farmer_id}/ledger", response_model=FarmerLedgerResponse)
def get_farmer_ledger(
    farmer_id: UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> FarmerLedgerResponse:
    return service.get_farmer_ledger(db, current_user, farmer_id)


# --- Fields ---
@router.get("/fields", response_model=PaginatedResponse[FieldOut])
def list_fields(
    farmer_id: UUID | None = Query(default=None),
    village_id: UUID | None = Query(default=None),
    pagination: PaginationParams = Depends(get_pagination),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> PaginatedResponse[FieldOut]:
    rows, total = service.list_fields(
        db,
        current_user,
        farmer_id=farmer_id,
        village_id=village_id,
        limit=pagination.limit,
        offset=pagination.offset,
    )
    return PaginatedResponse(items=[FieldOut.model_validate(r) for r in rows], total=total)


@router.get("/fields/{field_id}", response_model=FieldOut)
def get_field(
    field_id: UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> FieldOut:
    return FieldOut.model_validate(service.get_field(db, current_user, field_id))


@router.post("/fields", response_model=FieldOut, status_code=status.HTTP_201_CREATED)
def create_field(
    payload: FieldCreate,
    actor: User = Depends(require_roles(*ADMIN_ROLES)),
    db: Session = Depends(get_db),
) -> FieldOut:
    return FieldOut.model_validate(service.create_field(db, payload, actor))


@router.patch("/fields/{field_id}", response_model=FieldOut)
def update_field(
    field_id: UUID,
    payload: FieldUpdate,
    actor: User = Depends(require_roles(*ADMIN_ROLES)),
    db: Session = Depends(get_db),
) -> FieldOut:
    return FieldOut.model_validate(service.update_field(db, field_id, payload, actor))


# --- Services ---
@router.get("/services", response_model=PaginatedResponse[ServiceOut])
def list_services(
    active_only: bool = Query(default=False),
    pagination: PaginationParams = Depends(get_pagination),
    _user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> PaginatedResponse[ServiceOut]:
    rows, total = service.list_services(
        db, active_only=active_only, limit=pagination.limit, offset=pagination.offset
    )
    return PaginatedResponse(items=[ServiceOut.model_validate(r) for r in rows], total=total)


@router.get("/services/{service_id}", response_model=ServiceOut)
def get_service(
    service_id: UUID,
    _user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> ServiceOut:
    return ServiceOut.model_validate(service.get_service(db, service_id))


@router.post("/services", response_model=ServiceOut, status_code=status.HTTP_201_CREATED)
def create_service(
    payload: ServiceCreate,
    actor: User = Depends(require_roles(*ADMIN_ROLES)),
    db: Session = Depends(get_db),
) -> ServiceOut:
    return ServiceOut.model_validate(service.create_service(db, payload, actor))


@router.patch("/services/{service_id}", response_model=ServiceOut)
def update_service(
    service_id: UUID,
    payload: ServiceUpdate,
    actor: User = Depends(require_roles(*ADMIN_ROLES)),
    db: Session = Depends(get_db),
) -> ServiceOut:
    return ServiceOut.model_validate(service.update_service(db, service_id, payload, actor))
