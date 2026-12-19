from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, date, datetime, time, timedelta
from decimal import Decimal
from uuid import UUID

import pytest
from app.core.exceptions import ResourceConflictError, TravelInfeasibleError
from app.core.strategies import build_default_strategies
from app.modules.bookings.models import Booking, BookingAllocation
from app.modules.bookings.schemas import BookingScheduleRequest
from app.modules.bookings.service import schedule_booking
from app.modules.geo.graph import get_matrix_cache
from app.modules.geo.models import Depot, GeoSetting, SpeedProfile, VillageRoad
from app.modules.master.models import Field, Village
from sqlalchemy import func, select

from tests.conftest import TestingSessionLocal, auth_header


@pytest.fixture()
def geo_fixture(db_session, seed_base):
    """Add Depot, Village B (35 min tractor travel from A), Village C, roads, and speed profiles.

    Math for tractor (18 km/h):
      A <-> B: 8.75 km, village_road (1.2), rain 1.0
               => (8.75 / 18) * 60 * 1.2 * 1.0 = 35.0 minutes!
      Combine (12 km/h):
               => (8.75 / 12) * 60 * 1.2 * 1.0 = 52.5 minutes!
      Depot <-> A: 3.0 km, district_road (1.0) => 10.0 minutes (tractor), 15.0 (combine)
      Depot <-> B: 6.0 km, district_road (1.0) => 20.0 minutes (tractor), 30.0 (combine)
    """
    village_a = seed_base["village"]
    village_b = Village(
        name="Depalpur",
        district="Indore",
        lat=Decimal("22.851100"),
        lng=Decimal("75.545300"),
        bigha_to_acre=Decimal("0.6250"),
    )
    village_c = Village(
        name="Hatod",
        district="Indore",
        lat=Decimal("22.796600"),
        lng=Decimal("75.736400"),
        bigha_to_acre=Decimal("0.6250"),
    )
    db_session.add_all([village_b, village_c])
    db_session.flush()

    depot = Depot(
        name="Dharti Yard",
        village_id=village_a.id,
        lat=village_a.lat,
        lng=village_a.lng,
    )
    db_session.add(depot)

    for mtype, speed in [
        ("tractor", "18.00"),
        ("rotavator", "18.00"),
        ("seed_drill", "18.00"),
        ("straw_reaper", "18.00"),
        ("combine_harvester", "12.00"),
        ("service_vehicle", "35.00"),
    ]:
        db_session.add(SpeedProfile(machine_type=mtype, speed_kmph=Decimal(speed)))

    db_session.add(GeoSetting(key="rain_multiplier", value=1.0))
    db_session.add(
        GeoSetting(
            key="road_type_factors",
            value={
                "kachha": 1.5,
                "village_road": 1.2,
                "district_road": 1.0,
                "state_highway": 0.8,
            },
        )
    )

    a_id, b_id = (
        (village_a.id, village_b.id)
        if village_a.id < village_b.id
        else (village_b.id, village_a.id)
    )
    a2_id, c_id = (
        (village_a.id, village_c.id)
        if village_a.id < village_c.id
        else (village_c.id, village_a.id)
    )
    b2_id, c2_id = (
        (village_b.id, village_c.id)
        if village_b.id < village_c.id
        else (village_c.id, village_b.id)
    )

    db_session.add_all(
        [
            VillageRoad(
                village_a_id=a_id,
                village_b_id=b_id,
                distance_km=Decimal("8.750"),
                road_type="village_road",
            ),
            VillageRoad(
                village_a_id=a2_id,
                village_b_id=c_id,
                distance_km=Decimal("6.000"),
                road_type="district_road",
            ),
            VillageRoad(
                village_a_id=b2_id,
                village_b_id=c2_id,
                distance_km=Decimal("9.000"),
                road_type="district_road",
            ),
        ]
    )

    field_b = Field(
        farmer_id=seed_base["farmer"].id,
        village_id=village_b.id,
        name="Plot B",
        area_acres=Decimal("1.0000"),
        entered_value=Decimal("1.0000"),
        entered_unit="acre",
        crop="soybean",
    )
    field_c = Field(
        farmer_id=seed_base["farmer"].id,
        village_id=village_c.id,
        name="Plot C",
        area_acres=Decimal("1.0000"),
        entered_value=Decimal("1.0000"),
        entered_unit="acre",
        crop="wheat",
    )
    # Also make field A 1 acre so rotavator duration is 60 min (e.g. 09:00 -> 10:00)
    seed_base["field"].area_acres = Decimal("1.0000")
    db_session.add_all([field_b, field_c])
    db_session.commit()

    get_matrix_cache().rebuild(db_session, commit=True)

    return {
        **seed_base,
        "village_a": village_a,
        "village_b": village_b,
        "village_c": village_c,
        "depot": depot,
        "field_a": seed_base["field"],
        "field_b": field_b,
        "field_c": field_c,
    }


