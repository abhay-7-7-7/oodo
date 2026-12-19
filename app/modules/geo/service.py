from datetime import date, datetime, time, timedelta
from decimal import Decimal
from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.orm import Session, selectinload

from app.core.audit import write_audit
from app.core.config import get_settings
from app.core.exceptions import ConflictError, NotFoundError, ValidationAppError
from app.core.strategies import Strategies
from app.core.time_utils import (
    business_day_bounds_utc,
    ensure_utc,
    get_business_tz,
    now_utc,
)
from app.modules.auth.models import User
from app.modules.billing.models import Invoice
from app.modules.bookings.models import Booking, BookingAllocation
from app.modules.bookings.travel import check_resource_travel, choose_primary_machine_obj
from app.modules.fleet.models import Machine, Operator
from app.modules.geo.graph import (
    BASE_SPEED_KMPH,
    DEFAULT_RAIN_MULTIPLIER,
    DEFAULT_ROAD_TYPE_FACTORS,
    canonical_pair,
    compute_edge_minutes,
    get_matrix_cache,
)
from app.modules.geo.models import GeoSetting, SpeedProfile, VillageRoad
from app.modules.geo.schemas import (
    BookingBurstRequest,
    BookingBurstResponse,
    CheckFeasibilityRequest,
    CheckFeasibilityResponse,
    DayPlanLeg,
    DayPlanResponse,
    DayPlanStop,
    FleetLocationItem,
    FleetResponse,
    FleetShuffleRequest,
    FleetShuffleResponse,
    FleetSummary,
    GeoFeature,
    GeoFeatureCollection,
    GeoLineString,
    GeoPoint,
    GeoSettingsOut,
    GeoSettingsUpdate,
    NearestMachineItem,
    NearestMachinesResponse,
    RebuildMatrixResponse,
    ResourceFeasibilityResult,
    RoadCreate,
    RoadUpdate,
    RouteLegOut,
    RouteNodeOut,
    RouteResponse,
    SpeedProfilesUpdateRequest,
    TravelMatrixResponse,
    VillageCoordinatesUpdate,
)
from app.modules.jobs.models import Job
from app.modules.master.models import Farmer, Field, Service, Village


def get_villages_geojson(db: Session) -> GeoFeatureCollection:
    villages = list(db.scalars(select(Village).order_by(Village.name.asc())).all())
    farmers_counts = dict(
        db.execute(
            select(Farmer.village_id, func.count(Farmer.id)).group_by(Farmer.village_id)
        ).all()
    )
    pending_counts = dict(
        db.execute(
            select(Field.village_id, func.count(Booking.id))
            .join(Booking, Booking.field_id == Field.id)
            .where(Booking.status == "requested")
            .group_by(Field.village_id)
        ).all()
    )
    scheduled_counts = dict(
        db.execute(
            select(Field.village_id, func.count(Booking.id))
            .join(Booking, Booking.field_id == Field.id)
            .where(Booking.status == "scheduled")
            .group_by(Field.village_id)
        ).all()
    )
    dues_totals = dict(
        db.execute(
            select(Farmer.village_id, func.coalesce(func.sum(Invoice.balance), 0))
            .join(Invoice, Invoice.farmer_id == Farmer.id)
            .where(Invoice.status.in_(["issued", "partially_paid"]), Invoice.balance > 0)
            .group_by(Farmer.village_id)
        ).all()
    )
    from app.modules.tools.models import ToolRental

    tools_out_counts = dict(
        db.execute(
            select(Farmer.village_id, func.count(ToolRental.id))
            .join(ToolRental, ToolRental.farmer_id == Farmer.id)
            .where(ToolRental.returned_at.is_(None))
            .group_by(Farmer.village_id)
        ).all()
    )
    machines_here_map: dict[UUID, list[str]] = {}
    for m in db.scalars(select(Machine).order_by(Machine.code.asc())).all():
        if m.current_village_id is not None:
            machines_here_map.setdefault(m.current_village_id, []).append(m.code)

    from app.modules.agripulse.service import get_village_rain_summary_map

    rain_map = get_village_rain_summary_map(db)

    features = [
        GeoFeature(
            geometry=GeoPoint(coordinates=[float(v.lng), float(v.lat)]),
            properties={
                "id": str(v.id),
                "name": v.name,
                "district": v.district,
                "farmers_count": int(farmers_counts.get(v.id, 0)),
                "pending_bookings": int(pending_counts.get(v.id, 0)),
                "scheduled_bookings": int(scheduled_counts.get(v.id, 0)),
                "dues_total": f"{Decimal(str(dues_totals.get(v.id, 0))):.2f}",
                "bigha_to_acre": str(v.bigha_to_acre),
                "is_depot": bool(getattr(v, "is_depot", False)),
                "tools_out": int(tools_out_counts.get(v.id, 0)),
                "machines_here": machines_here_map.get(v.id, []),
                "rain": (
                    {
                        "today_mm": rain_map[v.id]["today_mm"],
                        "cumulative_mm": rain_map[v.id]["cumulative_mm"],
                        "pct_of_threshold": rain_map[v.id]["pct_of_threshold"],
                        "status": rain_map[v.id]["status"],
                        "data_source": rain_map[v.id]["data_source"],
                    }
                    if v.id in rain_map
                    else None
                ),
            },
        )
        for v in villages
    ]
    return GeoFeatureCollection(features=features)


