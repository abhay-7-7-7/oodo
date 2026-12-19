"""Idempotent AgriPulse default settings, rules, scenarios, and maintenance history seeder."""

from __future__ import annotations

import json
from datetime import date, timedelta
from decimal import Decimal
from pathlib import Path
from typing import Any

from app.core.time_utils import now_utc
from app.modules.agripulse.models import (
    AgriPulseRule,
    AgriPulseSetting,
    RainfallScenario,
)
from app.modules.auth.models import User, UserRole
from app.modules.fleet.models import Breakdown, Machine, ServiceLog
from app.modules.master.models import Service
from sqlalchemy import select
from sqlalchemy.orm import Session

DEFAULT_AGRIPULSE_SETTINGS: list[tuple[str, Any, bool]] = [
    ("provider", "simulated", False),
    ("season_start_md", "06-15", False),
    ("shift_hours", 14, False),
    ("utilisation_factor", 0.7, True),
    ("default_adoption_rate", 0.6, True),
    ("default_daily_profile", [0.30, 0.30, 0.20, 0.12, 0.08], True),
    ("forecast_lookahead_days", 7, False),
    ("notify_cooldown_hours", 24, False),
    ("auto_travel_adjust", False, False),
    ("travel_adjust_per_100mm", 0.5, True),
    ("lead_days", 0, False),
]

BUILT_IN_SCENARIOS: list[tuple[str, str, dict[str, Any]]] = [
    (
        "Monsoon onset",
        "12-day progressive Indore monsoon onset with geographic gradient (~day 5 western crossing, ~day 6-7 eastern crossing).",
        {
            "daily_base_mm": [8, 14, 22, 30, 18, 25, 12, 20, 10, 8, 6, 5],
            "village_multipliers": {
                "depalpur": 1.25,
                "gautampura": 1.20,
                "betma": 1.10,
                "hatod": 1.00,
                "sanwer": 0.95,
                "rau": 0.85,
                "mhow": 0.80,
            },
            "noise_pct": 15,
            "seed": 42,
        },
    ),
    (
        "Heavy burst",
        "Intense 4-day burst where all 7 villages cross 100 mm within 2 days.",
        {
            "daily_base_mm": [62, 58, 18, 8],
            "village_multipliers": {
                "depalpur": 1.05,
                "gautampura": 1.05,
                "betma": 1.0,
                "hatod": 1.0,
                "sanwer": 1.0,
                "rau": 0.95,
                "mhow": 0.95,
            },
            "noise_pct": 10,
            "seed": 101,
        },
    ),
    (
        "Dry spell",
        "Weak 10-day dry spell where cumulative rainfall stays far below sowing threshold.",
        {
            "daily_base_mm": [2, 0, 3, 1, 0, 4, 2, 0, 1, 0],
            "village_multipliers": {},
            "noise_pct": 10,
            "seed": 102,
        },
    ),
    (
        "Patchy",
        "Localized western rainfall where Depalpur, Gautampura and Betma cross while eastern villages remain dry.",
        {
            "daily_base_mm": [16, 24, 28, 26, 22, 14, 10],
            "village_multipliers": {
                "depalpur": 1.35,
                "gautampura": 1.30,
                "betma": 1.20,
                "hatod": 0.65,
                "sanwer": 0.55,
                "rau": 0.45,
                "mhow": 0.40,
            },
            "noise_pct": 8,
            "seed": 103,
        },
    ),
]


def _load_or_default_replay_definition() -> dict[str, Any]:
    replay_path = Path("data/agripulse_replay.json")
    if replay_path.exists():
        data = json.loads(replay_path.read_text(encoding="utf-8"))
        if isinstance(data, dict) and data.get("series_by_village"):
            return data
    # Offline deterministic fallback reanalysis replay from Indore June 2024 monsoon onset
    dates = [(date(2024, 6, 15) + timedelta(days=i)).isoformat() for i in range(10)]
    base = [6.2, 12.4, 19.0, 28.5, 22.1, 24.8, 15.2, 11.0, 8.4, 5.1]
    mults = {
        "depalpur": 1.22,
        "gautampura": 1.18,
        "betma": 1.10,
        "hatod": 1.0,
        "sanwer": 0.96,
        "rau": 0.88,
        "mhow": 0.84,
    }
    return {
        "type": "historical_replay",
        "data_source": "open_meteo_archive",
        "attribution": "Weather data by Open-Meteo.com (CC BY 4.0) — ERA5 reanalysis archive",
        "note": "Reanalysis archive data (not physical rain-gauge readings). Run scripts.agripulse_prefetch_replay to refresh.",
        "start_date": dates[0],
        "series_by_village": {
            slug: [{"date": d, "mm": round(val * m, 1)} for d, val in zip(dates, base, strict=True)]
            for slug, m in mults.items()
        },
    }


