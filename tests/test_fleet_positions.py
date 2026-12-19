"""Tests for machine locations, auto-move on job lifecycle, origin rule, shuffle, and DEMO_TOOLS."""

from __future__ import annotations

from datetime import date
from decimal import Decimal
from unittest.mock import patch

import pytest
from app.modules.fleet.models import Machine
from app.modules.geo.graph import get_matrix_cache
from app.modules.geo.static_loader import load_static_geo
from app.modules.master.models import Farmer, Field, Village
from scripts.seed_fleet_positions import compute_fleet_assignment

from tests.conftest import auth_header


def test_shuffle_assignment_rules_deterministic_pure():
    """Pure unit test (no DB) verifying fleet positioning counts and determinism."""
    from uuid import uuid4

    depot_id = uuid4()
    villages = {
        "Sanwer": uuid4(),
        "Hatod": uuid4(),
        "Gautampura": uuid4(),
        "Depalpur": uuid4(),
        "Betma": uuid4(),
        "Rau": uuid4(),
        "Mhow": uuid4(),
    }
    machines: list[Machine] = []
    for prefix, mtype, count in [
        ("TR", "tractor", 8),
        ("RT", "rotavator", 8),
        ("SD", "seed_drill", 5),
        ("CH", "combine_harvester", 2),
        ("SR", "straw_reaper", 2),
    ]:
        for i in range(1, count + 1):
            machines.append(
                Machine(
                    id=uuid4(),
                    code=f"{prefix}-{i:02d}",
                    type=mtype,
                    status="available",
                    current_village_id=depot_id,
                )
            )

    p1 = compute_fleet_assignment(machines, depot_id=depot_id, village_id_by_name=villages, seed=42)
    p2 = compute_fleet_assignment(machines, depot_id=depot_id, village_id_by_name=villages, seed=42)
    assert [(m.code, vid, st) for m, vid, st, _ in p1] == [
        (m.code, vid, st) for m, vid, st, _ in p2
    ]

    tractors_in_yard = sum(1 for m, vid, _, _ in p1 if m.type == "tractor" and vid == depot_id)
    assert tractors_in_yard == 3
    rot_in_yard = sum(1 for m, vid, _, _ in p1 if m.type == "rotavator" and vid == depot_id)
    assert rot_in_yard == 5
    sd_in_yard = sum(1 for m, vid, _, _ in p1 if m.type == "seed_drill" and vid == depot_id)
    assert sd_in_yard == 3
    combines_depalpur = sum(
        1 for m, vid, _, _ in p1 if m.type == "combine_harvester" and vid == villages["Depalpur"]
    )
    assert combines_depalpur == 1
    reapers_hatod = sum(
        1 for m, vid, _, _ in p1 if m.type == "straw_reaper" and vid == villages["Hatod"]
    )
    assert reapers_hatod == 1
    in_service_in_yard = [m.code for m, vid, st, _ in p1 if st == "in_service" and vid == depot_id]
    assert len(in_service_in_yard) == 2


@pytest.fixture()
def fleet_pos_env(db_session, seed_base):
    from app.modules.geo.models import GeoSetting, SpeedProfile, VillageRoad

    geo = load_static_geo()
    depot = Village(
        name=geo.depot.name,
        district=geo.depot.district,
        lat=Decimal(str(geo.depot.lat)),
        lng=Decimal(str(geo.depot.lng)),
        bigha_to_acre=Decimal("0.4000"),
        is_depot=True,
    )
    db_session.add(depot)
    db_session.flush()

    vmap: dict[str, Village] = {}
    for vn in geo.villages:
        if vn.name == seed_base["village"].name:
            vmap[vn.code] = seed_base["village"]
        else:
            row = Village(
                name=vn.name,
                district=vn.district,
                lat=Decimal(str(vn.lat)),
                lng=Decimal(str(vn.lng)),
                bigha_to_acre=Decimal(str(vn.bigha_to_acre)),
                is_depot=False,
            )
            db_session.add(row)
            db_session.flush()
            vmap[vn.code] = row

    all_nodes = {"depot": depot, **vmap}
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
    for r in geo.roads:
        va = all_nodes[r.from_code]
        vb = all_nodes[r.to_code]
        a_id, b_id = (va.id, vb.id) if va.id < vb.id else (vb.id, va.id)
        db_session.add(
            VillageRoad(
                village_a_id=a_id,
                village_b_id=b_id,
                distance_km=Decimal(str(r.distance_km)),
                road_type=r.road_type,
                condition_factor=Decimal(str(r.condition_factor)),
                note=r.note,
            )
        )

    # Park default machines at depot
    for m in seed_base["machines"].values():
        m.current_village_id = depot.id
    seed_base["operator"].home_village_id = depot.id

    # Add second tractor TR-02 parked at Mhow
    tr2 = Machine(
        code="TR-02",
        type="tractor",
        status="available",
        current_village_id=vmap["mhow"].id,
    )
    rt2 = Machine(
        code="RT-02",
        type="rotavator",
        status="available",
        current_village_id=vmap["mhow"].id,
    )
    db_session.add_all([tr2, rt2])

    f_user = seed_base["farmer_user"]
    farmer = db_session.query(Farmer).filter(Farmer.user_id == f_user.id).one()
    field_sanwer = Field(
        farmer_id=farmer.id,
        village_id=vmap["sanwer"].id,
        name="Sanwer North",
        area_acres=Decimal("1.0000"),
        entered_value=Decimal("1.0000"),
        entered_unit="acre",
        crop="soybean",
    )
    db_session.add(field_sanwer)
    db_session.commit()
    get_matrix_cache().rebuild(db_session, commit=True)

    return {
        **seed_base,
        "depot": depot,
        "vmap": vmap,
        "tr2": tr2,
        "rt2": rt2,
        "field_sanwer": field_sanwer,
    }


