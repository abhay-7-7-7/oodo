"""Pure pool-based capacity calculation with bottleneck identification."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass


@dataclass(frozen=True)
class CapacityResult:
    units: int
    bottleneck_pool: str | None
    pool_sizes: dict[str, int]
    effective_minutes: float
    avg_job_minutes: float
    travel_overhead_minutes: float
    efficiency: float
    capacity_acres_day: float
    committed_acres: float
    remaining_capacity_acres: float


def compute_daily_capacity(
    *,
    pool_sizes: Mapping[str, int],
    shift_hours: float,
    utilisation_factor: float,
    throughput_acres_per_hour: float,
    avg_job_minutes: float,
    travel_overhead_minutes: float,
    committed_acres: float = 0.0,
) -> CapacityResult:
    """Compute effective daily capacity in acres and identify the limiting resource pool.

    Formula:
      units = min(pool_sizes.values())
      effective_minutes = shift_hours * 60 * utilisation_factor
      efficiency = avg_job_minutes / (avg_job_minutes + travel_overhead_minutes)
      capacity_acres_day = units * effective_minutes * (throughput / 60) * efficiency
      remaining = max(0, capacity_acres_day - committed_acres)

    Complexity: O(P log P) where P = len(pool_sizes) (<= 3).
    """
    clean_pools = {str(k): max(0, int(v)) for k, v in pool_sizes.items()}
    if clean_pools:
        # Deterministic min selection: smallest count, tie-break alphabetically
        bottleneck_pool, units = min(clean_pools.items(), key=lambda kv: (kv[1], kv[0]))
    else:
        bottleneck_pool, units = None, 0

    eff_mins = max(0.0, float(shift_hours)) * 60.0 * max(0.0, min(1.0, float(utilisation_factor)))
    job_m = max(0.0, float(avg_job_minutes))
    travel_m = max(0.0, float(travel_overhead_minutes))
    denom = job_m + travel_m
    efficiency = (job_m / denom) if denom > 0 and job_m > 0 else 1.0
    rate_per_min = max(0.0, float(throughput_acres_per_hour)) / 60.0

    cap_day = round(units * eff_mins * rate_per_min * efficiency, 4)
    committed = round(max(0.0, float(committed_acres)), 4)
    remaining = round(max(0.0, cap_day - committed), 4)

    return CapacityResult(
        units=units,
        bottleneck_pool=bottleneck_pool,
        pool_sizes=clean_pools,
        effective_minutes=round(eff_mins, 2),
        avg_job_minutes=round(job_m, 2),
        travel_overhead_minutes=round(travel_m, 2),
        efficiency=round(efficiency, 4),
        capacity_acres_day=cap_day,
        committed_acres=committed,
        remaining_capacity_acres=remaining,
    )
