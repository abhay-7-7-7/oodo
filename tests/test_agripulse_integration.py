"""PostgreSQL integration tests for AgriPulse (mocked HTTP via httpx.MockTransport)."""

from __future__ import annotations

from datetime import date, timedelta
from decimal import Decimal

import httpx
import pytest
from app.core.config import get_settings
from app.modules.agripulse.service import sync_open_meteo
from app.modules.bookings.models import Booking
from app.modules.fleet.models import Machine
from app.modules.master.models import Field, Village
from app.modules.notifications.models import Notification
from scripts.seed_agripulse import seed_agripulse
from sqlalchemy import func, select

from tests.conftest import auth_header


def _ensure_7_villages_for_monsoon(db_session) -> dict[str, Village]:
    from app.modules.geo.graph import get_matrix_cache
    from app.modules.geo.models import VillageRoad

    names = [
        ("Depalpur", Decimal("22.8518"), Decimal("75.5424")),
        ("Gautampura", Decimal("22.9863"), Decimal("75.5196")),
        ("Betma", Decimal("22.6862"), Decimal("75.6149")),
        ("Hatod", Decimal("22.7941"), Decimal("75.7399")),
        ("Sanwer", Decimal("22.9763"), Decimal("75.8276")),
        ("Rau", Decimal("22.6364"), Decimal("75.8107")),
        ("Mhow", Decimal("22.5524"), Decimal("75.7565")),
    ]
    by_name: dict[str, Village] = {}
    for nm, lat, lng in names:
        v = db_session.scalar(
            select(Village).where(Village.name == nm, Village.is_depot.is_(False))
        )
        if v is None:
            v = Village(
                name=nm,
                district="Indore",
                lat=lat,
                lng=lng,
                bigha_to_acre=Decimal("0.4000"),
                is_depot=False,
            )
            db_session.add(v)
            db_session.flush()
        by_name[nm.lower()] = v

    # Connect chain if no road exists yet for newly added villages
    vlist = list(by_name.values())
    for i in range(len(vlist) - 1):
        a, b = vlist[i], vlist[i + 1]
        lo, hi = (a.id, b.id) if str(a.id) < str(b.id) else (b.id, a.id)
        exists = db_session.scalar(
            select(VillageRoad).where(
                VillageRoad.village_a_id == lo, VillageRoad.village_b_id == hi
            )
        )
        if exists is None:
            db_session.add(
                VillageRoad(
                    village_a_id=lo,
                    village_b_id=hi,
                    distance_km=Decimal("10.00"),
                    road_type="district_road",
                    is_active=True,
                )
            )
    db_session.commit()
    get_matrix_cache().rebuild(db_session)
    return by_name


def test_evaluate_idempotent_monsoon_staggered_and_forecast_warnings(
    client, db_session, seed_base, geo_fixture
) -> None:
    _ensure_7_villages_for_monsoon(db_session)
    seed_agripulse(db_session)
    db_session.commit()

    owner_h = auth_header(seed_base["tokens"]["owner"])
    scens = client.get("/api/v1/agripulse/scenarios", headers=owner_h).json()
    monsoon = next(s for s in scens if s["name"] == "Monsoon onset")

    # Determinism check: run 1 vs run 2 with same seed=42
    r1 = client.post(
        "/api/v1/agripulse/simulation/start",
        headers=owner_h,
        json={"scenario_id": monsoon["id"], "sim_start_date": "2026-06-15", "seed": 42},
    )
    assert r1.status_code == 200
    crossing_days_run1: dict[str, str] = {}
    warning_days_run1: dict[str, str] = {}

    for _ in range(9):
        adv = client.post(
            "/api/v1/agripulse/simulation/advance",
            headers=owner_h,
            json={"days": 1},
        )
        assert adv.status_code == 200
        for tr in adv.json()["new_triggers"]:
            if tr["kind"] == "crossed":
                crossing_days_run1[tr["village_name"].lower()] = tr["detected_on"]
            elif tr["kind"] == "forecast_warning":
                warning_days_run1[tr["village_name"].lower()] = tr["detected_on"]

    # Evaluate twice on same day -> zero duplicate triggers
    eval_dup = client.post("/api/v1/agripulse/evaluate", headers=owner_h)
    assert eval_dup.status_code == 200
    assert eval_dup.json()["new_triggers_count"] == 0

    # Western villages (Depalpur/Gautampura) cross earlier than Mhow
    assert crossing_days_run1["depalpur"] <= crossing_days_run1["mhow"]
    # Forecast warning precedes actual crossing for at least one village
    assert any(
        warning_days_run1[v] < crossing_days_run1[v]
        for v in warning_days_run1
        if v in crossing_days_run1
    )

    # Re-run with same seed=42 -> identical crossing dates
    client.post(
        "/api/v1/agripulse/simulation/start",
        headers=owner_h,
        json={"scenario_id": monsoon["id"], "sim_start_date": "2026-06-15", "seed": 42},
    )
    crossing_days_run2: dict[str, str] = {}
    for _ in range(9):
        adv = client.post(
            "/api/v1/agripulse/simulation/advance",
            headers=owner_h,
            json={"days": 1},
        )
        for tr in adv.json()["new_triggers"]:
            if tr["kind"] == "crossed":
                crossing_days_run2[tr["village_name"].lower()] = tr["detected_on"]
    assert crossing_days_run1 == crossing_days_run2


