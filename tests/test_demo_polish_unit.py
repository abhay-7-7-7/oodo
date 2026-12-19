"""Pure / non-DB unit tests for demo polish guarantees (compatible with pytest --noconftest)."""

from __future__ import annotations

import json
import math
import re
import subprocess
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal
from pathlib import Path
from uuid import uuid4

from app.algorithms.agripulse.simulation import generate_scenario_series
from app.algorithms.billing_rules import compute_billing
from app.algorithms.dijkstra import shortest_path
from app.algorithms.fairqueue_scoring import (
    BookingInputs,
    FairQueueParams,
    FairQueueWeights,
    rank_queue,
)
from app.algorithms.graph import WeightedGraph
from app.core.config import get_settings
from app.core.database import get_db
from app.core.deps import get_current_user
from app.main import app
from app.modules.auth.models import User, UserRole
from fastapi.testclient import TestClient
from scripts.seed_agripulse import BUILT_IN_SCENARIOS
from scripts.seed_showcase import MONSOON_SHOWCASE_SCENARIO_SEED


def test_monsoon_showcase_seed_crosses_100mm_strictly_on_day_5() -> None:
    mo = next(defn for name, _desc, defn in BUILT_IN_SCENARIOS if name == "Monsoon onset")
    village_keys = sorted(["betma", "depalpur", "gautampura", "hatod", "mhow", "rau", "sanwer"])
    series = generate_scenario_series(
        definition=mo,
        village_keys=village_keys,
        start_date=date(2026, 6, 15),
        seed=MONSOON_SHOWCASE_SCENARIO_SEED,
    )
    day4 = {v: round(sum(mm for _d, mm in arr[:4]), 1) for v, arr in series.items()}
    day5 = {v: round(sum(mm for _d, mm in arr[:5]), 1) for v, arr in series.items()}

    # Day 4 must stay below 100 mm across all 7 villages
    assert all(val < 100.0 for val in day4.values()), f"Unexpected Day-4 crossing: {day4}"
    # Day 5 crosses 100 mm strictly for depalpur, gautampura, and betma
    crossed_day5 = {v for v, val in day5.items() if val >= 100.0}
    assert crossed_day5 == {"depalpur", "gautampura", "betma"}, f"Got {day5}"


def test_georoute_static_betma_mhow_avoids_kachha_and_rau_mhow_time() -> None:
    geo = json.loads(Path("data/geo_static.json").read_text(encoding="utf-8"))
    coords = {v["name"].lower(): (v["lat"], v["lng"]) for v in geo["villages"]}
    coords["depot"] = (geo["depot"]["lat"], geo["depot"]["lng"])
    factors = {"state_highway": 0.8, "district_road": 1.0, "village_road": 1.2, "kachha": 1.5}

    def haversine(a: str, b: str) -> float:
        lat1, lon1 = map(math.radians, coords[a])
        lat2, lon2 = map(math.radians, coords[b])
        dlat, dlon = lat2 - lat1, lon2 - lon1
        h = math.sin(dlat / 2) ** 2 + math.cos(lat1) * math.cos(lat2) * math.sin(dlon / 2) ** 2
        return 2 * 6371.0 * math.asin(math.sqrt(h))

    g = WeightedGraph()
    for node in coords:
        g.add_node(node)
    direct_kachha_min = 0.0
    for r in geo["roads"]:
        dist_km = haversine(r["from"], r["to"]) * 1.3
        w = (dist_km / 18.0) * 60.0 * factors[r["road_type"]] * r.get("condition_factor", 1.0)
        g.add_edge(r["from"], r["to"], w)
        if {r["from"], r["to"]} == {"betma", "mhow"}:
            direct_kachha_min = w

    cost_bm, path_bm = shortest_path(g, "betma", "mhow")
    assert path_bm == ["betma", "depot", "rau", "mhow"]
    assert cost_bm < direct_kachha_min

    cost_rm, path_rm = shortest_path(g, "rau", "mhow")
    assert path_rm == ["rau", "mhow"]
    assert cost_rm > 15.0  # Guarantees 10:00->10:15 is travel-infeasible


def test_ramesh_12_bigha_depalpur_billing_zero_gst() -> None:
    area_acres = Decimal("12") * Decimal("0.30")
    assert area_acres == Decimal("3.60")
    bill = compute_billing(
        service_code="seed_drill",
        service_name="Seed Drill",
        billing_basis="acre",
        verified_hours=Decimal("0"),
        verified_acres=area_acres,
        rate=Decimal("900.00"),
        group_rate=None,
        unbillable_downtime_hours=Decimal("0"),
    )
    assert bill.subtotal == Decimal("3240.00")
    assert bill.tax == Decimal("0.00")
    assert bill.total == Decimal("3240.00")


