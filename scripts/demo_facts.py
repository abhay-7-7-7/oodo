"""Compute and print live showcase facts directly from the database.

Usage:
    python -m scripts.demo_facts
"""

from __future__ import annotations

import json
from datetime import timedelta
from decimal import Decimal
from typing import Any

import app.models  # noqa: F401
from app.algorithms.billing_rules import compute_billing
from app.algorithms.fairqueue_scoring import FairQueueParams, FairQueueWeights, rank_queue
from app.core.database import SessionLocal
from app.core.strategies import FixedTravelTimeProvider, build_default_strategies
from app.core.time_utils import now_utc, to_business_tz, today_business
from app.modules.activity.models import ActivityEvent
from app.modules.agripulse.models import (
    AgriPulseSetting,
    DemandTrigger,
    RainfallObservation,
    SimulationRun,
)
from app.modules.agripulse.service import evaluate_agripulse
from app.modules.auth.models import User
from app.modules.billing.models import Invoice
from app.modules.bookings.models import Booking, BookingAllocation
from app.modules.fairqueue.service import (
    _build_entries_and_meta,
    _load_active_overrides,
    get_active_config,
)
from app.modules.fleet.models import Machine, Operator, SparePart
from app.modules.geo.graph import get_matrix_cache
from app.modules.jobs.models import Job
from app.modules.master.models import Farmer, Field, Service, Village
from app.modules.notifications.models import AuditLog, Notification
from app.modules.tools.models import ToolRental
from sqlalchemy import func, select
from sqlalchemy.orm import Session