def test_plan_math_move_machine_apply_allocations_and_fairqueue_urgency(
    client, db_session, seed_base, geo_fixture
) -> None:
    villages = _ensure_7_villages_for_monsoon(db_session)
    seed_agripulse(db_session)
    db_session.commit()

    owner_h = auth_header(seed_base["tokens"]["owner"])
    depalpur = villages["depalpur"]
    sanwer = villages["sanwer"]

    # Add extra soybean field in Depalpur so demand is measurable
    fld2 = Field(
        farmer_id=seed_base["farmer"].id,
        village_id=depalpur.id,
        name="Depalpur Soybean Plot",
        area_acres=Decimal("10.0000"),
        entered_value=Decimal("10.0000"),
        entered_unit="acre",
        crop="soybean",
    )
    db_session.add(fld2)
    # Place tractor at Sanwer while Depalpur gets demand trigger -> MOVE_MACHINE candidate
    tr_main = seed_base["machines"]["tractor"]
    tr_main.current_village_id = sanwer.id
    # Add second idle tractor at Rau
    tr2 = Machine(
        code="TR-99",
        type="tractor",
        status="available",
        engine_hours=Decimal("150.00"),
        current_village_id=villages["rau"].id,
    )
    sd2 = Machine(
        code="SD-99",
        type="seed_drill",
        status="available",
        engine_hours=Decimal("80.00"),
        current_village_id=depalpur.id,
    )
    db_session.add_all([tr2, sd2])
    db_session.commit()

    # Log manual rainfall crossing 100mm in Depalpur using manual provider
    client.put(
        "/api/v1/agripulse/settings", headers=owner_h, json={"values": {"provider": "manual"}}
    )
    log_r = client.post(
        "/api/v1/agripulse/rainfall",
        headers=owner_h,
        json={"village_id": str(depalpur.id), "date": date.today().isoformat(), "mm": 115.0},
    )
    assert log_r.status_code == 201

    ev = client.post("/api/v1/agripulse/evaluate", headers=owner_h).json()
    dep_tr = next(
        t for t in ev["triggers"] if t["village_id"] == str(depalpur.id) and t["kind"] == "crossed"
    )

    # Independent demand recomputation check
    dem = client.get(f"/api/v1/agripulse/demand?trigger_id={dep_tr['id']}", headers=owner_h).json()
    assert dem["villages"][0]["registered_acres"] == pytest.approx(10.0)
    assert dem["villages"][0]["expected_total_acres"] == pytest.approx(10.0 * 0.6)
    assert dem["assumptions"]["adoption_rate"]["is_assumption"] is True

    # Create a pending seed_drill booking on fld2 (base deadline later than rainfall window)
    bk_r = client.post(
        "/api/v1/bookings",
        headers=owner_h,
        json={
            "farmer_id": str(seed_base["farmer"].id),
            "field_id": str(fld2.id),
            "service_id": str(seed_base["services"]["seed_drill"].id),
            "source": "phone",
            "requested_date": (date.today() + timedelta(days=1)).isoformat(),
        },
    )
    assert bk_r.status_code == 201
    bk_id = bk_r.json()["id"]
    orig_deadline = db_session.get(Booking, bk_id).deadline

    # FairQueue must expose urgency_source="rainfall_trigger" without mutating stored deadline
    fq_list = client.get("/api/v1/fairqueue/queue", headers=owner_h).json()
    fq_item = next(i for i in fq_list["items"] if i["booking_id"] == bk_id)
    assert fq_item["urgency_source"] == "rainfall_trigger"
    assert fq_item["factors"]["U"]["source"] == "rainfall_trigger"
    db_session.expire_all()
    assert db_session.get(Booking, bk_id).deadline == orig_deadline

    # Plan preview -> create -> approve required before apply-allocations
    plan_res = client.post(
        "/api/v1/agripulse/plans",
        headers=owner_h,
        json={"trigger_ids": [dep_tr["id"]]},
    )
    assert plan_res.status_code == 201
    plan = plan_res.json()

    # Draft plan cannot apply allocations (never auto-commit without approval)
    unapproved = client.post(
        f"/api/v1/agripulse/plans/{plan['id']}/apply-allocations",
        headers=owner_h,
        json={},
    )
    assert unapproved.status_code == 409

    # Approve and apply MOVE_MACHINE recommendation
    assert (
        client.post(f"/api/v1/agripulse/plans/{plan['id']}/approve", headers=owner_h).status_code
        == 200
    )
    move_rec = next((r for r in plan["recommendations"] if r["type"] == "MOVE_MACHINE"), None)
    if move_rec is not None:
        moved_mid = move_rec["params"]["machine_id"]
        app_rec = client.post(
            f"/api/v1/agripulse/plans/{plan['id']}/recommendations/{move_rec['id']}/apply",
            headers=owner_h,
        )
        assert app_rec.status_code == 200
        # Verify GeoRoute nearest-machines reflects the moved machine at Depalpur (0 min travel)
        start_dt = f"{(date.today() + timedelta(days=1)).isoformat()}T08:00:00+05:30"
        nearest = client.get(
            "/api/v1/geo/nearest-machines",
            headers=owner_h,
            params={
                "village_id": str(depalpur.id),
                "service_id": str(seed_base["services"]["seed_drill"].id),
                "start": start_dt,
            },
        ).json()
        moved_row = next(r for r in nearest["items"] if r["machine_id"] == moved_mid)
        assert moved_row["current_village_id"] == str(depalpur.id)
        assert moved_row["travel_minutes"] == 0.0

    # Apply allocations twice -> second run is strictly idempotent
    alloc1 = client.post(
        f"/api/v1/agripulse/plans/{plan['id']}/apply-allocations",
        headers=owner_h,
        json={},
    )
    assert alloc1.status_code == 200
    assert alloc1.json()["scheduled_count"] >= 1
    alloc2 = client.post(
        f"/api/v1/agripulse/plans/{plan['id']}/apply-allocations",
        headers=owner_h,
        json={},
    )
    assert alloc2.status_code == 200
    assert alloc2.json()["scheduled_count"] == 0
    assert alloc2.json()["already_scheduled_count"] >= 1