def get_geo_meta(db: Session):
    from app.modules.geo.schemas import GeoMetaResponse

    snap = get_matrix_cache().get_snapshot(db)
    all_nodes = list(snap.nodes.values())
    depot_node = snap.nodes.get(snap.depot_id) if snap.depot_id else None
    non_depot_count = sum(1 for n in all_nodes if not n.is_depot)
    if all_nodes:
        lats = [n.lat for n in all_nodes]
        lngs = [n.lng for n in all_nodes]
        bounds = {
            "south": round(min(lats), 6),
            "west": round(min(lngs), 6),
            "north": round(max(lats), 6),
            "east": round(max(lngs), 6),
        }
        center = {
            "lat": round((bounds["south"] + bounds["north"]) / 2.0, 6),
            "lng": round((bounds["west"] + bounds["east"]) / 2.0, 6),
        }
    else:
        bounds = {"south": 22.4, "west": 75.4, "north": 23.1, "east": 76.0}
        center = {"lat": 22.7179, "lng": 75.8333}
    depot_out = (
        {
            "id": str(depot_node.id),
            "name": depot_node.name,
            "lat": depot_node.lat,
            "lng": depot_node.lng,
        }
        if depot_node is not None
        else None
    )
    return GeoMetaResponse(
        depot=depot_out,
        village_count=non_depot_count,
        graph_version=snap.version,
        bounds=bounds,
        center=center,
        default_zoom=10,
    )


def get_matrix_table(db: Session, machine_type: str = "tractor"):
    from app.modules.geo.schemas import MatrixTableResponse

    tm = get_travel_matrix(db, machine_type=machine_type)
    names = [v.name for v in tm.villages]
    rows = []
    for idx, src in enumerate(tm.villages):
        row = {"from": src.name, "is_depot": src.is_depot}
        for jdx, dst in enumerate(tm.villages):
            row[dst.name] = tm.matrix[idx][jdx]
        rows.append(row)
    return MatrixTableResponse(
        version=tm.version,
        machine_type=machine_type,
        names=names,
        rows=rows,
    )


def get_roads_geojson(db: Session) -> GeoFeatureCollection:
    snap = get_matrix_cache().get_snapshot(db)
    roads = list(db.scalars(select(VillageRoad)).all())
    villages = {v.id: v for v in db.scalars(select(Village)).all()}

    features: list[GeoFeature] = []
    for r in roads:
        va = villages.get(r.village_a_id)
        vb = villages.get(r.village_b_id)
        if va is None or vb is None:
            continue
        cond = float(getattr(r, "condition_factor", 1.0) or 1.0)
        note = getattr(r, "note", None)
        base_mins = compute_edge_minutes(
            float(r.distance_km),
            BASE_SPEED_KMPH,
            r.road_type,
            snap.road_type_factors,
            snap.rain_multiplier,
            condition_factor=cond,
        )
        features.append(
            GeoFeature(
                geometry=GeoLineString(
                    coordinates=[
                        [float(va.lng), float(va.lat)],
                        [float(vb.lng), float(vb.lat)],
                    ]
                ),
                properties={
                    "id": str(r.id),
                    "village_a_id": str(r.village_a_id),
                    "village_b_id": str(r.village_b_id),
                    "distance_km": float(r.distance_km),
                    "road_type": r.road_type,
                    "condition_factor": cond,
                    "note": note,
                    "base_minutes": round(base_mins, 2),
                    "effective_minutes": round(base_mins, 2),
                    "is_active": r.is_active,
                },
            )
        )
    return GeoFeatureCollection(features=features)


def get_route(
    db: Session,
    from_id: UUID,
    to_id: UUID,
    machine_type: str = "tractor",
) -> RouteResponse:
    snap = get_matrix_cache().get_snapshot(db)
    if from_id not in snap.nodes or to_id not in snap.nodes:
        raise NotFoundError("Origin or destination node not found in geo graph")
    found = snap.route_between(from_id, to_id, machine_type)
    if found is None:
        raise NotFoundError("No route exists between these nodes")

    total_km, total_mins, path_ids = found
    speed = snap.speed_for(machine_type)
    path_nodes: list[RouteNodeOut] = []
    coords: list[list[float]] = []
    legs: list[RouteLegOut] = []

    for nid in path_ids:
        meta = snap.nodes[nid]
        path_nodes.append(RouteNodeOut(id=meta.id, name=meta.name, is_depot=meta.is_depot))
        coords.append([meta.lng, meta.lat])

    for i in range(len(path_ids) - 1):
        u_id, v_id = path_ids[i], path_ids[i + 1]
        um, vm = snap.nodes[u_id], snap.nodes[v_id]
        em = snap.edges.get((u_id, v_id))
        if em is not None:
            leg_km = em.distance_km
            leg_mins = em.base_minutes * (BASE_SPEED_KMPH / max(0.1, speed))
            rtype = em.road_type
        else:
            leg_km = 0.0
            leg_mins = 0.0
            rtype = "district_road"
        legs.append(
            RouteLegOut(
                from_id=u_id,
                to_id=v_id,
                from_name=um.name,
                to_name=vm.name,
                distance_km=round(leg_km, 3),
                minutes=round(leg_mins, 2),
                road_type=rtype,
                geometry=GeoLineString(coordinates=[[um.lng, um.lat], [vm.lng, vm.lat]]),
            )
        )

    if len(coords) == 1:
        coords = [coords[0], coords[0]]

    avoided = snap.avoided_edges_for(from_id, to_id, total_mins, machine_type=machine_type)
    return RouteResponse(
        from_id=from_id,
        to_id=to_id,
        machine_type=machine_type,
        path=path_nodes,
        geometry=GeoLineString(coordinates=coords),
        distance_km=round(total_km, 3),
        minutes=round(total_mins, 2),
        legs=legs,
        avoided_edges=avoided,
        version=snap.version,
    )


