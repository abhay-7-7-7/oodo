import datetime as dt
from decimal import Decimal
from typing import Any, Literal
from uuid import UUID

from pydantic import BaseModel, Field

from app.core.types import ORMModel

RoadType = Literal["state_highway", "district_road", "village_road", "kachha"]


class GeoPoint(BaseModel):
    type: Literal["Point"] = "Point"
    coordinates: list[float]  # [lng, lat]


class GeoLineString(BaseModel):
    type: Literal["LineString"] = "LineString"
    coordinates: list[list[float]]  # [[lng, lat], ...]


class GeoFeature(BaseModel):
    type: Literal["Feature"] = "Feature"
    geometry: GeoPoint | GeoLineString
    properties: dict[str, Any]


class GeoFeatureCollection(BaseModel):
    type: Literal["FeatureCollection"] = "FeatureCollection"
    features: list[GeoFeature]


class RouteNodeOut(BaseModel):
    id: UUID
    name: str
    is_depot: bool = False


class RouteLegOut(BaseModel):
    from_id: UUID
    to_id: UUID
    from_name: str
    to_name: str
    distance_km: float
    minutes: float
    road_type: str
    geometry: GeoLineString


class RouteResponse(BaseModel):
    from_id: UUID
    to_id: UUID
    machine_type: str
    path: list[RouteNodeOut]
    geometry: GeoLineString
    distance_km: float
    minutes: float
    legs: list[RouteLegOut]
    avoided_edges: list[dict[str, Any]] = []
    version: int


class GeoMetaResponse(BaseModel):
    depot: dict[str, Any] | None = None
    village_count: int
    graph_version: int
    bounds: dict[str, float]
    center: dict[str, float]
    default_zoom: int


class MatrixTableResponse(BaseModel):
    version: int
    machine_type: str
    names: list[str]
    rows: list[dict[str, Any]]


class TravelMatrixResponse(BaseModel):
    version: int
    machine_type: str
    villages: list[RouteNodeOut]
    matrix: list[list[float | None]]


class FleetLocationItem(BaseModel):
    resource_type: Literal["machine", "operator"]
    resource_id: UUID
    label: str
    code: str | None = None
    type: str | None = None
    machine_type: str | None = None
    status: str
    location_kind: Literal["in_inventory", "deployed", "on_job", "broken", "in_service"] = (
        "in_inventory"
    )
    village_id: UUID | None = None
    village_name: str | None = None
    current_village_id: UUID | None = None
    current_village_name: str | None = None
    since: dt.datetime | None = None
    current_job: dict[str, Any] | None = None
    next_job: dict[str, Any] | None = None
    geometry: GeoPoint | None = None


class FleetSummary(BaseModel):
    total_machines: int
    total_operators: int
    by_village: dict[str, int]
    by_type: dict[str, int]
    by_location_kind: dict[str, int]


class FleetResponse(BaseModel):
    items: list[FleetLocationItem]
    summary: FleetSummary


class NearestMachineItem(BaseModel):
    machine_id: UUID
    code: str
    type: str
    status: str
    current_village_id: UUID | None = None
    current_village_name: str | None = None
    origin_village_id: UUID | None = None
    origin_village_name: str | None = None
    travel_minutes: float
    feasible: bool
    reason: str | None = None
    earliest_feasible_start: dt.datetime | None = None
    is_nearest: bool = False


class NearestMachinesResponse(BaseModel):
    village_id: UUID
    service_id: UUID
    start: dt.datetime
    end: dt.datetime
    items: list[NearestMachineItem]


class FleetShuffleRequest(BaseModel):
    seed: int | None = None


class FleetShuffleResponse(BaseModel):
    seed: int
    machines_updated: int
    operators_updated: int
    fleet: FleetResponse


class BookingBurstRequest(BaseModel):
    n: int = Field(default=20, ge=1, le=50)
    service_id: UUID | None = None