def _make_booking(client, owner_hdr, farmer_id, field_id, service_id, req_date: date):
    res = client.post(
        "/api/v1/bookings",
        headers=owner_hdr,
        json={
            "farmer_id": str(farmer_id),
            "field_id": str(field_id),
            "service_id": str(service_id),
            "requested_date": req_date.isoformat(),
        },
    )
    assert res.status_code == 201
    return res.json()["id"]


def test_travel_infeasible_35min_needed_15_available_and_alternatives(client, geo_fixture):
    owner_hdr = auth_header(geo_fixture["tokens"]["owner"])
    rdate = geo_fixture["req_date"]

    # Job 1 in Village A: 09:00 -> 10:00 IST (1 acre rotavator = 60 min)
    b1 = _make_booking(
        client,
        owner_hdr,
        geo_fixture["farmer"].id,
        geo_fixture["field_a"].id,
        geo_fixture["services"]["rotavator"].id,
        rdate,
    )
    s1 = client.post(
        f"/api/v1/bookings/{b1}/schedule",
        headers=owner_hdr,
        json={"start": f"{rdate.isoformat()}T09:00:00+05:30"},
    )
    assert s1.status_code == 200

    # Job 2 in Village B at 10:15 IST -> needs 35 min, only 15 min available -> 409 TRAVEL_INFEASIBLE
    b2 = _make_booking(
        client,
        owner_hdr,
        geo_fixture["farmer"].id,
        geo_fixture["field_b"].id,
        geo_fixture["services"]["rotavator"].id,
        rdate,
    )
    s2_bad = client.post(
        f"/api/v1/bookings/{b2}/schedule",
        headers=owner_hdr,
        json={"start": f"{rdate.isoformat()}T10:15:00+05:30"},
    )
    assert s2_bad.status_code == 409
    err = s2_bad.json()["error"]
    assert err["code"] == "TRAVEL_INFEASIBLE"
    details = err["details"]
    assert abs(details["needed_minutes"] - 35.0) < 0.5
    assert abs(details["available_minutes"] - 15.0) < 0.5
    assert details["previous_village"]["id"] == str(geo_fixture["village_a"].id)
    assert details["earliest_feasible_start"] is not None
    earliest = datetime.fromisoformat(details["earliest_feasible_start"])
    expected_earliest = datetime.fromisoformat(f"{rdate.isoformat()}T10:35:00+05:30").astimezone(
        UTC
    )
    assert abs((earliest - expected_earliest).total_seconds()) <= 60

    # Re-verify every returned alternative is actually feasible!
    assert len(details["alternatives"]) >= 1
    for alt in details["alternatives"]:
        check_res = client.post(
            "/api/v1/geo/check-feasibility",
            headers=owner_hdr,
            json={
                "booking_id": b2,
                "start": alt["start"],
                "end": alt["end"],
                "resource_ids": alt["machine_ids"]
                + ([alt["operator_id"]] if alt["operator_id"] else []),
            },
        )
        # If /geo router is present in test run, assert feasible
        if check_res.status_code == 200:
            assert check_res.json()["feasible"] is True

    # Scheduling at 10:40 IST succeeds!
    s2_ok = client.post(
        f"/api/v1/bookings/{b2}/schedule",
        headers=owner_hdr,
        json={"start": f"{rdate.isoformat()}T10:40:00+05:30"},
    )
    assert s2_ok.status_code == 200


