import datetime as dt
from uuid import UUID

from fastapi import APIRouter, Depends, Query, Response, status
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.deps import ADMIN_ROLES, STAFF_ROLES, get_strategies, require_roles
from app.core.strategies import Strategies
from app.modules.auth.models import User
from app.modules.geo import service
from app.modules.geo.schemas import (
    CheckFeasibilityRequest,
    CheckFeasibilityResponse,
    DayPlanResponse,
    FleetLocationItem,
    GeoFeatureCollection,
    GeoMetaResponse,
    GeoSettingsOut,
    GeoSettingsUpdate,
    MatrixTableResponse,
    RebuildMatrixResponse,
    RoadCreate,
    RoadOut,
    RoadUpdate,
    RouteResponse,
    SpeedProfileOut,
    SpeedProfilesUpdateRequest,
    TravelMatrixResponse,
    VillageCoordinatesUpdate,
)
from app.modules.master.schemas import VillageOut

router = APIRouter(prefix="/geo", tags=["GeoRoute"])


@router.get("/meta", response_model=GeoMetaResponse)
def geo_meta(
    _user: User = Depends(require_roles(*STAFF_ROLES)),
    db: Session = Depends(get_db),
) -> GeoMetaResponse:
    return service.get_geo_meta(db)


@router.get("/matrix-table", response_model=MatrixTableResponse)
def geo_matrix_table(
    machine_type: str = Query(default="tractor"),
    _user: User = Depends(require_roles(*STAFF_ROLES)),
    db: Session = Depends(get_db),
) -> MatrixTableResponse:
    return service.get_matrix_table(db, machine_type=machine_type)


@router.get("/villages", response_model=GeoFeatureCollection)
def geo_villages(
    _user: User = Depends(require_roles(*STAFF_ROLES)),
    db: Session = Depends(get_db),
) -> GeoFeatureCollection:
    return service.get_villages_geojson(db)


@router.get("/roads/admin", response_model=list[RoadOut])
def list_roads_admin(
    _user: User = Depends(require_roles(*ADMIN_ROLES)),
    db: Session = Depends(get_db),
) -> list[RoadOut]:
    return [RoadOut.model_validate(r) for r in service.list_roads_admin(db)]


@router.post("/roads/admin", response_model=RoadOut, status_code=status.HTTP_201_CREATED)
def create_road_admin(
    payload: RoadCreate,
    actor: User = Depends(require_roles(*ADMIN_ROLES)),
    db: Session = Depends(get_db),
) -> RoadOut:
    return RoadOut.model_validate(service.create_road(db, payload, actor))


@router.put("/roads/admin/{road_id}", response_model=RoadOut)
def update_road_admin(
    road_id: UUID,
    payload: RoadUpdate,
    actor: User = Depends(require_roles(*ADMIN_ROLES)),
    db: Session = Depends(get_db),
) -> RoadOut:
    return RoadOut.model_validate(service.update_road(db, road_id, payload, actor))


@router.delete("/roads/admin/{road_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_road_admin(
    road_id: UUID,
    actor: User = Depends(require_roles(*ADMIN_ROLES)),
    db: Session = Depends(get_db),
) -> Response:
    service.delete_road(db, road_id, actor)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get("/roads", response_model=GeoFeatureCollection)
def geo_roads(
    _user: User = Depends(require_roles(*STAFF_ROLES)),
    db: Session = Depends(get_db),
) -> GeoFeatureCollection:
    return service.get_roads_geojson(db)


@router.get("/route", response_model=RouteResponse)
def geo_route(
    from_id: UUID = Query(alias="from"),
    to_id: UUID = Query(alias="to"),
    machine_type: str = Query(default="tractor"),
    _user: User = Depends(require_roles(*STAFF_ROLES)),
    db: Session = Depends(get_db),
) -> RouteResponse:
    return service.get_route(db, from_id, to_id, machine_type=machine_type)