class BookingBurstResponse(BaseModel):
    created: int
    booking_ids: list[UUID]


class DayPlanStop(BaseModel):
    booking_id: UUID
    job_id: UUID | None = None
    village_id: UUID | None = None
    village_name: str | None = None
    service_name: str | None = None
    start: dt.datetime
    end: dt.datetime


class DayPlanLeg(BaseModel):
    from_id: UUID | None = None
    to_id: UUID | None = None
    from_name: str | None = None
    to_name: str | None = None
    depart_at: dt.datetime
    arrive_by: dt.datetime
    distance_km: float
    travel_minutes: float
    available_minutes: float
    idle_minutes: float
    infeasible: bool
    avoided_edges: list[dict[str, Any]] = []
    geometry: GeoLineString | None = None


class DayPlanResponse(BaseModel):
    date: dt.date
    resource_id: UUID
    resource_type: str
    resource_label: str
    stops: list[DayPlanStop]
    legs: list[DayPlanLeg]
    total_travel_minutes: float
    total_idle_minutes: float
    has_infeasible_leg: bool


class CheckFeasibilityRequest(BaseModel):
    booking_id: UUID | None = None
    village_id: UUID | None = None
    service_id: UUID | None = None
    start: dt.datetime
    end: dt.datetime | None = None
    resource_ids: list[UUID] | None = None


class ResourceFeasibilityResult(BaseModel):
    resource_id: UUID
    resource_type: str
    resource_label: str
    feasible: bool
    direction: str | None = None
    reason: str | None = None
    travel_minutes_from_previous: float
    available_minutes_from_previous: float
    travel_minutes_to_next: float | None = None
    available_minutes_to_next: float | None = None
    earliest_feasible_start: dt.datetime | None = None


class CheckFeasibilityResponse(BaseModel):
    feasible: bool
    target_village_id: UUID
    start: dt.datetime
    end: dt.datetime
    results: list[ResourceFeasibilityResult]


class VillageCoordinatesUpdate(BaseModel):
    lat: Decimal = Field(ge=-90, le=90)
    lng: Decimal = Field(ge=-180, le=180)


class RoadCreate(BaseModel):
    village_a_id: UUID
    village_b_id: UUID
    distance_km: Decimal = Field(gt=0)
    road_type: RoadType = "district_road"
    condition_factor: Decimal = Field(ge=1, default=Decimal("1.000"))
    note: str | None = None
    is_active: bool = True


class RoadUpdate(BaseModel):
    distance_km: Decimal | None = Field(default=None, gt=0)
    road_type: RoadType | None = None
    condition_factor: Decimal | None = Field(default=None, ge=1)
    note: str | None = None
    is_active: bool | None = None


class RoadOut(ORMModel):
    id: UUID
    village_a_id: UUID
    village_b_id: UUID
    distance_km: Decimal
    road_type: str
    condition_factor: Decimal = Decimal("1.000")
    note: str | None = None
    is_active: bool
    created_at: dt.datetime
    updated_at: dt.datetime


class SpeedProfileIn(BaseModel):
    machine_type: str = Field(min_length=1, max_length=40)
    speed_kmph: Decimal = Field(gt=0)
    notes: str | None = None


class SpeedProfileOut(ORMModel):
    machine_type: str
    speed_kmph: Decimal
    notes: str | None


class SpeedProfilesUpdateRequest(BaseModel):
    profiles: list[SpeedProfileIn] = Field(min_length=1)


class GeoSettingsOut(BaseModel):
    rain_multiplier: float
    road_type_factors: dict[str, float]
    elapsed_ms: float | None = None
    graph_version: int | None = None


class GeoSettingsUpdate(BaseModel):
    rain_multiplier: float | None = Field(default=None, gt=0, le=10.0)
    road_type_factors: dict[str, float] | None = None


class RebuildMatrixResponse(BaseModel):
    version: int
    nodes: int
    pairs: int
    elapsed_ms: float