def get_travel_matrix(db: Session, machine_type: str = "tractor") -> TravelMatrixResponse:
    snap = get_matrix_cache().get_snapshot(db)
    ordered_nodes = sorted(
        snap.nodes.values(),
        key=lambda n: (0 if not n.is_depot else 1, n.name),
    )
    matrix: list[list[float | None]] = []
    for u in ordered_nodes:
        row: list[float | None] = []
        for v in ordered_nodes:
            mins = snap.minutes_between(u.id, v.id, machine_type)
            row.append(round(mins, 2) if mins is not None else None)
        matrix.append(row)

    return TravelMatrixResponse(
        version=snap.version,
        machine_type=machine_type,
        villages=[RouteNodeOut(id=n.id, name=n.name, is_depot=n.is_depot) for n in ordered_nodes],
        matrix=matrix,
    )


def get_bookings_geojson(
    db: Session,
    *,
    status: str | None = None,
    target_date: date | None = None,
) -> GeoFeatureCollection:
    stmt = (
        select(Booking, Field, Village, Farmer, User, Service)
        .join(Field, Booking.field_id == Field.id)
        .join(Village, Field.village_id == Village.id)
        .join(Farmer, Booking.farmer_id == Farmer.id)
        .join(User, Farmer.user_id == User.id)
        .join(Service, Booking.service_id == Service.id)
    )
    if status:
        stmt = stmt.where(Booking.status == status)
    if target_date:
        stmt = stmt.where(Booking.requested_date == target_date)

    rows = db.execute(stmt.order_by(Booking.requested_date.asc())).all()
    booking_ids = [b.id for b, *_ in rows]
    alloc_times: dict[UUID, tuple[datetime, datetime]] = {}
    if booking_ids:
        for alloc in db.scalars(
            select(BookingAllocation).where(
                BookingAllocation.booking_id.in_(booking_ids),
                BookingAllocation.status == "active",
            )
        ).all():
            alloc_times[alloc.booking_id] = (alloc.during.lower, alloc.during.upper)

    features: list[GeoFeature] = []
    for b, f, v, farmer, fuser, svc in rows:
        lat = float(f.lat) if f.lat is not None else float(v.lat)
        lng = float(f.lng) if f.lng is not None else float(v.lng)
        slot = alloc_times.get(b.id)
        features.append(
            GeoFeature(
                geometry=GeoPoint(coordinates=[lng, lat]),
                properties={
                    "booking_id": str(b.id),
                    "farmer_id": str(farmer.id),
                    "farmer_name": fuser.name,
                    "service_id": str(svc.id),
                    "service_name": svc.name,
                    "village_id": str(v.id),
                    "village_name": v.name,
                    "status": b.status,
                    "requested_date": b.requested_date.isoformat(),
                    "start": slot[0].isoformat() if slot else None,
                    "end": slot[1].isoformat() if slot else None,
                },
            )
        )
    return GeoFeatureCollection(features=features)


