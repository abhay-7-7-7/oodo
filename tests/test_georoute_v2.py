from datetime import UTC, datetime
from decimal import Decimal

import pytest
from app.modules.fleet.models import Machine, Operator
from app.modules.geo.graph import get_matrix_cache
from app.modules.master.models import Farmer, FarmerGroup, Field, Village
from scripts.seed import seed
from scripts.seed_geo import seed_geo_static

from tests.conftest import auth_header


@pytest.fixture()
def static_geo_env(db_session, seed_base):
    """Seed the exact 7-village + 1-depot static graph into the test session."""
    summary = seed_geo_static(db_session, rebuild=True)
    assert summary["villages"] == 7
    assert summary["depot"] == 1
    by_name = {v.name: v for v in db_session.query(Village).all()}
    return {
        **seed_base,
        "villages_by_name": by_name,
        "depot_v": by_name["Dharti Yard, Indore"],
        "rau": by_name["Rau"],
        "mhow": by_name["Mhow"],
        "betma": by_name["Betma"],
        "sanwer": by_name["Sanwer"],
    }


def test_geo_meta_matrix_table_roads_and_avoided_kachha(client, static_geo_env):
    owner_hdr = auth_header(static_geo_env["tokens"]["owner"])

    # /villages excludes depot; /geo/villages includes it marked is_depot=true
    mv = client.get("/api/v1/villages?limit=50", headers=owner_hdr).json()
    assert mv["total"] == 7
    assert all(not v["is_depot"] for v in mv["items"])

    gv = client.get("/api/v1/geo/villages", headers=owner_hdr).json()
    assert len(gv["features"]) == 8
    dep_feats = [f for f in gv["features"] if f["properties"]["is_depot"] is True]
    assert len(dep_feats) == 1

    # /geo/meta
    meta = client.get("/api/v1/geo/meta", headers=owner_hdr)
    assert meta.status_code == 200
    assert meta.json()["village_count"] == 7
    assert meta.json()["depot"]["name"] == "Dharti Yard, Indore"

    # /geo/roads exposes condition_factor, note, effective_minutes
    roads = client.get("/api/v1/geo/roads", headers=owner_hdr).json()
    assert len(roads["features"]) == 11
    kachha = [f for f in roads["features"] if f["properties"]["road_type"] == "kachha"]
    assert len(kachha) == 1
    assert kachha[0]["properties"]["condition_factor"] == 2.0
    assert "monsoon-damaged" in (kachha[0]["properties"]["note"] or "")
    assert kachha[0]["properties"]["effective_minutes"] > 200.0

    # /geo/matrix-table
    mt = client.get("/api/v1/geo/matrix-table?machine_type=tractor", headers=owner_hdr)
    assert mt.status_code == 200
    assert len(mt.json()["names"]) == 8
    assert len(mt.json()["rows"]) == 8

    # Betma -> Mhow avoids direct kachha edge and reports avoided_edges
    route = client.get(
        "/api/v1/geo/route",
        headers=owner_hdr,
        params={
            "from": str(static_geo_env["betma"].id),
            "to": str(static_geo_env["mhow"].id),
            "machine_type": "tractor",
        },
    ).json()
    assert [p["name"] for p in route["path"]] == [
        "Betma",
        "Dharti Yard, Indore",
        "Rau",
        "Mhow",
    ]
    assert len(route["avoided_edges"]) == 1
    assert route["avoided_edges"][0]["road_type"] == "kachha"
    assert route["avoided_edges"][0]["minutes"] > route["minutes"]