def test_machine_location_move_and_roles(client, fleet_pos_env):
    tr1 = fleet_pos_env["machines"]["tractor"]
    hatod = fleet_pos_env["vmap"]["hatod"]
    owner_hdr = auth_header(fleet_pos_env["tokens"]["owner"])
    farmer_hdr = auth_header(fleet_pos_env["tokens"]["farmer"])

    # Farmer forbidden
    r_forbid = client.put(
        f"/api/v1/machines/{tr1.id}/location",
        headers=farmer_hdr,
        json={"village_id": str(hatod.id), "note": "unauthorized move"},
    )
    assert r_forbid.status_code == 403

    r_ok = client.put(
        f"/api/v1/machines/{tr1.id}/location",
        headers=owner_hdr,
        json={"village_id": str(hatod.id), "note": "Pre-positioned for morning"},
    )
    assert r_ok.status_code == 200
    assert r_ok.json()["current_village_id"] == str(hatod.id)

    gv = client.get("/api/v1/geo/villages", headers=owner_hdr)
    assert gv.status_code == 200
    hatod_feat = next(f for f in gv.json()["features"] if f["properties"]["name"] == "Hatod")
    assert "TR-01" in hatod_feat["properties"]["machines_here"]
    assert "tools_out" in hatod_feat["properties"]


def test_origin_rule_mhow_vs_depot_and_nearest_machines(client, fleet_pos_env):
    owner_hdr = auth_header(fleet_pos_env["tokens"]["owner"])
    sanwer = fleet_pos_env["vmap"]["sanwer"]
    svc_rot = fleet_pos_env["services"]["rotavator"]
    tr1 = fleet_pos_env["machines"]["tractor"]
    tr2 = fleet_pos_env["tr2"]  # parked at Mhow
    rt2 = fleet_pos_env["rt2"]
    rdate = fleet_pos_env["req_date"]

    # Nearest machines for Sanwer at 08:00 IST (depot is closer to Sanwer than Mhow!)
    nm = client.get(
        "/api/v1/geo/nearest-machines",
        headers=owner_hdr,
        params={
            "village_id": str(sanwer.id),
            "service_id": str(svc_rot.id),
            "start": f"{rdate.isoformat()}T08:00:00+05:30",
        },
    )
    assert nm.status_code == 200
    tractors = [item for item in nm.json()["items"] if item["type"] == "tractor"]
    assert tractors[0]["code"] == "TR-01"
    assert tractors[0]["is_nearest"] is True
    assert tractors[0]["travel_minutes"] < tractors[1]["travel_minutes"]

    # Booking in Sanwer at 07:30 IST (90 min after 06:00 shift start):
    # TR-01 from Depot (~100 min?) or verify with actual TR-02 from Mhow (>200 min -> infeasible!)
    b = client.post(
        "/api/v1/bookings",
        headers=owner_hdr,
        json={
            "farmer_id": str(fleet_pos_env["farmer"].id),
            "field_id": str(fleet_pos_env["field_sanwer"].id),
            "service_id": str(svc_rot.id),
            "requested_date": rdate.isoformat(),
        },
    )
    assert b.status_code == 201
    bid = b.json()["id"]

    # TR-02 parked at Mhow trying Sanwer at 07:00 IST (only 60 min from shift start) -> TRAVEL_INFEASIBLE
    r_fail = client.post(
        f"/api/v1/bookings/{bid}/schedule",
        headers=owner_hdr,
        json={
            "start": f"{rdate.isoformat()}T07:00:00+05:30",
            "machine_ids": [str(tr2.id), str(rt2.id)],
            "operator_id": str(fleet_pos_env["operator"].id),
        },
    )
    assert r_fail.status_code == 409
    assert r_fail.json()["error"]["code"] == "TRAVEL_INFEASIBLE"
    # Verify TR-01 (depot) is closer than TR-02 (Mhow)
    assert tr1.current_village_id == fleet_pos_env["depot"].id


