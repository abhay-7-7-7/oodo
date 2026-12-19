"""Measure p50 and p95 latencies across ~15 key Dharti API endpoints.

Usage:
    python -m scripts.perf_check [--iterations 5]
"""

from __future__ import annotations

import argparse
import statistics
import time
from datetime import timedelta
from typing import Any

import app.models  # noqa: F401
from app.core.database import SessionLocal
from app.core.security import create_access_token
from app.core.time_utils import today_business
from app.main import app
from app.modules.auth.models import User, UserRole
from app.modules.bookings.models import Booking
from app.modules.fleet.models import Machine
from app.modules.jobs.models import Job
from app.modules.master.models import Service, Village
from fastapi.testclient import TestClient
from sqlalchemy import select


def _percentile(sorted_vals: list[float], pct: float) -> float:
    if not sorted_vals:
        return 0.0
    if len(sorted_vals) == 1:
        return sorted_vals[0]
    k = (len(sorted_vals) - 1) * (pct / 100.0)
    lo = int(k)
    hi = min(lo + 1, len(sorted_vals) - 1)
    frac = k - lo
    return sorted_vals[lo] * (1.0 - frac) + sorted_vals[hi] * frac


def run_perf_check(
    *, iterations: int = 5, client: TestClient | None = None, db_session: Any = None
) -> list[dict[str, Any]]:
    own_db = db_session is None
    db = db_session or SessionLocal()
    tc = client or TestClient(app)

    try:
        owner = db.scalar(select(User).where(User.role == UserRole.OWNER.value).limit(1))
        if owner is None:
            raise RuntimeError("No owner user found; run `python -m scripts.seed_showcase` first.")
        token = create_access_token(owner.id, owner.role)
        headers = {"Authorization": f"Bearer {token}"}

        pending_bk = db.scalar(select(Booking).where(Booking.status == "requested").limit(1))
        job = db.scalar(select(Job).limit(1))
        machine = db.scalar(select(Machine).limit(1))
        village = db.scalar(select(Village).where(Village.is_depot.is_(False)).limit(1))
        svc = db.scalar(select(Service).where(Service.code == "seed_drill").limit(1))
        tomorrow = today_business() + timedelta(days=1)
        start_iso = f"{tomorrow.isoformat()}T09:00:00+05:30"
        end_iso = f"{tomorrow.isoformat()}T11:00:00+05:30"

        endpoints: list[tuple[str, str, str, dict[str, Any] | None]] = [
            ("GET", "/api/v1/health", "health", None),
            ("GET", "/api/v1/dashboard/summary?period=today", "dashboard_summary", None),
            ("GET", "/api/v1/bookings/queue?limit=25", "bookings_queue", None),
            ("GET", "/api/v1/fairqueue/queue?limit=25", "fairqueue_queue", None),
            ("GET", "/api/v1/geo/villages", "geo_villages", None),
            ("GET", "/api/v1/geo/fleet", "geo_fleet", None),
            (
                "GET",
                f"/api/v1/geo/day-plan?date={tomorrow.isoformat()}&resource_id={machine.id}"
                if machine
                else "/api/v1/geo/meta",
                "geo_day_plan",
                None,
            ),
            (
                "GET",
                f"/api/v1/availability?service_id={svc.id}&start={start_iso}&end={end_iso}&village_id={village.id}"
                if (svc and village)
                else "/api/v1/services",
                "availability",
                None,
            ),
            ("GET", "/api/v1/agripulse/overview", "agripulse_overview", None),
            ("POST", "/api/v1/agripulse/plans/preview", "agripulse_plan_preview", {}),
            ("GET", "/api/v1/agripulse/maintenance/outlook", "agripulse_maintenance", None),
            (
                "GET",
                f"/api/v1/fieldproof/jobs/{job.id}" if job else "/api/v1/fieldproof/stats",
                "fieldproof_job_detail",
                None,
            ),
            ("GET", "/api/v1/invoices?limit=25", "invoices_list", None),
            ("GET", "/api/v1/activity?limit=25", "activity_feed", None),
            (
                "GET",
                f"/api/v1/bookings/{pending_bk.id}/impact"
                if pending_bk
                else "/api/v1/bookings?limit=10",
                "booking_impact",
                None,
            ),
        ]

        results: list[dict[str, Any]] = []
        # Warmup pass
        for method, path, _label, body in endpoints:
            if method == "GET":
                tc.get(path, headers=headers)
            else:
                tc.post(path, headers=headers, json=body)

        for method, path, label, body in endpoints:
            timings: list[float] = []
            last_status = 200
            for _ in range(iterations):
                t0 = time.perf_counter()
                resp = (
                    tc.get(path, headers=headers)
                    if method == "GET"
                    else tc.post(path, headers=headers, json=body)
                )
                elapsed_ms = (time.perf_counter() - t0) * 1000.0
                last_status = resp.status_code
                timings.append(elapsed_ms)
            timings.sort()
            results.append(
                {
                    "label": label,
                    "method": method,
                    "path": path.split("?")[0],
                    "status": last_status,
                    "p50_ms": round(statistics.median(timings), 2),
                    "p95_ms": round(_percentile(timings, 95.0), 2),
                }
            )
        return results
    finally:
        if own_db:
            db.close()


def main() -> None:
    parser = argparse.ArgumentParser(description="Dharti endpoint p50/p95 latency check")
    parser.add_argument("--iterations", type=int, default=5)
    args = parser.parse_args()

    rows = run_perf_check(iterations=args.iterations)
    print(f"\n{'Endpoint':<24} {'Status':<8} {'p50 (ms)':>10} {'p95 (ms)':>10} {'Target (<400ms)'}")
    print("-" * 72)
    for r in rows:
        ok = "PASS" if r["status"] < 400 and r["p95_ms"] < 400.0 else "WARN"
        print(f"{r['label']:<24} {r['status']:<8} {r['p50_ms']:>10.2f} {r['p95_ms']:>10.2f}   {ok}")


if __name__ == "__main__":
    main()