def get_fleet_locations(db: Session, at: datetime | None = None) -> FleetResponse:
    ref_time = ensure_utc(at) if at is not None else now_utc()
    snap = get_matrix_cache().get_snapshot(db)
    depot_node = snap.nodes.get(snap.depot_id) if snap.depot_id else None

    def _build_item(
        resource_id: UUID,
        resource_type: str,
        label: str,
        status: str,
        *,
        code: str | None = None,
        machine_type: str | None = None,
        parked_village_id: UUID | None = None,
        since: datetime | None = None,
    ) -> FleetLocationItem:
        active_now = db.scalar(
            select(BookingAllocation)
            .join(Booking, BookingAllocation.booking_id == Booking.id)
            .where(
                BookingAllocation.resource_id == resource_id,
                BookingAllocation.status == "active",
                func.lower(BookingAllocation.during) <= ref_time,
                func.upper(BookingAllocation.during) > ref_time,
                Booking.status == "in_progress",
            )
            .order_by(func.lower(BookingAllocation.during).asc())
            .limit(1)
        )
        next_alloc = db.scalar(
            select(BookingAllocation)
            .where(
                BookingAllocation.resource_id == resource_id,
                BookingAllocation.status == "active",
                func.lower(BookingAllocation.during) > ref_time,
            )
            .order_by(func.lower(BookingAllocation.during).asc())
            .limit(1)
        )

        cur_node = None
        if active_now is not None and active_now.village_id is not None:
            cur_node = snap.nodes.get(active_now.village_id)
        if cur_node is None and parked_village_id is not None:
            cur_node = snap.nodes.get(parked_village_id)
        if cur_node is None:
            cur_node = depot_node

        current_job_info = None
        if active_now is not None:
            cm = snap.nodes.get(active_now.village_id) if active_now.village_id else None
            current_job_info = {
                "booking_id": str(active_now.booking_id),
                "village_id": str(active_now.village_id) if active_now.village_id else None,
                "village_name": cm.name if cm else None,
                "start": active_now.during.lower.isoformat(),
                "end": active_now.during.upper.isoformat(),
            }

        next_job_info = None
        if next_alloc is not None:
            nm = snap.nodes.get(next_alloc.village_id) if next_alloc.village_id else None
            next_job_info = {
                "booking_id": str(next_alloc.booking_id),
                "village_id": str(next_alloc.village_id) if next_alloc.village_id else None,
                "village_name": nm.name if nm else None,
                "start": next_alloc.during.lower.isoformat(),
                "end": next_alloc.during.upper.isoformat(),
            }

        if status == "broken":
            location_kind = "broken"
        elif status == "in_service":
            location_kind = "in_service"
        elif active_now is not None:
            location_kind = "on_job"
        elif cur_node is not None and cur_node.is_depot:
            location_kind = "in_inventory"
        else:
            location_kind = "deployed"

        vid = cur_node.id if cur_node else None
        vname = cur_node.name if cur_node else None

        return FleetLocationItem(
            resource_type=resource_type,  # type: ignore[arg-type]
            resource_id=resource_id,
            label=label,
            code=code or label,
            type=machine_type or resource_type,
            machine_type=machine_type,
            status=status,
            location_kind=location_kind,  # type: ignore[arg-type]
            village_id=vid,
            village_name=vname,
            current_village_id=vid,
            current_village_name=vname,
            since=since,
            current_job=current_job_info,
            next_job=next_job_info,
            geometry=GeoPoint(coordinates=[cur_node.lng, cur_node.lat]) if cur_node else None,
        )

    items: list[FleetLocationItem] = []
    by_village: dict[str, int] = {}
    by_type: dict[str, int] = {}
    by_location_kind: dict[str, int] = {
        "in_inventory": 0,
        "deployed": 0,
        "on_job": 0,
        "broken": 0,
        "in_service": 0,
    }

    machines = list(db.scalars(select(Machine).order_by(Machine.code.asc())).all())
    for m in machines:
        item = _build_item(
            m.id,
            "machine",
            m.code,
            m.status,
            code=m.code,
            machine_type=m.type,
            parked_village_id=m.current_village_id,
            since=m.location_updated_at or m.updated_at,
        )
        items.append(item)
        vkey = item.village_name or "Unknown"
        by_village[vkey] = by_village.get(vkey, 0) + 1
        by_type[m.type] = by_type.get(m.type, 0) + 1
        by_location_kind[item.location_kind] = by_location_kind.get(item.location_kind, 0) + 1

    op_rows = list(
        db.execute(
            select(Operator, User).join(User, Operator.user_id == User.id).order_by(User.name.asc())
        ).all()
    )
    for op, u in op_rows:
        status = "active" if op.is_active else "inactive"
        items.append(
            _build_item(
                op.id,
                "operator",
                u.name,
                status,
                parked_village_id=op.home_village_id,
                since=op.updated_at,
            )
        )

    return FleetResponse(
        items=items,
        summary=FleetSummary(
            total_machines=len(machines),
            total_operators=len(op_rows),
            by_village=by_village,
            by_type=by_type,
            by_location_kind=by_location_kind,
        ),
    )


def get_nearest_machines(
    db: Session,
    *,
    village_id: UUID,
    service_id: UUID,
    start: datetime,
    strategies: Strategies,
) -> NearestMachinesResponse:
    if db.get(Village, village_id) is None:
        raise NotFoundError("Village not found")
    service = db.scalar(
        select(Service).options(selectinload(Service.requirements)).where(Service.id == service_id)
    )
    if service is None:
        raise NotFoundError("Service not found")
    start_utc = ensure_utc(start)
    end_utc = start_utc + timedelta(minutes=60)
    snap = get_matrix_cache().get_snapshot(db)

    req_types = {r.machine_type for r in service.requirements}
    stmt = select(Machine).order_by(Machine.code.asc())
    if req_types:
        stmt = stmt.where(Machine.type.in_(req_types))
    machines = list(db.scalars(stmt).all())

    rows: list[NearestMachineItem] = []
    for m in machines:
        cur_meta = snap.nodes.get(m.current_village_id) if m.current_village_id else None
        if m.status != "available":
            rows.append(
                NearestMachineItem(
                    machine_id=m.id,
                    code=m.code,
                    type=m.type,
                    status=m.status,
                    current_village_id=m.current_village_id,
                    current_village_name=cur_meta.name if cur_meta else None,
                    origin_village_id=m.current_village_id,
                    origin_village_name=cur_meta.name if cur_meta else None,
                    travel_minutes=0.0,
                    feasible=False,
                    reason=f"Machine status is '{m.status}'",
                    earliest_feasible_start=None,
                    is_nearest=False,
                )
            )
            continue
        chk = check_resource_travel(
            db,
            resource_id=m.id,
            resource_type="machine",
            resource_label=m.code,
            speed_machine_type=m.type,
            target_village_id=village_id,
            start_utc=start_utc,
            end_utc=end_utc,
            strategies=strategies,
        )
        orig_meta = snap.nodes.get(chk.previous_village_id) if chk.previous_village_id else None
        rows.append(
            NearestMachineItem(
                machine_id=m.id,
                code=m.code,
                type=m.type,
                status=m.status,
                current_village_id=m.current_village_id,
                current_village_name=cur_meta.name if cur_meta else None,
                origin_village_id=chk.previous_village_id,
                origin_village_name=orig_meta.name if orig_meta else None,
                travel_minutes=round(chk.travel_minutes_from_previous, 2),
                feasible=chk.feasible,
                reason=chk.reason,
                earliest_feasible_start=chk.earliest_feasible_start,
                is_nearest=False,
            )
        )

    rows.sort(key=lambda r: (0 if r.feasible else 1, r.travel_minutes, r.code))
    for r in rows:
        if r.feasible:
            r.is_nearest = True
            break

    return NearestMachinesResponse(
        village_id=village_id,
        service_id=service_id,
        start=start_utc,
        end=end_utc,
        items=rows,
    )


