"""Deterministic in-memory season simulator comparing FIFO vs FairQueue.

Reuses the exact scoring and ranking code from app.algorithms.
Writes docs/fairqueue_benchmark.md and benchmark.json with real measured results.

Usage:
    python -m scripts.fairqueue_benchmark
"""

from __future__ import annotations

import json
import random
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from pathlib import Path

from app.algorithms import (
    BookingInputs,
    FairQueueParams,
    FairQueueWeights,
    jain_index,
    percentile,
    rank_queue,
)

SEED = 20261219
NUM_FARMERS = 1200
NUM_DAYS = 20
TARGET_BOOKINGS = 600
TRACTOR_CAPACITY = 8
SLOTS_PER_TRACTOR_PER_DAY = 3  # ~3 jobs/tractor/day (morning, midday, afternoon)
DAILY_CAPACITY = TRACTOR_CAPACITY * SLOTS_PER_TRACTOR_PER_DAY  # 24 jobs/day


@dataclass
class SimBooking:
    booking_id: str
    farmer_id: int
    farm_acres: float
    group_id: int | None
    created_at: datetime
    deadline: datetime
    est_duration_minutes: int
    travel_minutes: float


def _generate_bookings(seed: int) -> list[SimBooking]:
    rng = random.Random(seed)
    start = datetime(2026, 11, 1, 6, 0, tzinfo=UTC)

    farmer_acres = {
        fid: round(rng.uniform(1.0, 4.5), 2)
        if rng.random() < 0.7
        else round(rng.uniform(5.5, 18.0), 2)
        for fid in range(NUM_FARMERS)
    }
    farmer_group = {fid: (fid % 20 if rng.random() < 0.35 else None) for fid in range(NUM_FARMERS)}

    bookings: list[SimBooking] = []
    # Front-loaded surge in days 1-12 so queue contention is realistic
    for i in range(TARGET_BOOKINGS):
        day = int(rng.triangular(0, NUM_DAYS - 4, 4))
        hour = rng.randint(6, 19)
        minute = rng.randint(0, 59)
        created = start + timedelta(days=day, hours=hour - 6, minutes=minute)
        # Repeat farmers occasionally so F factor differentiates fairly
        fid = rng.randrange(300) if rng.random() < 0.5 else rng.randrange(NUM_FARMERS)
        window_days = rng.choice([2, 3, 4, 5, 7, 10])
        deadline = created + timedelta(days=window_days)
        bookings.append(
            SimBooking(
                booking_id=f"sim-{i:04d}",
                farmer_id=fid,
                farm_acres=farmer_acres[fid],
                group_id=farmer_group[fid],
                created_at=created,
                deadline=deadline,
                est_duration_minutes=rng.choice([90, 120, 150, 180]),
                travel_minutes=round(rng.uniform(5.0, 65.0), 1),
            )
        )
    bookings.sort(key=lambda b: (b.created_at, b.booking_id))
    return bookings