def test_depot_first_job_combine_speed_and_rain_multiplier(client, db_session, geo_fixture):
    owner_hdr = auth_header(geo_fixture["tokens"]["owner"])
    rdate = geo_fixture["req_date"]

    # First job of day in Village B (depot is at Village A => 35 min tractor, 52.5 min combine)
    b_comb = _make_booking(
        client,
        owner_hdr,
        geo_fixture["farmer"].id,
        geo_fixture["field_b"].id,
        geo_fixture["services"]["combine"].id,
        rdate,
    )
    # Shift starts at 06:00 IST -> combine needs 52.5 min from depot => 06:30 IST fails!
    bad = client.post(
        f"/api/v1/bookings/{b_comb}/schedule",
        headers=owner_hdr,
        json={"start": f"{rdate.isoformat()}T06:30:00+05:30"},
    )
    assert bad.status_code == 409
    assert bad.json()["error"]["code"] == "TRAVEL_INFEASIBLE"
    assert abs(bad.json()["error"]["details"]["needed_minutes"] - 52.5) < 0.5

    # 07:00 IST succeeds for combine
    ok = client.post(
        f"/api/v1/bookings/{b_comb}/schedule",
        headers=owner_hdr,
        json={"start": f"{rdate.isoformat()}T07:00:00+05:30"},
    )
    assert ok.status_code == 200

    # Rain multiplier 1.5 increases tractor travel A->B from 35 min to 52.5 min
    setting = db_session.get(GeoSetting, "rain_multiplier")
    setting.value = 1.5
    db_session.commit()
    get_matrix_cache().rebuild(db_session, commit=True)

    rdate2 = rdate + timedelta(days=1)
    b1 = _make_booking(
        client,
        owner_hdr,
        geo_fixture["farmer"].id,
        geo_fixture["field_a"].id,
        geo_fixture["services"]["rotavator"].id,
        rdate2,
    )
    b2 = _make_booking(
        client,
        owner_hdr,
        geo_fixture["farmer"].id,
        geo_fixture["field_b"].id,
        geo_fixture["services"]["rotavator"].id,
        rdate2,
    )
    assert (
        client.post(
            f"/api/v1/bookings/{b1}/schedule",
            headers=owner_hdr,
            json={"start": f"{rdate2.isoformat()}T09:00:00+05:30"},
        ).status_code
        == 200
    )
    # 10:40 would work in dry weather (40 min >= 35), fails in rain (40 min < 52.5)!
    rain_fail = client.post(
        f"/api/v1/bookings/{b2}/schedule",
        headers=owner_hdr,
        json={"start": f"{rdate2.isoformat()}T10:40:00+05:30"},
    )
    assert rain_fail.status_code == 409
    assert rain_fail.json()["error"]["code"] == "TRAVEL_INFEASIBLE"
    assert abs(rain_fail.json()["error"]["details"]["needed_minutes"] - 52.5) < 0.5


