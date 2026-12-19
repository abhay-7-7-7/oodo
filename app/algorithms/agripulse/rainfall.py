"""Pure rainfall accumulation, threshold-crossing, and sliding-window algorithms."""

from __future__ import annotations

from collections.abc import Sequence
from decimal import Decimal


def cumulative(series: Sequence[float | Decimal]) -> list[float]:
    """Build monotonic prefix-sum cumulative rainfall totals from daily observations.

    Negative inputs are clamped to 0.0.
    Complexity: O(n) time, O(n) space.
    """
    out: list[float] = []
    running = 0.0
    for val in series:
        running += max(0.0, float(val))
        out.append(round(running, 4))
    return out


def first_crossing_index(cum: Sequence[float], threshold: float) -> int | None:
    """Return smallest index i where cum[i] >= threshold via binary search, or None.

    Requires ``cum`` to be monotonically non-decreasing (as produced by ``cumulative``).
    Complexity: O(log n) time, O(1) space.
    """
    if not cum:
        return None
    if cum[-1] < threshold:
        return None
    lo = 0
    hi = len(cum) - 1
    ans: int | None = None
    while lo <= hi:
        mid = (lo + hi) // 2
        if cum[mid] >= threshold:
            ans = mid
            hi = mid - 1
        else:
            lo = mid + 1
    return ans


def project_crossing(
    cum_now: float,
    forecast_daily: Sequence[float | Decimal],
    threshold: float,
) -> int | None:
    """Project day offset (1..len(forecast_daily)) when cumulative rainfall reaches threshold.

    Returns 0 if ``cum_now >= threshold`` already, 1..len(forecast_daily) if forecast pushes
    cumulative total to >= threshold on that 1-based future day, or None if unreachable.
    Complexity: O(k) time, O(1) space where k = len(forecast_daily).
    """
    running = max(0.0, float(cum_now))
    if running >= threshold:
        return 0
    for idx, val in enumerate(forecast_daily, start=1):
        running += max(0.0, float(val))
        if running >= threshold:
            return idx
    return None


def rolling_sum(series: Sequence[float | Decimal], window: int) -> list[float]:
    """Compute sliding-window sum for each day i over [max(0, i-window+1)..i].

    Complexity: O(n) time, O(n) space.
    """
    if window <= 0:
        raise ValueError("window must be >= 1")
    out: list[float] = []
    running = 0.0
    vals = [max(0.0, float(x)) for x in series]
    for idx, v in enumerate(vals):
        running += v
        if idx >= window:
            running -= vals[idx - window]
        out.append(round(running, 4))
    return out


def detect_crossing(cum_before: float, cum_after: float, threshold: float) -> bool:
    """Return True iff cumulative rainfall transitioned from < threshold to >= threshold.

    Fires at most once across a monotonic cumulative series.
    Complexity: O(1) time and space.
    """
    return float(cum_before) < float(threshold) <= float(cum_after)
