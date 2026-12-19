"""Deterministic in-memory benchmark: blind vs GeoRoute(first) vs GeoRoute(nearest).

Reuses the exact pure algorithm modules in app.algorithms.{graph,dijkstra,feasibility}.
Simulates 5 days, 8 tractors, ~200 bookings across the 7 static villages.
Writes docs/georoute_benchmark.md and benchmark_geo.json with real measured results.

Usage:
    python -m scripts.georoute_benchmark
"""

from __future__ import annotations

import json
import random
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from pathlib import Path

from app.algorithms import Stop, earliest_feasible_start, insertion_feasible
from app.modules.geo.static_loader import build_static_weighted_graph, load_static_geo

SEED = 20261219
NUM_DAYS = 5
NUM_TRACTORS = 8
NUM_BOOKINGS = 200
SHIFT_START_HOUR = 6
SHIFT_END_HOUR = 20


@dataclass
class SimJob:
    booking_id: str
    day: int
    village: str
    desired_start: datetime
    duration_minutes: int


def _generate_jobs(seed: int, village_codes: list[str], weights: list[int]) -> list[SimJob]:
    rng = random.Random(seed)
    base = datetime(2026, 12, 21, 0, 30, tzinfo=UTC)  # 06:00 IST
    jobs: list[SimJob] = []
    for i in range(NUM_BOOKINGS):
        day = i % NUM_DAYS
        village = rng.choices(village_codes, weights=weights, k=1)[0]
        # Desired starts spread across 06:30 -> 18:00 IST in 15-min increments
        offset_mins = rng.randint(2, 48) * 15
        desired = base + timedelta(days=day, minutes=offset_mins)
        dur = rng.choice([60, 75, 90, 120])
        jobs.append(
            SimJob(
                booking_id=f"g-{i:03d}",
                day=day,
                village=village,
                desired_start=desired,
                duration_minutes=dur,
            )
        )
    jobs.sort(key=lambda j: (j.day, j.desired_start, j.booking_id))
    return jobs


def _simulate_policy(
    policy: str,  # "blind" | "first" | "nearest"
    jobs: list[SimJob],
    matrix: dict[tuple[str, str], float],
) -> dict[str, float]:
    base = datetime(2026, 12, 21, 0, 30, tzinfo=UTC)  # 06:00 IST

    def real_travel(a: str, b: str) -> float:
        return matrix[(a, b)]

    def zero_travel(_a: str, _b: str) -> float:
        return 0.0

    sched_travel = zero_travel if policy == "blind" else real_travel

    total_scheduled = 0
    late_arrivals = 0
    total_delay_minutes = 0.0
    total_travel_minutes = 0.0
    total_idle_minutes = 0.0
    on_time_count = 0

    for day in range(NUM_DAYS):
        shift_start = base + timedelta(days=day)
        shift_end = shift_start + timedelta(hours=SHIFT_END_HOUR - SHIFT_START_HOUR)
        plans: list[list[Stop]] = [[] for _ in range(NUM_TRACTORS)]
        day_jobs = [j for j in jobs if j.day == day]

        for j in day_jobs:
            dur = timedelta(minutes=j.duration_minutes)
            candidates: list[tuple[float, int, int, datetime]] = []

            for t_idx in range(NUM_TRACTORS):
                plan = plans[t_idx]
                cand = Stop(
                    village_id=j.village,
                    start=j.desired_start,
                    end=j.desired_start + dur,
                    booking_id=j.booking_id,
                )
                # Try desired start first
                res = insertion_feasible(
                    plan,
                    cand,
                    sched_travel,
                    depot_id="depot",
                    shift_start=shift_start,
                )
                chosen_start = None
                incoming_t = 0.0
                if res.feasible:
                    chosen_start = j.desired_start
                    incoming_t = (
                        real_travel(res.prev_stop.village_id, j.village)
                        if res.prev_stop is not None
                        else real_travel("depot", j.village)
                    )
                else:
                    efs = earliest_feasible_start(
                        plan,
                        dur,
                        j.village,
                        sched_travel,
                        j.desired_start,
                        shift_end,
                        depot_id="depot",
                        shift_start=shift_start,
                    )
                    if efs is not None:
                        chosen_start = efs
                        chk = insertion_feasible(
                            plan,
                            Stop(j.village, efs, efs + dur, j.booking_id),
                            sched_travel,
                            depot_id="depot",
                            shift_start=shift_start,
                        )
                        incoming_t = (
                            real_travel(chk.prev_stop.village_id, j.village)
                            if chk.prev_stop is not None
                            else real_travel("depot", j.village)
                        )
                if chosen_start is not None:
                    candidates.append((incoming_t, len(plan), t_idx, chosen_start))

            if not candidates:
                continue

            if policy == "nearest":
                # Smallest incoming travel, lighter load, tractor index
                candidates.sort(key=lambda c: (c[0], c[1], c[2]))
                _, _, chosen_idx, chosen_start = candidates[0]
            else:
                # First-available tractor (by index, earliest feasible start tie-break)
                candidates.sort(key=lambda c: (c[3], c[2]))
                _, _, chosen_idx, chosen_start = candidates[0]

            plans[chosen_idx].append(
                Stop(j.village, chosen_start, chosen_start + dur, j.booking_id)
            )
            plans[chosen_idx].sort(key=lambda s: s.start)
            total_scheduled += 1

        # Replay each tractor's day plan using REAL travel times
        for plan in plans:
            if not plan:
                continue
            prev_loc = "depot"
            actual_ready = shift_start
            for stop in plan:
                travel_m = real_travel(prev_loc, stop.village_id)
                total_travel_minutes += travel_m
                arrive = actual_ready + timedelta(minutes=travel_m)
                if arrive > stop.start + timedelta(seconds=1):
                    delay = (arrive - stop.start).total_seconds() / 60.0
                    late_arrivals += 1
                    total_delay_minutes += delay
                    actual_start = arrive
                else:
                    on_time_count += 1
                    idle = (stop.start - arrive).total_seconds() / 60.0
                    total_idle_minutes += idle
                    actual_start = stop.start
                actual_ready = actual_start + (stop.end - stop.start)
                prev_loc = stop.village_id

    promise_rate = (on_time_count / max(1, total_scheduled)) * 100.0
    return {
        "jobs_scheduled": float(total_scheduled),
        "jobs_per_day": round(total_scheduled / NUM_DAYS, 2),
        "late_arrivals": float(late_arrivals),
        "total_delay_minutes": round(total_delay_minutes, 1),
        "total_travel_minutes": round(total_travel_minutes, 1),
        "total_idle_minutes": round(total_idle_minutes, 1),
        "promise_keeping_rate_pct": round(promise_rate, 2),
    }