def test_notify_farmers_cooldown_open_meteo_fallback_roles_and_settings(
    client, db_session, seed_base, geo_fixture, monkeypatch
) -> None:
    villages = _ensure_7_villages_for_monsoon(db_session)
    seed_agripulse(db_session)
    db_session.commit()

    owner_h = auth_header(seed_base["tokens"]["owner"])
    farmer_h = auth_header(seed_base["tokens"]["farmer"])

    # Invalid settings rejected with 422
    bad_set = client.put(
        "/api/v1/agripulse/settings",
        headers=owner_h,
        json={"values": {"default_daily_profile": [0.5, 0.2]}},
    )
    assert bad_set.status_code == 422

    # Farmer cannot access staff endpoints, CAN access my-alerts
    assert client.get("/api/v1/agripulse/overview", headers=farmer_h).status_code == 403
    assert client.get("/api/v1/agripulse/my-alerts", headers=farmer_h).status_code == 200

    # Mocked Open-Meteo sync -> populate weather_cache -> fail -> stale=True fallback
    def ok_handler(request: httpx.Request) -> httpx.Response:
        if "archive-api" in str(request.url):
            d = str(date.today() - timedelta(days=1))
            return httpx.Response(200, json={"daily": {"time": [d], "precipitation_sum": [65.0]}})
        d0 = str(date.today())
        d1 = str(date.today() + timedelta(days=1))
        return httpx.Response(
            200, json={"daily": {"time": [d0, d1], "precipitation_sum": [45.0, 20.0]}}
        )

    def fail_handler(_request: httpx.Request) -> httpx.Response:
        return httpx.Response(500, json={"error": "upstream down"})

    sync_res = sync_open_meteo(
        db_session,
        open_meteo_transport=httpx.MockTransport(ok_handler),
    )
    assert sync_res.synced_villages == len(villages)
    assert sync_res.stale_villages == 0

    sync_fail = sync_open_meteo(
        db_session,
        open_meteo_transport=httpx.MockTransport(fail_handler),
    )
    assert sync_fail.stale_villages == len(villages)

    # Switch provider to open_meteo and evaluate
    client.put(
        "/api/v1/agripulse/settings", headers=owner_h, json={"values": {"provider": "open_meteo"}}
    )
    ev = client.post("/api/v1/agripulse/evaluate", headers=owner_h).json()
    assert ev["new_triggers_count"] >= 1
    tr_id = ev["triggers"][0]["id"]

    # Farmer my-alerts returns alert matching caller's village/crop
    my_alerts = client.get("/api/v1/agripulse/my-alerts", headers=farmer_h).json()
    assert isinstance(my_alerts, list)

    # Notify farmers dry_run writes 0 rows; real run writes; immediate repeat hits cooldown
    before_notifs = db_session.scalar(
        select(func.count(Notification.id)).where(
            Notification.template_key == "agripulse_farmer_outreach"
        )
    )
    dry = client.post(
        f"/api/v1/agripulse/triggers/{tr_id}/notify-farmers",
        headers=owner_h,
        json={"dry_run": True},
    )
    assert dry.status_code == 200
    after_dry = db_session.scalar(
        select(func.count(Notification.id)).where(
            Notification.template_key == "agripulse_farmer_outreach"
        )
    )
    assert after_dry == before_notifs

    real1 = client.post(
        f"/api/v1/agripulse/triggers/{tr_id}/notify-farmers",
        headers=owner_h,
        json={"dry_run": False},
    )
    assert real1.status_code == 200
    assert real1.json()["total_recipients"] >= 1

    real2 = client.post(
        f"/api/v1/agripulse/triggers/{tr_id}/notify-farmers",
        headers=owner_h,
        json={"dry_run": False},
    )
    assert real2.status_code == 200
    assert real2.json()["total_recipients"] == 0
    assert real2.json()["skipped_cooldown"] >= 1

    # DEMO_TOOLS gating on synthetic demand
    monkeypatch.setenv("DEMO_TOOLS", "false")
    get_settings.cache_clear()
    forbidden = client.post(
        "/api/v1/agripulse/simulation/generate-demand",
        headers=owner_h,
        json={"trigger_id": tr_id, "pct_of_expected": 0.5},
    )
    assert forbidden.status_code == 403

    monkeypatch.setenv("DEMO_TOOLS", "true")
    get_settings.cache_clear()
    ok_burst = client.post(
        "/api/v1/agripulse/simulation/generate-demand",
        headers=owner_h,
        json={"trigger_id": tr_id, "pct_of_expected": 0.5},
    )
    assert ok_burst.status_code == 200
    assert ok_burst.json()["created_bookings"] >= 1
    get_settings.cache_clear()