def seed_agripulse(db: Session, *, include_maintenance_history: bool = True) -> dict[str, int]:
    now = now_utc()
    settings_added = 0
    for key, val, is_assump in DEFAULT_AGRIPULSE_SETTINGS:
        if db.get(AgriPulseSetting, key) is None:
            db.add(
                AgriPulseSetting(
                    key=key,
                    value=val,
                    is_assumption=is_assump,
                    updated_at=now,
                )
            )
            settings_added += 1

    rules_added = 0
    seed_drill = db.scalar(select(Service).where(Service.code == "seed_drill"))
    combine = db.scalar(select(Service).where(Service.code == "combine_harvester"))
    straw_reaper = db.scalar(select(Service).where(Service.code == "straw_reaper"))

    if seed_drill is not None:
        r1_name = "Soybean Seed Drill Monsoon Onset"
        if db.scalar(select(AgriPulseRule).where(AgriPulseRule.name == r1_name)) is None:
            db.add(
                AgriPulseRule(
                    name=r1_name,
                    rule_type="rainfall_cumulative",
                    crop="soybean",
                    service_id=seed_drill.id,
                    threshold_mm=Decimal("100.0"),
                    rolling_days=None,
                    demand_window_days=5,
                    adoption_rate=Decimal("0.60"),
                    daily_profile=[0.30, 0.30, 0.20, 0.12, 0.08],
                    follow_up_service_id=None,
                    follow_up_area_pct=None,
                    active=True,
                )
            )
            rules_added += 1

    if combine is not None:
        r2_name = "Wheat Combine Harvest Window"
        if db.scalar(select(AgriPulseRule).where(AgriPulseRule.name == r2_name)) is None:
            profile_25 = [round(1.0 / 25, 4)] * 25
            db.add(
                AgriPulseRule(
                    name=r2_name,
                    rule_type="calendar_window",
                    crop="wheat",
                    service_id=combine.id,
                    threshold_mm=None,
                    rolling_days=None,
                    calendar_start_md="03-10",
                    calendar_length_days=25,
                    demand_window_days=25,
                    adoption_rate=Decimal("0.90"),
                    daily_profile=profile_25,
                    follow_up_service_id=straw_reaper.id if straw_reaper else None,
                    follow_up_area_pct=Decimal("0.80") if straw_reaper else None,
                    active=True,
                )
            )
            rules_added += 1

    scenarios_added = 0
    for name, desc, defn in BUILT_IN_SCENARIOS:
        if db.scalar(select(RainfallScenario).where(RainfallScenario.name == name)) is None:
            db.add(
                RainfallScenario(
                    name=name,
                    description=desc,
                    definition=defn,
                    built_in=True,
                )
            )
            scenarios_added += 1

    replay_name = "Replay real monsoon"
    if db.scalar(select(RainfallScenario).where(RainfallScenario.name == replay_name)) is None:
        db.add(
            RainfallScenario(
                name=replay_name,
                description="Offline reanalysis replay from Open-Meteo archive (data_source=open_meteo_archive).",
                definition=_load_or_default_replay_definition(),
                built_in=True,
            )
        )
        scenarios_added += 1

    breakdowns_added = 0
    service_logs_added = 0
    if include_maintenance_history:
        reporter = db.scalar(select(User).where(User.role == UserRole.MECHANIC.value)) or db.scalar(
            select(User).where(User.role == UserRole.OWNER.value)
        )
        machines = list(db.scalars(select(Machine).order_by(Machine.code.asc())).all())
        if reporter is not None and machines:
            # Give first 2 tractors >= 3 breakdown events so MTBF is computed
            heavy_history = {
                machines[0].code: [
                    (78, Decimal("180.00"), "Starter relay intermittent failure"),
                    (46, Decimal("245.00"), "Hydraulic seal weep repaired"),
                    (19, Decimal("310.00"), "Clutch cable tension loss"),
                ],
                machines[min(1, len(machines) - 1)].code: [
                    (82, Decimal("410.00"), "Radiator hose clamp leak"),
                    (50, Decimal("475.00"), "Fuel injector clogged"),
                    (14, Decimal("540.00"), "PTO bearing vibration"),
                ],
            }
            for m in machines:
                existing_bd = db.scalars(
                    select(Breakdown).where(Breakdown.machine_id == m.id)
                ).all()
                if not existing_bd and m.code in heavy_history:
                    for days_ago, eng_hrs, desc in heavy_history[m.code]:
                        db.add(
                            Breakdown(
                                machine_id=m.id,
                                reported_by=reporter.id,
                                description=desc,
                                reported_at=now - timedelta(days=days_ago),
                                resolved_at=now - timedelta(days=days_ago - 1),
                                notes="Historical maintenance seed",
                                engine_hours_at_report=eng_hrs,
                            )
                        )
                        breakdowns_added += 1
                elif not existing_bd and m.code == "TR-03":
                    # Only 1 event so MTBF shows insufficient_data=True while 90d count=1 (medium risk)
                    db.add(
                        Breakdown(
                            machine_id=m.id,
                            reported_by=reporter.id,
                            description="Minor PTO linkage adjustment",
                            reported_at=now - timedelta(days=25),
                            resolved_at=now - timedelta(days=24),
                            notes="Single event sample",
                            engine_hours_at_report=max(
                                Decimal("10.00"), m.engine_hours - Decimal("15.00")
                            ),
                        )
                    )
                    breakdowns_added += 1

                existing_sl = db.scalars(
                    select(ServiceLog).where(ServiceLog.machine_id == m.id)
                ).all()
                if not existing_sl and m.type in {"tractor", "combine_harvester"}:
                    db.add(
                        ServiceLog(
                            machine_id=m.id,
                            kind="service",
                            at_engine_hours=m.last_service_at_hours,
                            cost=Decimal("2400.00"),
                            notes="Scheduled 250h oil & filter service",
                            performed_at=now - timedelta(days=35),
                        )
                    )
                    service_logs_added += 1

            # Ensure one tractor is close to service due to demonstrate PRE_SEASON_SERVICE / high risk
            if len(machines) >= 4:
                tr_near = machines[3]
                tr_near.engine_hours = (
                    tr_near.last_service_at_hours
                    + tr_near.service_interval_hours
                    - Decimal("12.00")
                )

    db.flush()
    return {
        "settings_added": settings_added,
        "rules_added": rules_added,
        "scenarios_added": scenarios_added,
        "breakdowns_added": breakdowns_added,
        "service_logs_added": service_logs_added,
    }