def shuffle_fleet(
    db: Session,
    payload: FleetShuffleRequest,
    actor: User,
) -> FleetShuffleResponse:
    from scripts.seed_fleet_positions import seed_fleet_positions

    from app.core.exceptions import ForbiddenError

    if not get_settings().demo_tools:
        raise ForbiddenError("Demo tools are disabled", code="DEMO_TOOLS_DISABLED")

    seed_val = payload.seed if payload.seed is not None else int(now_utc().timestamp()) % 100000
    summary = seed_fleet_positions(db, seed=seed_val, seed_tool_rentals=False, preserve_broken=True)
    write_audit(
        db,
        actor_id=actor.id,
        entity="fleet",
        entity_id="all",
        action="demo_shuffled",
        after={"seed": seed_val, **summary},
    )
    db.commit()
    return FleetShuffleResponse(
        seed=seed_val,
        machines_updated=summary["machines_updated"],
        operators_updated=summary["operators_updated"],
        fleet=get_fleet_locations(db),
    )


def demo_booking_burst(
    db: Session,
    payload: BookingBurstRequest,
    actor: User,
    strategies: Strategies,
) -> BookingBurstResponse:
    import random

    from app.core.exceptions import ForbiddenError
    from app.core.time_utils import today_business
    from app.modules.bookings.schemas import BookingCreate
    from app.modules.bookings.service import create_booking_internal

    if not get_settings().demo_tools:
        raise ForbiddenError("Demo tools are disabled", code="DEMO_TOOLS_DISABLED")

    farmers = list(db.scalars(select(Farmer).order_by(Farmer.created_at.asc())).all())
    if not farmers:
        raise ValidationAppError("No farmers exist in database; seed demo data first")
    if payload.service_id is not None:
        svc = db.get(Service, payload.service_id)
        if svc is None:
            raise NotFoundError("Service not found")
        services = [svc]
    else:
        services = list(
            db.scalars(
                select(Service).where(Service.active.is_(True), Service.code != "small_tools")
            ).all()
        )
        if not services:
            raise ValidationAppError("No active machinery services available")

    fields_by_farmer: dict[UUID, list[Field]] = {}
    for f in db.scalars(select(Field)).all():
        fields_by_farmer.setdefault(f.farmer_id, []).append(f)
    eligible_farmers = [fr for fr in farmers if fields_by_farmer.get(fr.id)]
    if not eligible_farmers:
        raise ValidationAppError("No farmers with fields found")

    rng = random.Random(int(now_utc().timestamp() * 1000) % 1_000_000)
    today = today_business()
    created_ids: list[UUID] = []
    for i in range(payload.n):
        farmer = eligible_farmers[i % len(eligible_farmers)]
        field = rng.choice(fields_by_farmer[farmer.id])
        svc = services[0] if len(services) == 1 else rng.choice(services)
        req_date = today + timedelta(days=rng.randint(0, 4))
        b = create_booking_internal(
            db,
            BookingCreate(
                farmer_id=farmer.id,
                field_id=field.id,
                service_id=svc.id,
                group_id=farmer.group_id,
                source="demo_burst",
                requested_date=req_date,
                notes=f"Demo burst booking #{i + 1}",
            ),
            actor=actor,
            strategies=strategies,
            commit=False,
        )
        created_ids.append(b.id)
    db.commit()
    return BookingBurstResponse(created=len(created_ids), booking_ids=created_ids)


