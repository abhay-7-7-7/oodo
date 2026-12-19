"""Pure rule-based maintenance outlook metrics (no ML, transparent thresholds)."""

from __future__ import annotations

import math
from collections.abc import Sequence
from datetime import date, timedelta


def hours_to_service(
    *,
    engine_hours: float,
    last_service_at_hours: float,
    service_interval_hours: float,
) -> float:
    """Return engine hours remaining until next scheduled service (negative if overdue).

    Complexity: O(1).
    """
    next_due = float(last_service_at_hours) + float(service_interval_hours)
    return round(next_due - float(engine_hours), 2)


def projected_crossing_date(
    *,
    hours_remaining: float,
    projected_daily_hours: float,
    start_date: date,
) -> date | None:
    """Project date when machine reaches 0 remaining service hours.

    Monotonic non-decreasing in ``hours_remaining``. Returns ``start_date`` if already
    <= 0 hours remaining, or None if ``projected_daily_hours <= 0``.
    Complexity: O(1).
    """
    rem = float(hours_remaining)
    if rem <= 0.0:
        return start_date
    daily = float(projected_daily_hours)
    if daily <= 0.0:
        return None
    days_until = math.ceil(rem / daily)
    return start_date + timedelta(days=days_until)


def mtbf(breakdown_hours_list: Sequence[float]) -> float | None:
    """Compute Mean Time Between Failures (in engine hours) from >= 3 breakdown readings.

    Returns None when fewer than 3 events exist (insufficient data).
    Complexity: O(k log k) where k = len(breakdown_hours_list).
    """
    if len(breakdown_hours_list) < 3:
        return None
    pts = sorted(float(h) for h in breakdown_hours_list)
    span = max(0.0, pts[-1] - pts[0])
    return round(span / (len(pts) - 1), 2)


def risk_level(
    *,
    hours_remaining: float,
    service_interval_hours: float,
    projected_crossing: date | None,
    window_end: date | None,
    breakdowns_90d: int,
) -> tuple[str, str]:
    """Classify machine maintenance risk via explicit documented rules.

    Thresholds:
      - high: already overdue, OR projected to cross service-due inside window_end,
              OR >= 2 breakdowns in past 90 days.
      - medium: within 25% of service_interval_hours OR 1 breakdown in past 90 days.
      - low: otherwise.

    Complexity: O(1).
    """
    if hours_remaining <= 0:
        return (
            "high",
            f"Service overdue by {abs(hours_remaining):.1f} engine hours.",
        )
    if (
        projected_crossing is not None
        and window_end is not None
        and projected_crossing <= window_end
    ):
        return (
            "high",
            f"Projected to reach service-due on {projected_crossing.isoformat()} inside planning window.",
        )
    if breakdowns_90d >= 2:
        return (
            "high",
            f"{breakdowns_90d} breakdowns logged in the past 90 days (>= 2 threshold).",
        )

    quarter_interval = 0.25 * max(0.0, float(service_interval_hours))
    if service_interval_hours > 0 and hours_remaining <= quarter_interval:
        return (
            "medium",
            f"Only {hours_remaining:.1f} h remaining (within 25% of {service_interval_hours:.0f} h interval).",
        )
    if breakdowns_90d == 1:
        return ("medium", "1 breakdown logged in the past 90 days.")

    return (
        "low",
        f"{hours_remaining:.1f} h until service and 0 recent breakdowns.",
    )