def collect_demo_facts(db: Session) -> dict[str, Any]:
    """Read live database state and compute showcase facts without side effects."""
    strategies = build_default_strategies()
    villages = list(
        db.scalars(
            select(Village).where(Village.is_depot.is_(False)).order_by(Village.name.asc())
        ).all()
    )
    depot = db.scalar(select(Village).where(Village.is_depot.is_(True)).limit(1))
    svcs = {s.code: s for s in db.scalars(select(Service)).all()}
    machines = list(
        db.scalars(
            select(Machine).where(Machine.status == "available").order_by(Machine.code.asc())
        ).all()
    )

    counts = {
        "villages": len(villages),
        "has_depot": depot is not None,
        "farmers": db.scalar(select(func.count()).select_from(Farmer)) or 0,
        "machines": db.scalar(select(func.count()).select_from(Machine)) or 0,
        "operators": db.scalar(select(func.count()).select_from(Operator)) or 0,
        "bookings": db.scalar(select(func.count()).select_from(Booking)) or 0,
        "pending_bookings": db.scalar(
            select(func.count()).select_from(Booking).where(Booking.status == "requested")
        )
        or 0,
        "scheduled_bookings": db.scalar(
            select(func.count()).select_from(Booking).where(Booking.status == "scheduled")
        )
        or 0,
        "in_progress_jobs": db.scalar(
            select(func.count()).select_from(Job).where(Job.status == "started")
        )
        or 0,
        "invoices": db.scalar(select(func.count()).select_from(Invoice)) or 0,
        "tools_out": db.scalar(
            select(func.count()).select_from(ToolRental).where(ToolRental.returned_at.is_(None))
        )
        or 0,
        "notifications": db.scalar(select(func.count()).select_from(Notification)) or 0,
        "audit_logs": db.scalar(select(func.count()).select_from(AuditLog)) or 0,
        "activity_events": db.scalar(select(func.count()).select_from(ActivityEvent)) or 0,
        "low_stock_parts": db.scalar(
            select(func.count())
            .select_from(SparePart)
            .where(SparePart.qty_on_hand <= SparePart.reorder_level)
        )
        or 0,
    }

    sv = db.get(AgriPulseSetting, "showcase_version")
    sa = db.get(AgriPulseSetting, "showcase_seeded_at")

    # Nearest available tractor per village using current_village_id
    snap = get_matrix_cache().get_snapshot(db)
    tractors = [m for m in machines if m.type == "tractor"]
    nearest_per_village: dict[str, dict[str, Any]] = {}
    for v in villages:
        best_m = None
        best_t = None
        for m in tractors:
            origin = m.current_village_id or (depot.id if depot else v.id)
            t = snap.travel_minutes(origin, v.id, "tractor")
            if best_t is None or t < best_t:
                best_t = t
                best_m = m
        if best_m is not None and best_t is not None:
            origin_v = (
                db.get(Village, best_m.current_village_id) if best_m.current_village_id else depot
            )
            nearest_per_village[v.name] = {
                "machine_code": best_m.code,
                "from_village": origin_v.name if origin_v else "Depot",
                "travel_minutes": round(best_t, 1),
            }

    # Infeasible travel check for TR-01: Rau -> Mhow
    rau_v = next((v for v in villages if v.name.lower() == "rau"), None)
    mhow_v = next((v for v in villages if v.name.lower() == "mhow"), None)
    tr01 = db.scalar(select(Machine).where(Machine.code == "TR-01"))
    tr01_alloc = None
    if tr01 is not None:
        tomorrow = today_business() + timedelta(days=1)
        allocs = list(
            db.scalars(
                select(BookingAllocation)
                .where(
                    BookingAllocation.resource_id == tr01.id, BookingAllocation.status == "active"
                )
                .order_by(BookingAllocation.during.asc())
            ).all()
        )
        for a in allocs:
            if to_business_tz(a.during.lower).date() == tomorrow:
                tr01_alloc = a
                break
    rau_mhow_mins = (
        round(snap.travel_minutes(rau_v.id, mhow_v.id, "tractor"), 1) if rau_v and mhow_v else None
    )
    earliest_feasible_mhow = (
        to_business_tz(
            tr01_alloc.during.upper + timedelta(minutes=int(round(rau_mhow_mins or 0)))
        ).isoformat()
        if tr01_alloc is not None and rau_mhow_mins is not None
        else None
    )

    # Ramesh 12-bigha Seed Drill projection + FairQueue rank before & after Monsoon Day 5 crossing
    ramesh_user = db.scalar(select(User).where(User.phone == "+919826100001"))
    ramesh_farmer = (
        db.scalar(select(Farmer).where(Farmer.user_id == ramesh_user.id)) if ramesh_user else None
    )
    ramesh_facts: dict[str, Any] = {}
    if ramesh_farmer is not None and "seed_drill" in svcs:
        dep_v = db.get(Village, ramesh_farmer.village_id)
        sd_svc = svcs["seed_drill"]
        bigha_val = Decimal("12.0000")
        acres_12 = (bigha_val * (dep_v.bigha_to_acre if dep_v else Decimal("0.3"))).quantize(
            Decimal("0.0001")
        )
        bill = compute_billing(
            service_code="seed_drill",
            verified_hours=Decimal("0.00"),
            verified_acres=acres_12,
            rate=sd_svc.rate,
            group_rate=None,
            unbillable_downtime_hours=Decimal("0.00"),
        )
        ramesh_facts = {
            "farmer_id": str(ramesh_farmer.id),
            "village": dep_v.name if dep_v else "Depalpur",
            "live_12_bigha_acres": str(acres_12),
            "expected_bill_seed_drill": str(bill.total),
            "queue_size_before": counts["pending_bookings"],
        }

        # Non-destructive nested savepoint to inspect exact rank before & after Day 5 advance
        sp = db.begin_nested()
        try:
            f12 = Field(
                farmer_id=ramesh_farmer.id,
                village_id=ramesh_farmer.village_id,
                name="Demo 12-Bigha Soybean Plot",
                area_acres=acres_12,
                entered_value=bigha_val,
                entered_unit="bigha",
                crop="soybean",
            )
            db.add(f12)
            db.flush()
            tmp_b = Booking(
                farmer_id=ramesh_farmer.id,
                field_id=f12.id,
                service_id=sd_svc.id,
                source="app",
                requested_date=today_business() + timedelta(days=1),
                deadline=now_utc() + timedelta(days=5),
                area_acres=acres_12,
                est_duration_minutes=strategies.duration.estimate_minutes(
                    acres_12, sd_svc.throughput_acres_per_hour
                ),
                status="requested",
                created_by=ramesh_user.id,
            )
            db.add(tmp_b)
            db.flush()

            cfg = get_active_config(db)
            ref_now = now_utc()
            fixed_p = isinstance(strategies.travel_time, FixedTravelTimeProvider)
            w = FairQueueWeights.from_dict(cfg.weights)
            p = FairQueueParams.from_dict(cfg.params, fixed_provider=fixed_p)
            ov = _load_active_overrides(db, ref_now)

            in_with, _ = _build_entries_and_meta(db, strategies=strategies, params=p, now=ref_now)
            rk_with = rank_queue(in_with, p, w, ref_now, overrides=ov)
            in_without = [i for i in in_with if i.booking_id != str(tmp_b.id)]
            rk_without = rank_queue(in_without, p, w, ref_now, overrides=ov)
            old_map = {r.booking_id: r.rank for r in rk_without}
            me_day4 = next(r for r in rk_with if r.booking_id == str(tmp_b.id))
            displaced_day4 = sum(
                1 for r in rk_with if r.booking_id in old_map and r.rank > old_map[r.booking_id]
            )
            ramesh_facts["queue_size_after"] = len(rk_with)
            ramesh_facts["rank_before_rain_cross"] = me_day4.rank
            ramesh_facts["score_before_rain_cross"] = round(me_day4.score, 4)
            ramesh_facts["displaced_count"] = displaced_day4

            # Advance sim 1 day inside savepoint to measure post-crossing rank
            sim_run = db.scalar(
                select(SimulationRun).where(SimulationRun.status == "active").limit(1)
            )
            if sim_run is not None:
                sim_run.sim_today = sim_run.sim_today + timedelta(days=1)
                db.flush()
                evaluate_agripulse(db, actor=None, strategies=strategies, commit=False)
                in_day5, _ = _build_entries_and_meta(
                    db, strategies=strategies, params=p, now=ref_now
                )
                rk_day5 = rank_queue(in_day5, p, w, ref_now, overrides=ov)
                me_day5 = next(r for r in rk_day5 if r.booking_id == str(tmp_b.id))
                ramesh_facts["rank_after_rain_cross"] = me_day5.rank
                ramesh_facts["score_after_rain_cross"] = round(me_day5.score, 4)
        finally:
            sp.rollback()

    # AgriPulse state
    sim_run = db.scalar(select(SimulationRun).where(SimulationRun.status == "active").limit(1))
    day_num = ((sim_run.sim_today - sim_run.sim_start_date).days + 1) if sim_run else 0
    obs_totals: dict[str, float] = {}
    if sim_run is not None:
        for v in villages:
            mm_sum = db.scalar(
                select(func.coalesce(func.sum(RainfallObservation.mm), 0)).where(
                    RainfallObservation.village_id == v.id,
                    RainfallObservation.sim_run_id == sim_run.id,
                    RainfallObservation.obs_date <= sim_run.sim_today,
                )
            )
            obs_totals[v.name] = float(mm_sum or 0)
    open_triggers = (
        db.scalar(
            select(func.count()).select_from(DemandTrigger).where(DemandTrigger.status == "open")
        )
        or 0
    )

    return {
        "showcase_version": sv.value if sv else None,
        "seeded_at": sa.value if sa else None,
        "counts": counts,
        "ramesh": ramesh_facts,
        "agripulse": {
            "active_sim_day": day_num,
            "sim_today": sim_run.sim_today.isoformat() if sim_run else None,
            "open_triggers": open_triggers,
            "cumulative_mm_by_village": obs_totals,
            "expected_day5_crossing_villages": ["Depalpur", "Gautampura", "Betma"],
        },
        "georoute": {
            "nearest_machine_per_village": nearest_per_village,
            "infeasible_travel": {
                "machine": "TR-01",
                "previous_village": "Rau",
                "previous_end_ist": to_business_tz(tr01_alloc.during.upper).isoformat()
                if tr01_alloc
                else None,
                "target_village": "Mhow",
                "requested_start_ist": (_fmt_tomorrow_1015() if tr01_alloc is not None else None),
                "needed_minutes": rau_mhow_mins,
                "available_minutes": 15 if tr01_alloc is not None else None,
                "earliest_feasible_start_ist": earliest_feasible_mhow,
            },
        },
        "fieldproof": {
            "review_queue_count": db.scalar(
                select(func.count())
                .select_from(Job)
                .where(Job.status.in_(["needs_review", "disputed"]))
            )
            or 0,
            "completed_awaiting_farmer": db.scalar(
                select(func.count()).select_from(Job).where(Job.status == "completed")
            )
            or 0,
        },
    }


def _fmt_tomorrow_1015() -> str:
    from datetime import datetime, time

    from app.core.time_utils import get_business_tz

    tomorrow = today_business() + timedelta(days=1)
    return datetime.combine(tomorrow, time(10, 15), tzinfo=get_business_tz()).isoformat()


def main() -> None:
    with SessionLocal() as db:
        facts = collect_demo_facts(db)
    print(json.dumps(facts, indent=2, default=str))


if __name__ == "__main__":
    main()