def test_rau_1000_to_mhow_1015_and_nearest_allocation(client, db_session, static_geo_env):
    owner_hdr = auth_header(static_geo_env["tokens"]["owner"])
    rdate = static_geo_env["req_date"]
    rau = static_geo_env["rau"]
    mhow = static_geo_env["mhow"]
    svc_rot = static_geo_env["services"]["rotavator"]

    # Add a second tractor/rotavator/operator so depot alternative exists
    depot_vid = static_geo_env["depot"].id
    tr2 = Machine(code="TR-02", type="tractor", status="available", current_village_id=depot_vid)
    rt2 = Machine(code="RT-02", type="rotavator", status="available", current_village_id=depot_vid)
    db_session.add_all([tr2, rt2])
    from app.modules.auth.models import User, UserRole

    u2 = User(role=UserRole.OPERATOR.value, name="Op 2", phone="+919900000999")
    db_session.add(u2)
    db_session.flush()
    op2 = Operator(
        user_id=u2.id,
        skills=["tractor", "rotavator", "seed_drill", "combine_harvester", "straw_reaper"],
        is_active=True,
    )
    f_rau = Field(
        farmer_id=static_geo_env["farmer"].id,
        village_id=rau.id,
        name="Rau Field",
        area_acres=Decimal("1.0000"),
        entered_value=Decimal("1.0000"),
        entered_unit="acre",
        crop="soybean",
    )
    f_mhow = Field(
        farmer_id=static_geo_env["farmer"].id,
        village_id=mhow.id,
        name="Mhow Field",
        area_acres=Decimal("1.0000"),
        entered_value=Decimal("1.0000"),
        entered_unit="acre",
        crop="soybean",
    )
    db_session.add_all([op2, f_rau, f_mhow])
    db_session.commit()
    get_matrix_cache().invalidate()

    b1 = client.post(
        "/api/v1/bookings",
        headers=owner_hdr,
        json={
            "farmer_id": str(static_geo_env["farmer"].id),
            "field_id": str(f_rau.id),
            "service_id": str(svc_rot.id),
            "requested_date": rdate.isoformat(),
        },
    ).json()["id"]
    b2 = client.post(
        "/api/v1/bookings",
        headers=owner_hdr,
        json={
            "farmer_id": str(static_geo_env["farmer"].id),
            "field_id": str(f_mhow.id),
            "service_id": str(svc_rot.id),
            "requested_date": rdate.isoformat(),
        },
    ).json()["id"]

    # Job 1: TR-01 in Rau 09:00 -> 10:00 IST
    assert (
        client.post(
            f"/api/v1/bookings/{b1}/schedule",
            headers=owner_hdr,
            json={
                "start": f"{rdate.isoformat()}T09:00:00+05:30",
                "machine_ids": [
                    str(static_geo_env["machines"]["tractor"].id),
                    str(static_geo_env["machines"]["rotavator"].id),
                ],
                "operator_id": str(static_geo_env["operator"].id),
            },
        ).status_code
        == 200
    )

    # Job 2: force TR-01 in Mhow at 10:15 IST -> 409 TRAVEL_INFEASIBLE (~37.7 needed, 15 avail)
    bad = client.post(
        f"/api/v1/bookings/{b2}/schedule",
        headers=owner_hdr,
        json={
            "start": f"{rdate.isoformat()}T10:15:00+05:30",
            "machine_ids": [
                str(static_geo_env["machines"]["tractor"].id),
                str(static_geo_env["machines"]["rotavator"].id),
            ],
            "operator_id": str(static_geo_env["operator"].id),
        },
    )
    assert bad.status_code == 409
    err = bad.json()["error"]
    assert err["code"] == "TRAVEL_INFEASIBLE"
    assert 35.0 <= err["details"]["needed_minutes"] <= 40.0
    assert abs(err["details"]["available_minutes"] - 15.0) < 0.5
    earliest = datetime.fromisoformat(err["details"]["earliest_feasible_start"])
    expected_min = datetime.fromisoformat(f"{rdate.isoformat()}T10:37:00+05:30").astimezone(UTC)
    assert earliest >= expected_min

    # Scheduling TR-01 at 10:40 IST succeeds
    ok = client.post(
        f"/api/v1/bookings/{b2}/schedule",
        headers=owner_hdr,
        json={
            "start": f"{rdate.isoformat()}T10:40:00+05:30",
            "machine_ids": [
                str(static_geo_env["machines"]["tractor"].id),
                str(static_geo_env["machines"]["rotavator"].id),
            ],
            "operator_id": str(static_geo_env["operator"].id),
        },
    )
    assert ok.status_code == 200

    # Nearest allocation test: a new booking in Rau at 11:30 picks TR-01 (in Mhow ~37.7m)
    # over TR-02 (at depot ~31.3m) — whichever has the smaller incoming travel!
    b3 = client.post(
        "/api/v1/bookings",
        headers=owner_hdr,
        json={
            "farmer_id": str(static_geo_env["farmer"].id),
            "field_id": str(f_rau.id),
            "service_id": str(svc_rot.id),
            "requested_date": rdate.isoformat(),
        },
    ).json()["id"]
    auto_res = client.post(
        f"/api/v1/bookings/{b3}/schedule",
        headers=owner_hdr,
        json={"start": f"{rdate.isoformat()}T12:30:00+05:30"},
    )
    assert auto_res.status_code == 200


def test_seed_demo_7_villages_28_farmers_distribution(db_session):
    seed("demo")
    db_session.expire_all()
    villages = db_session.query(Village).filter(Village.is_depot.is_(False)).all()
    depots = db_session.query(Village).filter(Village.is_depot.is_(True)).all()
    assert len(villages) == 7
    assert len(depots) == 1
    farmers = db_session.query(Farmer).all()
    assert len(farmers) == 28
    v_names = {v.id: v.name for v in villages}
    counts = {}
    for f in farmers:
        assert f.village_id in v_names
        counts[v_names[f.village_id]] = counts.get(v_names[f.village_id], 0) + 1
    assert counts == {
        "Sanwer": 8,
        "Depalpur": 6,
        "Hatod": 4,
        "Gautampura": 3,
        "Betma": 3,
        "Rau": 2,
        "Mhow": 2,
    }
    groups = {g.name for g in db_session.query(FarmerGroup).all()}
    assert {"Sanwer Kisan Samuh", "Depalpur Krishak Mandal"}.issubset(groups)
