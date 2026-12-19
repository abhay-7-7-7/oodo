"""Pure datetime-based travel-feasibility algorithms using binary search (bisect).

Zero FastAPI, SQLAlchemy, or database imports.
"""

from __future__ import annotations

import math
from bisect import bisect_right
from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Any

TravelFn = Callable[[Any, Any], float]


@dataclass(frozen=True)
class Stop:
    village_id: Any
    start: datetime
    end: datetime
    booking_id: str | None = None


@dataclass(frozen=True)
class LegViolation:
    from_village: Any
    to_village: Any
    from_booking_id: str | None
    to_booking_id: str | None
    needed_minutes: float
    available_minutes: float
    direction: str  # "from_previous" | "to_next" | "overlap"


@dataclass(frozen=True)
class InsertionResult:
    feasible: bool
    violation: LegViolation | None = None
    prev_stop: Stop | None = None
    next_stop: Stop | None = None
    needed_from_prev: float = 0.0
    available_from_prev: float = 0.0
    needed_to_next: float | None = None
    available_to_next: float | None = None


def _round_up_5min(dt: datetime) -> datetime:
    """Round ``dt`` upward to the nearest 5-minute boundary."""
    epoch_seconds = dt.timestamp()
    step = 300.0
    # Avoid floating-point overshoot when already on exact 5-min boundary
    remainder = epoch_seconds % step
    if remainder < 1e-6 or (step - remainder) < 1e-6:
        return (
            dt.replace(second=0, microsecond=0)
            if remainder < 1e-6
            else (dt + timedelta(seconds=step - remainder)).replace(second=0, microsecond=0)
        )
    return (dt + timedelta(seconds=step - remainder)).replace(second=0, microsecond=0)


def find_neighbors(
    existing_stops_sorted: list[Stop], candidate_start: datetime
) -> tuple[Stop | None, Stop | None]:
    """Find previous and next stops by binary search (``bisect_right``).

    Complexity: O(log n) time, O(1) space.
    ``existing_stops_sorted`` must be sorted ascending by ``stop.start``.
    """
    starts = [s.start for s in existing_stops_sorted]
    idx = bisect_right(starts, candidate_start)
    prev_stop = existing_stops_sorted[idx - 1] if idx > 0 else None
    next_stop = existing_stops_sorted[idx] if idx < len(existing_stops_sorted) else None
    return prev_stop, next_stop


def insertion_feasible(
    existing_stops_sorted: list[Stop],
    candidate: Stop,
    travel: TravelFn,
    *,
    depot_id: Any = None,
    shift_start: datetime | None = None,
) -> InsertionResult:
    """Check if ``candidate`` can be inserted into a sorted day plan without overlap or travel violation.

    Uses binary search (``bisect``) to locate the immediate predecessor and successor in O(log n).
    """
    prev_stop, next_stop = find_neighbors(existing_stops_sorted, candidate.start)

    # Check direct overlap against predecessor
    if prev_stop is not None and prev_stop.end > candidate.start:
        return InsertionResult(
            feasible=False,
            violation=LegViolation(
                from_village=prev_stop.village_id,
                to_village=candidate.village_id,
                from_booking_id=prev_stop.booking_id,
                to_booking_id=candidate.booking_id,
                needed_minutes=0.0,
                available_minutes=(candidate.start - prev_stop.end).total_seconds() / 60.0,
                direction="overlap",
            ),
            prev_stop=prev_stop,
            next_stop=next_stop,
        )

    # Check direct overlap against successor
    if next_stop is not None and candidate.end > next_stop.start:
        return InsertionResult(
            feasible=False,
            violation=LegViolation(
                from_village=candidate.village_id,
                to_village=next_stop.village_id,
                from_booking_id=candidate.booking_id,
                to_booking_id=next_stop.booking_id,
                needed_minutes=0.0,
                available_minutes=(next_stop.start - candidate.end).total_seconds() / 60.0,
                direction="overlap",
            ),
            prev_stop=prev_stop,
            next_stop=next_stop,
        )

    # Check incoming leg: previous stop (or depot at shift_start) -> candidate
    needed_prev = 0.0
    avail_prev = math.inf
    if prev_stop is not None:
        needed_prev = max(0.0, float(travel(prev_stop.village_id, candidate.village_id)))
        avail_prev = (candidate.start - prev_stop.end).total_seconds() / 60.0
        if avail_prev + 1e-6 < needed_prev:
            return InsertionResult(
                feasible=False,
                violation=LegViolation(
                    from_village=prev_stop.village_id,
                    to_village=candidate.village_id,
                    from_booking_id=prev_stop.booking_id,
                    to_booking_id=candidate.booking_id,
                    needed_minutes=round(needed_prev, 2),
                    available_minutes=round(avail_prev, 2),
                    direction="from_previous",
                ),
                prev_stop=prev_stop,
                next_stop=next_stop,
                needed_from_prev=needed_prev,
                available_from_prev=avail_prev,
            )
    elif depot_id is not None and shift_start is not None:
        needed_prev = max(0.0, float(travel(depot_id, candidate.village_id)))
        avail_prev = (candidate.start - shift_start).total_seconds() / 60.0
        if avail_prev + 1e-6 < needed_prev:
            return InsertionResult(
                feasible=False,
                violation=LegViolation(
                    from_village=depot_id,
                    to_village=candidate.village_id,
                    from_booking_id=None,
                    to_booking_id=candidate.booking_id,
                    needed_minutes=round(needed_prev, 2),
                    available_minutes=round(avail_prev, 2),
                    direction="from_previous",
                ),
                prev_stop=None,
                next_stop=next_stop,
                needed_from_prev=needed_prev,
                available_from_prev=avail_prev,
            )

    # Check outgoing leg: candidate -> next stop
    needed_next: float | None = None
    avail_next: float | None = None
    if next_stop is not None:
        needed_next = max(0.0, float(travel(candidate.village_id, next_stop.village_id)))
        avail_next = (next_stop.start - candidate.end).total_seconds() / 60.0
        if avail_next + 1e-6 < needed_next:
            return InsertionResult(
                feasible=False,
                violation=LegViolation(
                    from_village=candidate.village_id,
                    to_village=next_stop.village_id,
                    from_booking_id=candidate.booking_id,
                    to_booking_id=next_stop.booking_id,
                    needed_minutes=round(needed_next, 2),
                    available_minutes=round(avail_next, 2),
                    direction="to_next",
                ),
                prev_stop=prev_stop,
                next_stop=next_stop,
                needed_from_prev=needed_prev,
                available_from_prev=avail_prev,
                needed_to_next=needed_next,
                available_to_next=avail_next,
            )

    return InsertionResult(
        feasible=True,
        prev_stop=prev_stop,
        next_stop=next_stop,
        needed_from_prev=needed_prev,
        available_from_prev=avail_prev,
        needed_to_next=needed_next,
        available_to_next=avail_next,
    )


