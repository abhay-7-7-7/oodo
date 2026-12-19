"""Pure fairness and distribution statistics helpers."""

from __future__ import annotations

import math


def jain_index(values: list[float]) -> float:
    """Compute Jain's fairness index: ``(sum x)^2 / (n * sum x^2)``.

    Returns 1.0 for empty input or when all values are 0.
    Always returns a value in [1/n, 1.0] for non-negative inputs.
    """
    n = len(values)
    if n == 0:
        return 1.0
    total = sum(values)
    sq_total = sum(x * x for x in values)
    if sq_total == 0.0:
        return 1.0
    return (total * total) / (n * sq_total)


def percentile(values: list[float], p: float) -> float:
    """Compute the ``p``-th percentile (0 <= p <= 100) using linear interpolation."""
    if not values:
        return 0.0
    if p <= 0.0:
        return float(min(values))
    if p >= 100.0:
        return float(max(values))
    ordered = sorted(float(v) for v in values)
    if len(ordered) == 1:
        return ordered[0]
    rank = (p / 100.0) * (len(ordered) - 1)
    lo = math.floor(rank)
    hi = math.ceil(rank)
    if lo == hi:
        return ordered[lo]
    frac = rank - lo
    return ordered[lo] + frac * (ordered[hi] - ordered[lo])
