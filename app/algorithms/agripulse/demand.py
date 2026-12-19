"""Pure transparent demand estimation formulas for AgriPulse."""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from datetime import date, timedelta
from decimal import Decimal


@dataclass(frozen=True)
class DailyDemandPoint:
    day: date
    day_offset: int
    known_acres: float
    expected_additional_acres: float
    total_demand_acres: float


@dataclass(frozen=True)
class DemandEstimateResult:
    registered_acres: float
    served_acres: float
    booked_acres: float
    potential_acres: float
    adoption_rate: float
    expected_total_acres: float
    daily: list[DailyDemandPoint]


def validate_profile(profile: Sequence[float | Decimal]) -> list[float]:
    """Validate daily demand profile weights are non-negative and sum to 1.0 (tol 1e-4).

    Complexity: O(D) where D = len(profile).
    """
    if not profile:
        raise ValueError("daily_profile cannot be empty")
    vals = [float(x) for x in profile]
    if any(v < 0.0 for v in vals):
        raise ValueError("daily_profile entries must be non-negative")
    total = sum(vals)
    if abs(total - 1.0) > 1e-4:
        raise ValueError(f"daily_profile must sum to 1.0 (got {total:.6f})")
    return vals


def estimate_demand(
    *,
    field_areas: Sequence[float | Decimal],
    served_acres: float | Decimal,
    booked_acres: float | Decimal,
    adoption_rate: float | Decimal,
    daily_profile: Sequence[float | Decimal],
    window_start: date,
    known_by_day: Mapping[date, float | Decimal] | None = None,
) -> DemandEstimateResult:
    """Estimate daily known vs expected additional demand for a village and rule.

    Formula:
      potential_acres = max(0, sum(field_areas) - served_acres - booked_acres)
      expected_total  = potential_acres * adoption_rate
      expected_day[d] = expected_total * profile[d]
      demand_day[d]   = known_by_day[d] + expected_day[d]

    Complexity: O(F + D) where F = len(field_areas), D = len(daily_profile).
    """
    rate = float(adoption_rate)
    if not (0.0 <= rate <= 1.0):
        raise ValueError("adoption_rate must be between 0.0 and 1.0")
    weights = validate_profile(daily_profile)

    registered = round(sum(max(0.0, float(a)) for a in field_areas), 4)
    served = max(0.0, float(served_acres))
    booked = max(0.0, float(booked_acres))
    potential = round(max(0.0, registered - served - booked), 4)
    expected_total = round(potential * rate, 4)
    known_map = known_by_day or {}

    daily: list[DailyDemandPoint] = []
    for offset, w in enumerate(weights):
        day = window_start + timedelta(days=offset)
        known_d = round(max(0.0, float(known_map.get(day, 0.0))), 4)
        exp_d = round(expected_total * w, 4)
        daily.append(
            DailyDemandPoint(
                day=day,
                day_offset=offset,
                known_acres=known_d,
                expected_additional_acres=exp_d,
                total_demand_acres=round(known_d + exp_d, 4),
            )
        )

    return DemandEstimateResult(
        registered_acres=registered,
        served_acres=round(served, 4),
        booked_acres=round(booked, 4),
        potential_acres=potential,
        adoption_rate=round(rate, 4),
        expected_total_acres=expected_total,
        daily=daily,
    )


def compute_follow_up_demand(
    *,
    primary_daily: Sequence[DailyDemandPoint],
    follow_up_area_pct: float | Decimal,
    lag_days: int = 2,
) -> dict[date, float]:
    """Project follow-up demand (e.g. straw reaper after combine) lagged by 1-7 days.

    Complexity: O(D) where D = len(primary_daily).
    """
    if not (1 <= lag_days <= 7):
        raise ValueError("lag_days must be between 1 and 7")
    pct = float(follow_up_area_pct)
    if pct < 0.0:
        raise ValueError("follow_up_area_pct must be >= 0")
    out: dict[date, float] = {}
    for pt in primary_daily:
        target_day = pt.day + timedelta(days=lag_days)
        add = round(pt.total_demand_acres * pct, 4)
        if add > 0:
            out[target_day] = round(out.get(target_day, 0.0) + add, 4)
    return out