def get_day_plan(db: Session, target_date: date, resource_id: UUID) -> DayPlanResponse:
    snap = get_matrix_cache().get_snapshot(db)
    settings = get_settings()

    machine = db.get(Machine, resource_id)
    operator = None if machine else db.get(Operator, resource_id)
    if machine is None and operator is None:
        raise NotFoundError("Machine or operator not found")

    if machine is not None:
        resource_type = "machine"
        resource_label = machine.code
        speed_type = machine.type
        shift_start = time(settings.business_day_start_hour, 0)
        initial_origin_id = machine.current_village_id or snap.depot_id
    else:
        op_user = db.get(User, operator.user_id)
        resource_type = "operator"
        resource_label = op_user.name if op_user else str(operator.id)
        speed_type = "tractor"
        shift_start = operator.shift_start
        initial_origin_id = operator.home_village_id or snap.depot_id

    day_start_utc, day_end_utc = business_day_bounds_utc(target_date)
    allocs = list(
        db.scalars(
            select(BookingAllocation)
            .where(
                BookingAllocation.resource_id == resource_id,
                BookingAllocation.status == "active",
                func.upper(BookingAllocation.during) > day_start_utc,
                func.lower(BookingAllocation.during) < day_end_utc,
            )
            .order_by(func.lower(BookingAllocation.during).asc())
        ).all()
    )

    stops: list[DayPlanStop] = []
    legs: list[DayPlanLeg] = []
    total_travel = 0.0
    total_idle = 0.0
    has_infeasible = False

    prev_node_id = initial_origin_id
    prev_end_utc = datetime.combine(target_date, shift_start, tzinfo=get_business_tz()).astimezone(
        day_start_utc.tzinfo
    )

    for a in allocs:
        booking = db.get(Booking, a.booking_id)
        job = db.scalar(select(Job).where(Job.booking_id == a.booking_id))
        svc = db.get(Service, booking.service_id) if booking else None
        vid = a.village_id
        vmeta = snap.nodes.get(vid) if vid else None

        stops.append(
            DayPlanStop(
                booking_id=a.booking_id,
                job_id=job.id if job else None,
                village_id=vid,
                village_name=vmeta.name if vmeta else None,
                service_name=svc.name if svc else None,
                start=a.during.lower,
                end=a.during.upper,
            )
        )

        # Resolve speed type per operator leg from primary machine when available
        leg_speed_type = speed_type
        if resource_type == "operator" and job and job.primary_machine_id:
            pm = db.get(Machine, job.primary_machine_id)
            if pm:
                leg_speed_type = pm.type

        avoided_leg: list[dict] = []
        if prev_node_id is not None and vid is not None:
            route = snap.route_between(prev_node_id, vid, leg_speed_type)
            if route is not None:
                dkm, tmins, path_ids = route
                avoided_leg = snap.avoided_edges_for(
                    prev_node_id, vid, tmins, machine_type=leg_speed_type
                )
                coords = [[snap.nodes[nid].lng, snap.nodes[nid].lat] for nid in path_ids]
                if len(coords) == 1:
                    coords = [coords[0], coords[0]]
                geom = GeoLineString(coordinates=coords)
            else:
                dkm, tmins, geom = 0.0, 0.0, None
        else:
            dkm, tmins, geom = 0.0, 0.0, None

        avail = (a.during.lower - prev_end_utc).total_seconds() / 60.0
        infeasible = avail + 1e-6 < tmins
        if infeasible:
            has_infeasible = True
        idle = max(0.0, avail - tmins)
        total_travel += tmins
        total_idle += idle

        from_meta = snap.nodes.get(prev_node_id) if prev_node_id else None
        legs.append(
            DayPlanLeg(
                from_id=prev_node_id,
                to_id=vid,
                from_name=from_meta.name if from_meta else None,
                to_name=vmeta.name if vmeta else None,
                depart_at=prev_end_utc,
                arrive_by=a.during.lower,
                distance_km=round(dkm, 3),
                travel_minutes=round(tmins, 2),
                available_minutes=round(avail, 2),
                idle_minutes=round(idle, 2),
                infeasible=infeasible,
                avoided_edges=avoided_leg,
                geometry=geom,
            )
        )
        prev_node_id = vid
        prev_end_utc = a.during.upper

    return DayPlanResponse(
        date=target_date,
        resource_id=resource_id,
        resource_type=resource_type,
        resource_label=resource_label,
        stops=stops,
        legs=legs,
        total_travel_minutes=round(total_travel, 2),
        total_idle_minutes=round(total_idle, 2),
        has_infeasible_leg=has_infeasible,
    )