def earliest_feasible_start(
    existing_stops_sorted: list[Stop],
    candidate_duration: timedelta,
    village: Any,
    travel: TravelFn,
    not_before: datetime,
    shift_end: datetime,
    *,
    depot_id: Any = None,
    shift_start: datetime | None = None,
) -> datetime | None:
    """Return earliest feasible start (rounded up to 5-minute granularity), or ``None``.

    Complexity: O(n log n) worst case across candidate gaps.
    """
    t = _round_up_5min(not_before)
    while t + candidate_duration <= shift_end:
        cand = Stop(village_id=village, start=t, end=t + candidate_duration)
        res = insertion_feasible(
            existing_stops_sorted,
            cand,
            travel,
            depot_id=depot_id,
            shift_start=shift_start,
        )
        if res.feasible:
            return t
        # Jump directly to the next promising 5-minute mark
        assert res.violation is not None
        if res.violation.direction == "overlap":
            if res.prev_stop is not None and res.prev_stop.end > t:
                needed_jump = max(0.0, float(travel(res.prev_stop.village_id, village)))
                nxt = res.prev_stop.end + timedelta(minutes=needed_jump)
            elif res.next_stop is not None:
                needed_jump = max(0.0, float(travel(res.next_stop.village_id, village)))
                nxt = res.next_stop.end + timedelta(minutes=needed_jump)
            else:
                nxt = t + timedelta(minutes=5)
        elif res.violation.direction == "from_previous":
            if res.prev_stop is not None:
                nxt = res.prev_stop.end + timedelta(minutes=res.needed_from_prev)
            elif shift_start is not None:
                nxt = shift_start + timedelta(minutes=res.needed_from_prev)
            else:
                nxt = t + timedelta(minutes=5)
        else:  # to_next: must go after next_stop
            if res.next_stop is not None:
                needed_after = max(0.0, float(travel(res.next_stop.village_id, village)))
                nxt = res.next_stop.end + timedelta(minutes=needed_after)
            else:
                nxt = t + timedelta(minutes=5)
        nxt_rounded = _round_up_5min(nxt)
        t = nxt_rounded if nxt_rounded > t else t + timedelta(minutes=5)
    return None


def validate_day_plan(
    stops: list[Stop],
    travel: TravelFn,
    *,
    depot_id: Any = None,
    shift_start: datetime | None = None,
) -> list[LegViolation]:
    """Validate every consecutive leg of a day plan and return all violations.

    Complexity: O(n log n) (sorts stops by start, then scans once).
    """
    ordered = sorted(stops, key=lambda s: (s.start, s.end))
    violations: list[LegViolation] = []
    if not ordered:
        return violations

    if depot_id is not None and shift_start is not None:
        first = ordered[0]
        needed = max(0.0, float(travel(depot_id, first.village_id)))
        avail = (first.start - shift_start).total_seconds() / 60.0
        if avail + 1e-6 < needed:
            violations.append(
                LegViolation(
                    from_village=depot_id,
                    to_village=first.village_id,
                    from_booking_id=None,
                    to_booking_id=first.booking_id,
                    needed_minutes=round(needed, 2),
                    available_minutes=round(avail, 2),
                    direction="from_previous",
                )
            )

    for i in range(len(ordered) - 1):
        a, b = ordered[i], ordered[i + 1]
        avail = (b.start - a.end).total_seconds() / 60.0
        if avail < -1e-6:
            violations.append(
                LegViolation(
                    from_village=a.village_id,
                    to_village=b.village_id,
                    from_booking_id=a.booking_id,
                    to_booking_id=b.booking_id,
                    needed_minutes=0.0,
                    available_minutes=round(avail, 2),
                    direction="overlap",
                )
            )
            continue
        needed = max(0.0, float(travel(a.village_id, b.village_id)))
        if avail + 1e-6 < needed:
            violations.append(
                LegViolation(
                    from_village=a.village_id,
                    to_village=b.village_id,
                    from_booking_id=a.booking_id,
                    to_booking_id=b.booking_id,
                    needed_minutes=round(needed, 2),
                    available_minutes=round(avail, 2),
                    direction="from_previous",
                )
            )
    return violations