@router.get("/travel-matrix", response_model=TravelMatrixResponse)
def geo_travel_matrix(
    machine_type: str = Query(default="tractor"),
    _user: User = Depends(require_roles(*STAFF_ROLES)),
    db: Session = Depends(get_db),
) -> TravelMatrixResponse:
    return service.get_travel_matrix(db, machine_type=machine_type)


@router.get("/bookings", response_model=GeoFeatureCollection)
def geo_bookings(
    booking_status: str | None = Query(default=None, alias="status"),
    target_date: dt.date | None = Query(default=None, alias="date"),
    _user: User = Depends(require_roles(*STAFF_ROLES)),
    db: Session = Depends(get_db),
) -> GeoFeatureCollection:
    return service.get_bookings_geojson(db, status=booking_status, target_date=target_date)


@router.get("/fleet", response_model=list[FleetLocationItem])
def geo_fleet(
    at: dt.datetime | None = Query(default=None),
    _user: User = Depends(require_roles(*STAFF_ROLES)),
    db: Session = Depends(get_db),
) -> list[FleetLocationItem]:
    return service.get_fleet_locations(db, at=at)


@router.get("/day-plan", response_model=DayPlanResponse)
def geo_day_plan(
    target_date: dt.date = Query(alias="date"),
    resource_id: UUID = Query(),
    _user: User = Depends(require_roles(*STAFF_ROLES)),
    db: Session = Depends(get_db),
) -> DayPlanResponse:
    return service.get_day_plan(db, target_date, resource_id)


@router.post("/check-feasibility", response_model=CheckFeasibilityResponse)
def geo_check_feasibility(
    payload: CheckFeasibilityRequest,
    _user: User = Depends(require_roles(*STAFF_ROLES)),
    strategies: Strategies = Depends(get_strategies),
    db: Session = Depends(get_db),
) -> CheckFeasibilityResponse:
    return service.check_feasibility_dry_run(db, payload, strategies)


@router.put("/villages/{village_id}/coordinates", response_model=VillageOut)
def update_village_coordinates(
    village_id: UUID,
    payload: VillageCoordinatesUpdate,
    actor: User = Depends(require_roles(*ADMIN_ROLES)),
    db: Session = Depends(get_db),
) -> VillageOut:
    return VillageOut.model_validate(
        service.update_village_coordinates(db, village_id, payload, actor)
    )


@router.get("/speed-profiles", response_model=list[SpeedProfileOut])
def get_speed_profiles(
    _user: User = Depends(require_roles(*ADMIN_ROLES)),
    db: Session = Depends(get_db),
) -> list[SpeedProfileOut]:
    return [SpeedProfileOut.model_validate(r) for r in service.list_speed_profiles(db)]


@router.put("/speed-profiles", response_model=list[SpeedProfileOut])
def put_speed_profiles(
    payload: SpeedProfilesUpdateRequest,
    actor: User = Depends(require_roles(*ADMIN_ROLES)),
    db: Session = Depends(get_db),
) -> list[SpeedProfileOut]:
    return [
        SpeedProfileOut.model_validate(r) for r in service.update_speed_profiles(db, payload, actor)
    ]


@router.get("/settings", response_model=GeoSettingsOut)
def get_geo_settings(
    _user: User = Depends(require_roles(*ADMIN_ROLES)),
    db: Session = Depends(get_db),
) -> GeoSettingsOut:
    return service.get_geo_settings(db)


@router.put("/settings", response_model=GeoSettingsOut)
def put_geo_settings(
    payload: GeoSettingsUpdate,
    actor: User = Depends(require_roles(*ADMIN_ROLES)),
    db: Session = Depends(get_db),
) -> GeoSettingsOut:
    return service.update_geo_settings(db, payload, actor)


@router.post("/rebuild-matrix", response_model=RebuildMatrixResponse)
def rebuild_matrix(
    _user: User = Depends(require_roles(*ADMIN_ROLES)),
    db: Session = Depends(get_db),
) -> RebuildMatrixResponse:
    return service.rebuild_matrix(db)