def check_feasibility_dry_run(
    db: Session,
    payload: CheckFeasibilityRequest,
    strategies: Strategies,
) -> CheckFeasibilityResponse:
    exclude_booking_id: UUID | None = None
    if payload.booking_id is not None:
        booking = db.get(Booking, payload.booking_id)
        if booking is None:
            raise NotFoundError("Booking not found")
        field = db.get(Field, booking.field_id)
        if field is None:
            raise NotFoundError("Booking field not found")
        target_village_id = field.village_id
        service = db.scalar(
            select(Service)
            .options(selectinload(Service.requirements))
            .where(Service.id == booking.service_id)
        )
        duration_minutes = booking.est_duration_minutes
        exclude_booking_id = booking.id if booking.status == "scheduled" else None
    else:
        if payload.village_id is None or payload.service_id is None:
            raise ValidationAppError("Provide either booking_id or both village_id and service_id")
        target_village_id = payload.village_id
        service = db.scalar(
            select(Service)
            .options(selectinload(Service.requirements))
            .where(Service.id == payload.service_id)
        )
        if service is None:
            raise NotFoundError("Service not found")
        duration_minutes = 60

    start_utc = ensure_utc(payload.start)
    end_utc = (
        ensure_utc(payload.end)
        if payload.end is not None
        else start_utc + timedelta(minutes=duration_minutes)
    )
    if end_utc <= start_utc:
        raise ValidationAppError("end must be after start")

    # Resolve machines/operators to evaluate
    machines: list[Machine] = []
    operators: list[Operator] = []
    if payload.resource_ids:
        machines = list(
            db.scalars(select(Machine).where(Machine.id.in_(payload.resource_ids))).all()
        )
        operators = list(
            db.scalars(select(Operator).where(Operator.id.in_(payload.resource_ids))).all()
        )
    else:
        req_types = {r.machine_type for r in service.requirements} if service else set()
        if req_types:
            machines = list(
                db.scalars(
                    select(Machine).where(
                        Machine.type.in_(req_types), Machine.status == "available"
                    )
                ).all()
            )
        if service and service.needs_operator:
            operators = list(db.scalars(select(Operator).where(Operator.is_active.is_(True))).all())

    primary = choose_primary_machine_obj(machines)
    op_speed_type = primary.type if primary else "tractor"
    results: list[ResourceFeasibilityResult] = []

    for m in machines:
        chk = check_resource_travel(
            db,
            resource_id=m.id,
            resource_type="machine",
            resource_label=m.code,
            speed_machine_type=m.type,
            target_village_id=target_village_id,
            start_utc=start_utc,
            end_utc=end_utc,
            strategies=strategies,
            exclude_booking_id=exclude_booking_id,
        )
        results.append(
            ResourceFeasibilityResult(
                resource_id=m.id,
                resource_type="machine",
                resource_label=m.code,
                feasible=chk.feasible,
                direction=chk.direction,
                reason=chk.reason,
                travel_minutes_from_previous=chk.travel_minutes_from_previous,
                available_minutes_from_previous=chk.available_minutes_from_previous,
                travel_minutes_to_next=chk.travel_minutes_to_next,
                available_minutes_to_next=chk.available_minutes_to_next,
                earliest_feasible_start=chk.earliest_feasible_start,
            )
        )

    for op in operators:
        op_user = db.get(User, op.user_id)
        chk = check_resource_travel(
            db,
            resource_id=op.id,
            resource_type="operator",
            resource_label=op_user.name if op_user else str(op.id),
            speed_machine_type=op_speed_type,
            target_village_id=target_village_id,
            start_utc=start_utc,
            end_utc=end_utc,
            strategies=strategies,
            shift_start=op.shift_start,
            exclude_booking_id=exclude_booking_id,
        )
        results.append(
            ResourceFeasibilityResult(
                resource_id=op.id,
                resource_type="operator",
                resource_label=op_user.name if op_user else str(op.id),
                feasible=chk.feasible,
                direction=chk.direction,
                reason=chk.reason,
                travel_minutes_from_previous=chk.travel_minutes_from_previous,
                available_minutes_from_previous=chk.available_minutes_from_previous,
                travel_minutes_to_next=chk.travel_minutes_to_next,
                available_minutes_to_next=chk.available_minutes_to_next,
                earliest_feasible_start=chk.earliest_feasible_start,
            )
        )

    return CheckFeasibilityResponse(
        feasible=all(r.feasible for r in results) if results else False,
        target_village_id=target_village_id,
        start=start_utc,
        end=end_utc,
        results=results,
    )


# --- Admin operations (invalidate & rebuild matrix on any change) ---
def update_village_coordinates(
    db: Session,
    village_id: UUID,
    payload: VillageCoordinatesUpdate,
    actor: User,
) -> Village:
    village = db.get(Village, village_id)
    if village is None:
        raise NotFoundError("Village not found")
    before = {"lat": str(village.lat), "lng": str(village.lng)}
    village.lat = payload.lat
    village.lng = payload.lng
    write_audit(
        db,
        actor_id=actor.id,
        entity="village",
        entity_id=village.id,
        action="coordinates_updated",
        before=before,
        after={"lat": str(payload.lat), "lng": str(payload.lng)},
    )
    get_matrix_cache().invalidate()
    get_matrix_cache().rebuild(db, commit=False)
    db.commit()
    db.refresh(village)
    return village


def list_roads_admin(db: Session) -> list[VillageRoad]:
    return list(db.scalars(select(VillageRoad).order_by(VillageRoad.created_at.asc())).all())


def create_road(db: Session, payload: RoadCreate, actor: User) -> VillageRoad:
    if payload.village_a_id == payload.village_b_id:
        raise ValidationAppError("Road endpoints must be two distinct villages")
    if (
        db.get(Village, payload.village_a_id) is None
        or db.get(Village, payload.village_b_id) is None
    ):
        raise NotFoundError("One or both villages not found")
    a_id, b_id = canonical_pair(payload.village_a_id, payload.village_b_id)
    existing = db.scalar(
        select(VillageRoad).where(
            VillageRoad.village_a_id == a_id,
            VillageRoad.village_b_id == b_id,
        )
    )
    if existing is not None:
        raise ConflictError("A road between these two villages already exists")
    road = VillageRoad(
        village_a_id=a_id,
        village_b_id=b_id,
        distance_km=payload.distance_km,
        road_type=payload.road_type,
        condition_factor=payload.condition_factor,
        note=payload.note,
        is_active=payload.is_active,
    )
    db.add(road)
    db.flush()
    write_audit(
        db,
        actor_id=actor.id,
        entity="village_road",
        entity_id=road.id,
        action="created",
        after=payload.model_dump(),
    )
    get_matrix_cache().invalidate()
    get_matrix_cache().rebuild(db, commit=False)
    db.commit()
    db.refresh(road)
    return road