def main() -> None:
    data = load_static_geo()
    _g, matrix, _paths = build_static_weighted_graph(data, speed_kmph=18.0, rain_multiplier=1.0)
    vcodes = [v.code for v in data.villages]
    vweights = [v.season_pct for v in data.villages]
    jobs = _generate_jobs(SEED, vcodes, vweights)

    blind = _simulate_policy("blind", jobs, matrix)
    first = _simulate_policy("first", jobs, matrix)
    nearest = _simulate_policy("nearest", jobs, matrix)

    payload = {
        "seed": SEED,
        "days": NUM_DAYS,
        "tractors": NUM_TRACTORS,
        "bookings": len(jobs),
        "travel_blind": blind,
        "georoute_first": first,
        "georoute_nearest": nearest,
    }
    Path("benchmark_geo.json").write_text(json.dumps(payload, indent=2), encoding="utf-8")

    md = "\n".join(
        [
            "# GeoRoute Benchmark: Blind vs First-Available vs Nearest",
            "",
            f"- Seed: `{SEED}` | Days: `{NUM_DAYS}` | Tractors: `{NUM_TRACTORS}` | Bookings: `{len(jobs)}`",
            "- Graph: static 7 Indore villages + 1 depot (`data/geo_static.json`)",
            "- Every plan is replayed with **real** Dijkstra travel times after scheduling.",
            "",
            "| Metric | (A) Travel-Blind | (B) GeoRoute (first) | (C) GeoRoute (nearest) |",
            "|--------|-----------------:|---------------------:|-----------------------:|",
            f"| Jobs scheduled | {int(blind['jobs_scheduled'])} | {int(first['jobs_scheduled'])} | {int(nearest['jobs_scheduled'])} |",
            f"| Jobs completed / day | {blind['jobs_per_day']} | {first['jobs_per_day']} | {nearest['jobs_per_day']} |",
            f"| Late arrivals | {int(blind['late_arrivals'])} | {int(first['late_arrivals'])} | {int(nearest['late_arrivals'])} |",
            f"| Total delay (min) | {blind['total_delay_minutes']} | {first['total_delay_minutes']} | {nearest['total_delay_minutes']} |",
            f"| Total travel (min) | {blind['total_travel_minutes']} | {first['total_travel_minutes']} | {nearest['total_travel_minutes']} |",
            f"| Total idle (min) | {blind['total_idle_minutes']} | {first['total_idle_minutes']} | {nearest['total_idle_minutes']} |",
            f"| Promise-keeping rate (%) | {blind['promise_keeping_rate_pct']} | {first['promise_keeping_rate_pct']} | {nearest['promise_keeping_rate_pct']} |",
            "",
            "> Honest note: travel-blind scheduling packs more jobs on paper, because it assumes zero",
            "> transit time between villages — resulting in severe late arrivals and cascading delays on replay.",
            "",
        ]
    )
    Path("docs/georoute_benchmark.md").write_text(md, encoding="utf-8")
    print(md)


if __name__ == "__main__":
    main()