def test_job_completion_moves_machines_to_field_village(client, fleet_pos_env):
    owner_hdr = auth_header(fleet_pos_env["tokens"]["owner"])
    op_hdr = auth_header(fleet_pos_env["tokens"]["operator"])
    sanwer = fleet_pos_env["vmap"]["sanwer"]
    svc_rot = fleet_pos_env["services"]["rotavator"]
    tr1 = fleet_pos_env["machines"]["tractor"]
    rt1 = fleet_pos_env["machines"]["rotavator"]
    rdate = date(2026, 12, 23)

    b = client.post(
        "/api/v1/bookings",
        headers=owner_hdr,
        json={
            "farmer_id": str(fleet_pos_env["farmer"].id),
            "field_id": str(fleet_pos_env["field_sanwer"].id),
            "service_id": str(svc_rot.id),
            "requested_date": rdate.isoformat(),
        },
    )
    assert b.status_code == 201
    sched = client.post(
        f"/api/v1/bookings/{b.json()['id']}/schedule",
        headers=owner_hdr,
        json={
            "start": f"{rdate.isoformat()}T11:00:00+05:30",
            "machine_ids": [str(tr1.id), str(rt1.id)],
            "operator_id": str(fleet_pos_env["operator"].id),
        },
    )
    assert sched.status_code == 200
    job_id = sched.json()["job_id"]

    assert (
        client.post(
            f"/api/v1/jobs/{job_id}/start",
            headers=op_hdr,
            json={"start_meter": "100.00"},
        ).status_code
        == 200
    )
    assert (
        client.post(
            f"/api/v1/jobs/{job_id}/photos",
            headers=op_hdr,
            files={"file": ("proof.jpg", b"fake-jpeg-bytes", "image/jpeg")},
        ).status_code
        == 200
    )
    assert (
        client.post(
            f"/api/v1/jobs/{job_id}/complete",
            headers=op_hdr,
            json={"end_meter": "101.00", "area_done_acres": "1.0"},
        ).status_code
        == 200
    )

    m_after = client.get(f"/api/v1/machines/{tr1.id}", headers=owner_hdr)
    assert m_after.status_code == 200
    assert m_after.json()["current_village_id"] == str(sanwer.id)


def test_demo_tools_gating_and_endpoints(client, fleet_pos_env):
    owner_hdr = auth_header(fleet_pos_env["tokens"]["owner"])
    manager_hdr = auth_header(fleet_pos_env["tokens"]["manager"])

    # When DEMO_TOOLS=False -> 403
    with patch("app.modules.geo.service.get_settings") as mock_settings:
        mock_settings.return_value.demo_tools = False
        r_shuf = client.post("/api/v1/geo/fleet/shuffle", headers=owner_hdr, json={"seed": 7})
        assert r_shuf.status_code == 403
        assert r_shuf.json()["error"]["code"] == "DEMO_TOOLS_DISABLED"
        r_burst = client.post("/api/v1/dev/demo/booking-burst", headers=owner_hdr, json={"n": 5})
        assert r_burst.status_code == 403

    # Manager cannot call owner-only demo endpoints even when enabled
    with patch("app.modules.geo.service.get_settings") as mock_settings:
        mock_settings.return_value.demo_tools = True
        mock_settings.return_value.business_day_start_hour = 6
        assert (
            client.post(
                "/api/v1/geo/fleet/shuffle", headers=manager_hdr, json={"seed": 7}
            ).status_code
            == 403
        )
        r_ok = client.post("/api/v1/geo/fleet/shuffle", headers=owner_hdr, json={"seed": 7})
        assert r_ok.status_code == 200
        assert r_ok.json()["seed"] == 7
        assert r_ok.json()["fleet"]["summary"]["total_machines"] >= 2

        r_burst = client.post("/api/v1/dev/demo/booking-burst", headers=owner_hdr, json={"n": 3})
        assert r_burst.status_code == 200
        assert r_burst.json()["created"] == 3