def test_fairqueue_displaced_counterfactual_matches_brute_force() -> None:
    now = datetime(2026, 12, 19, 10, 0, tzinfo=UTC)
    weights = FairQueueWeights()
    params = FairQueueParams()
    entries = []
    for idx in range(8):
        entries.append(
            BookingInputs(
                booking_id=str(uuid4()),
                created_at=now - timedelta(hours=10 + idx * 4),
                est_duration_minutes=90,
                deadline=now + timedelta(hours=24 + idx * 6),
                served_jobs_this_season=idx % 4,
                has_group=False,
                pending_group_count=0,
                nearest_travel_minutes=20.0 + idx * 5.0,
            )
        )
    target = entries[2]
    with_target = rank_queue(entries, params=params, weights=weights, now=now)
    without_target = rank_queue(
        [e for e in entries if e.booking_id != target.booking_id],
        params=params,
        weights=weights,
        now=now,
    )
    old_pos = {item.booking_id: item.rank for item in without_target}
    displaced = [
        item.booking_id
        for item in with_target
        if item.booking_id != target.booking_id and item.rank > old_pos[item.booking_id]
    ]
    assert len(displaced) > 0
    for item in with_target:
        if item.booking_id != target.booking_id and item.rank > old_pos[item.booking_id]:
            assert item.rank == old_pos[item.booking_id] + 1


def test_openapi_contract_in_sync_and_exposes_demo_polish_routes() -> None:
    committed = json.loads(Path("openapi.json").read_text(encoding="utf-8"))
    live = app.openapi()
    assert set(committed["paths"].keys()) == set(live["paths"].keys())
    for required in (
        "/api/v1/activity",
        "/api/v1/activity/farmer",
        "/api/v1/bookings/{booking_id}/impact",
        "/api/v1/dev/demo/fast-forward-job",
        "/api/v1/dev/demo/reset-showcase",
        "/api/v1/health",
    ):
        assert required in live["paths"]


def test_secrets_scan_env_untracked_and_no_db_password_in_repo() -> None:
    ls_env = subprocess.run(
        ["git", "ls-files", ".env"], capture_output=True, text=True, check=False
    )
    assert ls_env.returncode == 0
    assert ls_env.stdout.strip() == ""

    tracked = subprocess.run(
        ["git", "ls-files"], capture_output=True, text=True, check=True
    ).stdout.splitlines()
    # Ensure no tracked file contains a non-placeholder Supabase pooler URL or real DB credential
    pooler_cred_re = re.compile(
        r"postgresql\+psycopg://[^:\s]+:(?!<|password\b|postgres\b|dharti\b)[^@\s]{8,}@[^\s]*supabase\.com"
    )
    for path_str in tracked:
        p = Path(path_str)
        if not p.is_file() or p.suffix in {".png", ".jpg", ".jpeg", ".pyc", ".webm"}:
            continue
        text = p.read_text(encoding="utf-8", errors="ignore")
        assert not pooler_cred_re.search(text), f"Database credential leaked in {path_str}"


def test_request_id_header_and_demo_tools_gating_without_db(monkeypatch) -> None:
    monkeypatch.setenv("DEMO_TOOLS", "false")
    get_settings.cache_clear()
    owner_user = User(
        id=uuid4(),
        role=UserRole.OWNER.value,
        name="Vikram Joshi",
        phone="+919900000001",
        email="owner@dharti.test",
        language="en",
        is_active=True,
    )

    def _dummy_db():
        yield None

    app.dependency_overrides[get_db] = _dummy_db
    app.dependency_overrides[get_current_user] = lambda: owner_user
    try:
        with TestClient(app) as tc:
            # Request-ID middleware echoes provided X-Request-ID on HTTP responses
            r_demo = tc.post(
                "/api/v1/dev/demo/reset-showcase",
                headers={"X-Request-ID": "judge-req-42"},
                json={"confirm": "RESET"},
            )
            assert r_demo.status_code == 403
            assert r_demo.headers.get("X-Request-ID") == "judge-req-42"
            assert r_demo.json()["error"]["code"] == "FORBIDDEN"

            # Enable DEMO_TOOLS=true -> missing RESET confirmation returns 422
            monkeypatch.setenv("DEMO_TOOLS", "true")
            get_settings.cache_clear()
            r_bad = tc.post(
                "/api/v1/dev/demo/reset-showcase",
                json={"confirm": "WRONG"},
            )
            assert r_bad.status_code == 422
    finally:
        app.dependency_overrides.clear()
        get_settings.cache_clear()
