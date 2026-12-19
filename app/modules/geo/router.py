import datetime as dt
from typing import Any
from uuid import UUID

from fastapi import APIRouter, Depends, Header, Query, Response, status
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.deps import ADMIN_ROLES, STAFF_ROLES, get_strategies, require_roles
from app.core.strategies import Strategies
from app.modules.auth.models import User, UserRole
from app.modules.geo import demo_helpers, service
from app.modules.geo.graph import get_matrix_cache
from app.modules.geo.schemas import (
    BookingBurstRequest,
    BookingBurstResponse,
    CheckFeasibilityRequest,
    CheckFeasibilityResponse,
    DayPlanResponse,
    FleetResponse,
    FleetShuffleRequest,
    FleetShuffleResponse,
    GeoFeatureCollection,
    GeoMetaResponse,
    GeoSettingsOut,
    GeoSettingsUpdate,
    MatrixTableResponse,
    NearestMachinesResponse,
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
demo_router = APIRouter(prefix="/dev/demo", tags=["Demo Tools"])

_GEO_STATIC_CACHE: dict[tuple[str, int, str], tuple[str, Any]] = {}


def _cached_geo_response(
    *,
    key: tuple[str, int, str],
    builder: Any,
    if_none_match: str | None,
    response: Response,
) -> Any:
    etag = f'W/"geo-{key[0]}-v{key[1]}-{key[2]}"'
    response.headers["ETag"] = etag
    response.headers["Cache-Control"] = "private, max-age=30"
    if if_none_match and etag in if_none_match:
        return Response(status_code=status.HTTP_304_NOT_MODIFIED, headers={"ETag": etag})
    cached = _GEO_STATIC_CACHE.get(key)
    if cached is not None:
        return cached[1]
    val = builder()
    if len(_GEO_STATIC_CACHE) > 64:
        _GEO_STATIC_CACHE.clear()
    _GEO_STATIC_CACHE[key] = (etag, val)
    return val


@router.get("/meta", response_model=GeoMetaResponse)
def geo_meta(
    response: Response,
    if_none_match: str | None = Header(default=None),
    _user: User = Depends(require_roles(*STAFF_ROLES)),
    db: Session = Depends(get_db),
) -> GeoMetaResponse | Response:
    ver = get_matrix_cache().get_snapshot(db).version
    return _cached_geo_response(
        key=("meta", ver, "default"),
        builder=lambda: service.get_geo_meta(db),
        if_none_match=if_none_match,
        response=response,
    )


@router.get("/matrix-table", response_model=MatrixTableResponse)
def geo_matrix_table(
    response: Response,
    machine_type: str = Query(default="tractor"),
    if_none_match: str | None = Header(default=None),
    _user: User = Depends(require_roles(*STAFF_ROLES)),
    db: Session = Depends(get_db),
) -> MatrixTableResponse | Response:
    ver = get_matrix_cache().get_snapshot(db).version
    return _cached_geo_response(
        key=("matrix_table", ver, machine_type),
        builder=lambda: service.get_matrix_table(db, machine_type=machine_type),
        if_none_match=if_none_match,
        response=response,
    )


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
    response: Response,
    if_none_match: str | None = Header(default=None),
    _user: User = Depends(require_roles(*STAFF_ROLES)),
    db: Session = Depends(get_db),
) -> GeoFeatureCollection | Response:
    ver = get_matrix_cache().get_snapshot(db).version
    return _cached_geo_response(
        key=("roads", ver, "default"),
        builder=lambda: service.get_roads_geojson(db),
        if_none_match=if_none_match,
        response=response,
    )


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
    response: Response,
    machine_type: str = Query(default="tractor"),
    if_none_match: str | None = Header(default=None),
    _user: User = Depends(require_roles(*STAFF_ROLES)),
    db: Session = Depends(get_db),
) -> TravelMatrixResponse | Response:
    ver = get_matrix_cache().get_snapshot(db).version
    return _cached_geo_response(
        key=("travel_matrix", ver, machine_type),
        builder=lambda: service.get_travel_matrix(db, machine_type=machine_type),
        if_none_match=if_none_match,
        response=response,
    )


@router.get("/bookings", response_model=GeoFeatureCollection)
def geo_bookings(
    booking_status: str | None = Query(default=None, alias="status"),
    target_date: dt.date | None = Query(default=None, alias="date"),
    _user: User = Depends(require_roles(*STAFF_ROLES)),
    db: Session = Depends(get_db),
) -> GeoFeatureCollection:
    return service.get_bookings_geojson(db, status=booking_status, target_date=target_date)


@router.get("/fleet", response_model=FleetResponse)
def geo_fleet(
    at: dt.datetime | None = Query(default=None),
    _user: User = Depends(require_roles(*STAFF_ROLES)),
    db: Session = Depends(get_db),
) -> FleetResponse:
    return service.get_fleet_locations(db, at=at)


@router.get("/nearest-machines", response_model=NearestMachinesResponse)
def geo_nearest_machines(
    village_id: UUID = Query(),
    service_id: UUID = Query(),
    start: dt.datetime = Query(),
    _user: User = Depends(require_roles(*STAFF_ROLES)),
    strategies: Strategies = Depends(get_strategies),
    db: Session = Depends(get_db),
) -> NearestMachinesResponse:
    return service.get_nearest_machines(
        db,
        village_id=village_id,
        service_id=service_id,
        start=start,
        strategies=strategies,
    )


@router.post("/fleet/shuffle", response_model=FleetShuffleResponse)
def geo_fleet_shuffle(
    payload: FleetShuffleRequest = FleetShuffleRequest(),
    actor: User = Depends(require_roles(UserRole.OWNER)),
    db: Session = Depends(get_db),
) -> FleetShuffleResponse:
    return service.shuffle_fleet(db, payload, actor)


@demo_router.post("/booking-burst", response_model=BookingBurstResponse)
def dev_demo_booking_burst(
    payload: BookingBurstRequest = BookingBurstRequest(),
    actor: User = Depends(require_roles(UserRole.OWNER)),
    strategies: Strategies = Depends(get_strategies),
    db: Session = Depends(get_db),
) -> BookingBurstResponse:
    return service.demo_booking_burst(db, payload, actor, strategies)


@demo_router.post("/fast-forward-job", response_model=demo_helpers.FastForwardJobResponse)
def dev_demo_fast_forward_job(
    payload: demo_helpers.FastForwardJobRequest,
    actor: User = Depends(require_roles(UserRole.OWNER)),
    strategies: Strategies = Depends(get_strategies),
    db: Session = Depends(get_db),
) -> demo_helpers.FastForwardJobResponse:
    return demo_helpers.fast_forward_job(db, payload, actor, strategies)


@demo_router.post("/reset-showcase")
def dev_demo_reset_showcase(
    payload: demo_helpers.ResetShowcaseRequest,
    _actor: User = Depends(require_roles(UserRole.OWNER)),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    _GEO_STATIC_CACHE.clear()
    return demo_helpers.reset_showcase(db, payload)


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