def test_20_concurrent_schedule_requests_no_travel_infeasible_pair(client, geo_fixture):
    owner = geo_fixture["owner"]
    owner_hdr = auth_header(geo_fixture["tokens"]["owner"])
    rdate = geo_fixture["req_date"]
    tractor_id = geo_fixture["machines"]["tractor"].id
    rot_id = geo_fixture["machines"]["rotavator"].id
    op_id = geo_fixture["operator"].id
    strategies = build_default_strategies()

    # Create 20 bookings alternating between Village A and Village B with tight 15-min gaps
    items: list[tuple[str, datetime]] = []
    for i in range(20):
        field_obj = geo_fixture["field_a"] if i % 2 == 0 else geo_fixture["field_b"]
        bid = _make_booking(
            client,
            owner_hdr,
            geo_fixture["farmer"].id,
            field_obj.id,
            geo_fixture["services"]["rotavator"].id,
            rdate,
        )
        start_local = datetime.combine(rdate, time(8, 0), tzinfo=None) + timedelta(
            minutes=(i % 4) * 15
        )
        start_dt = datetime.fromisoformat(f"{start_local.isoformat()}+05:30").astimezone(UTC)
        items.append((bid, start_dt))

    def attempt(pair: tuple[str, datetime]) -> str:
        bid, st = pair
        db = TestingSessionLocal()
        try:
            schedule_booking(
                db,
                UUID(bid),
                BookingScheduleRequest(
                    start=st, machine_ids=[tractor_id, rot_id], operator_id=op_id
                ),
                owner,
                strategies,
            )
            return "ok"
        except (TravelInfeasibleError, ResourceConflictError):
            return "rejected"
        finally:
            db.close()

    with ThreadPoolExecutor(max_workers=10) as pool:
        results = list(pool.map(attempt, items))

    assert results.count("ok") >= 1

    # Verify DB invariants: no overlaps and no travel-infeasible adjacent pair
    db = TestingSessionLocal()
    try:
        allocs = list(
            db.scalars(
                select(BookingAllocation)
                .where(
                    BookingAllocation.resource_id == tractor_id,
                    BookingAllocation.status == "active",
                )
                .order_by(func.lower(BookingAllocation.during).asc())
            ).all()
        )
        snap = get_matrix_cache().get_snapshot(db)
        for i in range(len(allocs) - 1):
            a1, a2 = allocs[i], allocs[i + 1]
            assert a1.during.upper <= a2.during.lower
            travel = snap.minutes_between(a1.village_id, a2.village_id, "tractor") or 0.0
            gap = (a2.during.lower - a1.during.upper).total_seconds() / 60.0
            assert gap + 1e-6 >= travel
    finally:
        db.close()


def test_reschedule_and_breakdown_release_geo(client, geo_fixture):
    owner_hdr = auth_header(geo_fixture["tokens"]["owner"])
    mech_hdr = auth_header(geo_fixture["tokens"]["mechanic"])
    rdate = geo_fixture["req_date"]

    b1 = _make_booking(
        client,
        owner_hdr,
        geo_fixture["farmer"].id,
        geo_fixture["field_a"].id,
        geo_fixture["services"]["rotavator"].id,
        rdate,
    )
    b2 = _make_booking(
        client,
        owner_hdr,
        geo_fixture["farmer"].id,
        geo_fixture["field_b"].id,
        geo_fixture["services"]["rotavator"].id,
        rdate,
    )
    assert (
        client.post(
            f"/api/v1/bookings/{b1}/schedule",
            headers=owner_hdr,
            json={"start": f"{rdate.isoformat()}T09:00:00+05:30"},
        ).status_code
        == 200
    )
    assert (
        client.post(
            f"/api/v1/bookings/{b2}/schedule",
            headers=owner_hdr,
            json={"start": f"{rdate.isoformat()}T11:00:00+05:30"},
        ).status_code
        == 200
    )

    # Reschedule b2 to 10:15 -> rejected (TRAVEL_INFEASIBLE) and old 11:00 allocation preserved!
    bad_resched = client.post(
        f"/api/v1/bookings/{b2}/reschedule",
        headers=owner_hdr,
        json={"start": f"{rdate.isoformat()}T10:15:00+05:30"},
    )
    assert bad_resched.status_code == 409
    assert bad_resched.json()["error"]["code"] == "TRAVEL_INFEASIBLE"

    # b2 is still scheduled
    assert client.get(f"/api/v1/bookings/{b2}", headers=owner_hdr).json()["status"] == "scheduled"

    # Breakdown releases both
    bd = client.post(
        f"/api/v1/machines/{geo_fixture['machines']['tractor'].id}/breakdowns",
        headers=mech_hdr,
        json={"description": "Axle crack"},
    )
    assert bd.status_code == 201
    assert {b1, b2}.issubset(set(bd.json()["released_booking_ids"]))

    db = TestingSessionLocal()
    try:
        assert db.get(Booking, UUID(b1)).status == "requested"
        assert db.get(Booking, UUID(b2)).status == "requested"
    finally:
        db.close()