def update_road(db: Session, road_id: UUID, payload: RoadUpdate, actor: User) -> VillageRoad:
    road = db.get(VillageRoad, road_id)
    if road is None:
        raise NotFoundError("Road not found")
    data = payload.model_dump(exclude_unset=True)
    before = {k: getattr(road, k) for k in data}
    for k, v in data.items():
        setattr(road, k, v)
    write_audit(
        db,
        actor_id=actor.id,
        entity="village_road",
        entity_id=road.id,
        action="updated",
        before=before,
        after=data,
    )
    get_matrix_cache().invalidate()
    get_matrix_cache().rebuild(db, commit=False)
    db.commit()
    db.refresh(road)
    return road


def delete_road(db: Session, road_id: UUID, actor: User) -> None:
    road = db.get(VillageRoad, road_id)
    if road is None:
        raise NotFoundError("Road not found")
    write_audit(
        db,
        actor_id=actor.id,
        entity="village_road",
        entity_id=road.id,
        action="deleted",
        before={"village_a_id": road.village_a_id, "village_b_id": road.village_b_id},
    )
    db.delete(road)
    db.flush()
    get_matrix_cache().invalidate()
    get_matrix_cache().rebuild(db, commit=False)
    db.commit()


def list_speed_profiles(db: Session) -> list[SpeedProfile]:
    return list(db.scalars(select(SpeedProfile).order_by(SpeedProfile.machine_type.asc())).all())


def update_speed_profiles(
    db: Session,
    payload: SpeedProfilesUpdateRequest,
    actor: User,
) -> list[SpeedProfile]:
    for item in payload.profiles:
        existing = db.get(SpeedProfile, item.machine_type)
        if existing is not None:
            existing.speed_kmph = item.speed_kmph
            if item.notes is not None:
                existing.notes = item.notes
        else:
            db.add(
                SpeedProfile(
                    machine_type=item.machine_type,
                    speed_kmph=item.speed_kmph,
                    notes=item.notes,
                )
            )
    write_audit(
        db,
        actor_id=actor.id,
        entity="speed_profile",
        entity_id="bulk",
        action="updated",
        after={"profiles": [p.model_dump() for p in payload.profiles]},
    )
    db.flush()
    get_matrix_cache().invalidate()
    get_matrix_cache().rebuild(db, commit=False)
    db.commit()
    return list_speed_profiles(db)


def get_geo_settings(db: Session) -> GeoSettingsOut:
    rain = DEFAULT_RAIN_MULTIPLIER
    factors = dict(DEFAULT_ROAD_TYPE_FACTORS)
    for row in db.scalars(select(GeoSetting)).all():
        if row.key == "rain_multiplier":
            rain = (
                float(row.value["multiplier"]) if isinstance(row.value, dict) else float(row.value)
            )
        elif row.key == "road_type_factors" and isinstance(row.value, dict):
            for k, v in row.value.items():
                factors[str(k)] = float(v)
    return GeoSettingsOut(rain_multiplier=rain, road_type_factors=factors)


def update_geo_settings(db: Session, payload: GeoSettingsUpdate, actor: User) -> GeoSettingsOut:
    if payload.rain_multiplier is not None:
        row = db.get(GeoSetting, "rain_multiplier")
        if row is not None:
            row.value = float(payload.rain_multiplier)
        else:
            db.add(GeoSetting(key="rain_multiplier", value=float(payload.rain_multiplier)))
    if payload.road_type_factors is not None:
        row = db.get(GeoSetting, "road_type_factors")
        merged = dict(DEFAULT_ROAD_TYPE_FACTORS)
        if row is not None and isinstance(row.value, dict):
            merged.update({str(k): float(v) for k, v in row.value.items()})
        merged.update({str(k): float(v) for k, v in payload.road_type_factors.items()})
        if row is not None:
            row.value = merged
        else:
            db.add(GeoSetting(key="road_type_factors", value=merged))

    write_audit(
        db,
        actor_id=actor.id,
        entity="geo_settings",
        entity_id="global",
        action="updated",
        after=payload.model_dump(exclude_unset=True),
    )
    db.flush()
    get_matrix_cache().invalidate()
    snap, elapsed_ms = get_matrix_cache().rebuild(db, commit=False)
    db.commit()
    out = get_geo_settings(db)
    out.elapsed_ms = elapsed_ms
    out.graph_version = snap.version
    return out


def rebuild_matrix(db: Session) -> RebuildMatrixResponse:
    snap, elapsed_ms = get_matrix_cache().rebuild(db, commit=True)
    return RebuildMatrixResponse(
        version=snap.version,
        nodes=len(snap.nodes),
        pairs=len(snap.entries),
        elapsed_ms=elapsed_ms,
    )