def _simulate(policy: str, bookings: list[SimBooking]) -> dict[str, float]:
    start = datetime(2026, 11, 1, 6, 0, tzinfo=UTC)
    params = FairQueueParams()
    weights = FairQueueWeights()

    pending: list[SimBooking] = []
    arrivals_idx = 0
    served_by_farmer: dict[int, int] = {}
    waits_by_farmer: dict[int, list[float]] = {}
    all_waits: list[float] = []
    small_farmer_waits: list[float] = []
    deadline_misses = 0
    total_served = 0
    total_slots = 0

    # Run up to 35 days so all 600 bookings drain
    for day in range(35):
        day_end = start + timedelta(days=day + 1)
        if day < NUM_DAYS:
            total_slots += DAILY_CAPACITY
        while arrivals_idx < len(bookings) and bookings[arrivals_idx].created_at < day_end:
            pending.append(bookings[arrivals_idx])
            arrivals_idx += 1

        if not pending:
            continue

        if policy == "fifo":
            pending.sort(key=lambda b: (b.created_at, b.booking_id))
            chosen = pending[:DAILY_CAPACITY]
            chosen_ids = {b.booking_id for b in chosen}
        else:
            group_counts: dict[int, int] = {}
            for b in pending:
                if b.group_id is not None:
                    group_counts[b.group_id] = group_counts.get(b.group_id, 0) + 1
            inputs = [
                BookingInputs(
                    booking_id=b.booking_id,
                    created_at=b.created_at,
                    est_duration_minutes=b.est_duration_minutes,
                    deadline=b.deadline,
                    served_jobs_this_season=served_by_farmer.get(b.farmer_id, 0),
                    has_group=b.group_id is not None,
                    pending_group_count=group_counts.get(b.group_id, 0)
                    if b.group_id is not None
                    else 0,
                    nearest_travel_minutes=b.travel_minutes,
                )
                for b in pending
            ]
            ranked = rank_queue(inputs, params, weights, day_end)
            by_id = {b.booking_id: b for b in pending}
            chosen = [by_id[r.booking_id] for r in ranked[:DAILY_CAPACITY]]
            chosen_ids = {b.booking_id for b in chosen}

        pending = [b for b in pending if b.booking_id not in chosen_ids]
        for b in chosen:
            served_at = day_end
            wait_h = max(0.0, (served_at - b.created_at).total_seconds() / 3600.0)
            all_waits.append(wait_h)
            waits_by_farmer.setdefault(b.farmer_id, []).append(wait_h)
            served_by_farmer[b.farmer_id] = served_by_farmer.get(b.farmer_id, 0) + 1
            if b.farm_acres <= 5.0:
                small_farmer_waits.append(wait_h)
            if served_at > b.deadline:
                deadline_misses += 1
            total_served += 1

    per_farmer_mean_wait = [sum(ws) / len(ws) for ws in waits_by_farmer.values() if ws]
    utilisation = min(100.0, (total_served / max(1, total_slots)) * 100.0)
    return {
        "bookings_served": float(total_served),
        "mean_wait_hours": round(sum(all_waits) / max(1, len(all_waits)), 2),
        "p95_wait_hours": round(percentile(all_waits, 95.0), 2),
        "deadline_miss_rate_pct": round((deadline_misses / max(1, total_served)) * 100.0, 2),
        "jain_fairness_index": round(jain_index(per_farmer_mean_wait), 4),
        "small_farmer_mean_wait_hours": round(
            sum(small_farmer_waits) / max(1, len(small_farmer_waits)), 2
        ),
        "utilisation_pct": round(utilisation, 2),
    }


def main() -> None:
    bookings = _generate_bookings(SEED)
    fifo = _simulate("fifo", bookings)
    fq = _simulate("fairqueue", bookings)

    payload = {
        "seed": SEED,
        "farmers": NUM_FARMERS,
        "bookings": len(bookings),
        "days": NUM_DAYS,
        "tractors": TRACTOR_CAPACITY,
        "daily_capacity": DAILY_CAPACITY,
        "fifo": fifo,
        "fairqueue": fq,
    }
    Path("benchmark.json").write_text(json.dumps(payload, indent=2), encoding="utf-8")

    md_lines = [
        "# FairQueue Season Benchmark (FIFO vs FairQueue)",
        "",
        f"- Seed: `{SEED}`",
        f"- Farmers: `{NUM_FARMERS}` (70% small farmers <= 5 acres)",
        f"- Bookings: `{len(bookings)}` over `{NUM_DAYS}` days (front-loaded surge)",
        f"- Capacity: `{TRACTOR_CAPACITY}` tractors (`{DAILY_CAPACITY}` jobs/day)",
        "",
        "| Metric | FIFO | FairQueue | Notes |",
        "|--------|------|-----------|-------|",
        f"| Mean wait (h) | {fifo['mean_wait_hours']} | {fq['mean_wait_hours']} | Lower is better |",
        f"| P95 wait (h) | {fifo['p95_wait_hours']} | {fq['p95_wait_hours']} | Lower is better |",
        f"| Deadline-miss rate (%) | {fifo['deadline_miss_rate_pct']} | {fq['deadline_miss_rate_pct']} | Lower is better |",
        f"| Jain fairness index (wait) | {fifo['jain_fairness_index']} | {fq['jain_fairness_index']} | Higher is better (max 1.0) |",
        f"| Small-farmer mean wait (h) | {fifo['small_farmer_mean_wait_hours']} | {fq['small_farmer_mean_wait_hours']} | <= 5 acres; lower is better |",
        f"| Utilisation (%) | {fifo['utilisation_pct']} | {fq['utilisation_pct']} | Higher is better |",
        "",
        "> Honest note: both policies serve the exact same booking stream under identical capacity,",
        "> so trade-offs between deadline misses, tail wait (p95), and fairness appear directly above.",
        "",
    ]
    md = "\n".join(md_lines)
    Path("docs/fairqueue_benchmark.md").write_text(md, encoding="utf-8")
    print(md)


if __name__ == "__main__":
    main()
