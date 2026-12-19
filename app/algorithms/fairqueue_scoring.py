"""Pure, stateless FairQueue scoring and ranking functions (zero DB/web dependencies)."""

from __future__ import annotations

import math
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any

from app.algorithms.indexed_heap import IndexedMaxHeap, PriorityKey

WEIGHT_SUM_TOLERANCE = 1e-9


@dataclass(frozen=True)
class FairQueueWeights:
    U: float = 0.30
    W: float = 0.25
    F: float = 0.20
    G: float = 0.15
    D: float = 0.10

    def as_dict(self) -> dict[str, float]:
        return {"U": self.U, "W": self.W, "F": self.F, "G": self.G, "D": self.D}

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> FairQueueWeights:
        return cls(
            U=float(data.get("U", 0.30)),
            W=float(data.get("W", 0.25)),
            F=float(data.get("F", 0.20)),
            G=float(data.get("G", 0.15)),
            D=float(data.get("D", 0.10)),
        )


@dataclass(frozen=True)
class FairQueueParams:
    l_max_hours: float = 168.0  # 7 days
    w_max_hours: float = 72.0  # 3 days
    g_min_size: int = 5
    g_ref: int = 20
    d_max_minutes: float = 180.0
    starvation_hours: float = 96.0
    max_overrides_per_day: int = 3
    monsoon_start_month: int = 6
    monsoon_start_day: int = 1
    monsoon_end_month: int = 10
    monsoon_end_day: int = 31
    winter_start_month: int = 11
    winter_start_day: int = 1
    winter_end_month: int = 3
    winter_end_day: int = 31
    fixed_provider: bool = False

    def as_dict(self) -> dict[str, Any]:
        return {
            "l_max_hours": self.l_max_hours,
            "w_max_hours": self.w_max_hours,
            "g_min_size": self.g_min_size,
            "g_ref": self.g_ref,
            "d_max_minutes": self.d_max_minutes,
            "starvation_hours": self.starvation_hours,
            "max_overrides_per_day": self.max_overrides_per_day,
            "monsoon_start_month": self.monsoon_start_month,
            "monsoon_start_day": self.monsoon_start_day,
            "monsoon_end_month": self.monsoon_end_month,
            "monsoon_end_day": self.monsoon_end_day,
            "winter_start_month": self.winter_start_month,
            "winter_start_day": self.winter_start_day,
            "winter_end_month": self.winter_end_month,
            "winter_end_day": self.winter_end_day,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any], *, fixed_provider: bool = False) -> FairQueueParams:
        return cls(
            l_max_hours=float(data.get("l_max_hours", 168.0)),
            w_max_hours=float(data.get("w_max_hours", 72.0)),
            g_min_size=int(data.get("g_min_size", 5)),
            g_ref=int(data.get("g_ref", 20)),
            d_max_minutes=float(data.get("d_max_minutes", 180.0)),
            starvation_hours=float(data.get("starvation_hours", 96.0)),
            max_overrides_per_day=int(data.get("max_overrides_per_day", 3)),
            monsoon_start_month=int(data.get("monsoon_start_month", 6)),
            monsoon_start_day=int(data.get("monsoon_start_day", 1)),
            monsoon_end_month=int(data.get("monsoon_end_month", 10)),
            monsoon_end_day=int(data.get("monsoon_end_day", 31)),
            winter_start_month=int(data.get("winter_start_month", 11)),
            winter_start_day=int(data.get("winter_start_day", 1)),
            winter_end_month=int(data.get("winter_end_month", 3)),
            winter_end_day=int(data.get("winter_end_day", 31)),
            fixed_provider=fixed_provider,
        )


@dataclass(frozen=True)
class BookingInputs:
    booking_id: str
    created_at: datetime
    est_duration_minutes: int
    deadline: datetime | None
    served_jobs_this_season: int
    has_group: bool
    pending_group_count: int
    nearest_travel_minutes: float | None


@dataclass(frozen=True)
class FactorDetail:
    raw: float | None
    normalised: float
    weight: float
    contribution: float

    def as_dict(self) -> dict[str, float | None]:
        return {
            "raw": round(self.raw, 4) if self.raw is not None else None,
            "normalised": round(self.normalised, 6),
            "weight": round(self.weight, 6),
            "contribution": round(self.contribution, 6),
        }


FactorBreakdown = dict[str, FactorDetail]


@dataclass(frozen=True)
class OverrideInfo:
    override_id: str
    action: str  # "pin_top" | "demote"
    reason: str
    created_by: str
    created_at: datetime
    expires_at: datetime | None = None

    def is_active_at(self, now: datetime) -> bool:
        return self.expires_at is None or self.expires_at > now


@dataclass(frozen=True)
class RankedEntry:
    booking_id: str
    rank: int
    score: float
    created_at: datetime
    factors: FactorBreakdown
    flags: dict[str, Any] = field(default_factory=dict)
    override: OverrideInfo | None = None
    wait_hours: float = 0.0
    laxity_hours: float | None = None
    served_jobs: int = 0
    explanation: str = ""
    explanation_hi: str = ""


def clamp(value: float, low: float = 0.0, high: float = 1.0) -> float:
    if value < low:
        return low
    if value > high:
        return high
    return value


def validate_weights(weights: FairQueueWeights) -> None:
    vals = weights.as_dict()
    for name, w in vals.items():
        if not math.isfinite(w) or w < 0.0:
            raise ValueError(f"Weight '{name}' must be a finite non-negative number, got {w}")
    total = sum(vals.values())
    if abs(total - 1.0) > WEIGHT_SUM_TOLERANCE:
        raise ValueError(f"Weights must sum to 1.0 (got {total:.12f})")


def normalise_urgency(
    deadline: datetime | None,
    now: datetime,
    est_duration_minutes: int,
    l_max_hours: float,
) -> tuple[float | None, float, bool]:
    """Return ``(laxity_hours, urgency_norm, at_risk)``."""
    if deadline is None:
        return None, 0.0, False
    est_hours = max(0.0, float(est_duration_minutes) / 60.0)
    laxity_hours = (deadline - now).total_seconds() / 3600.0 - est_hours
    if laxity_hours <= 0.0:
        return laxity_hours, 1.0, True
    if l_max_hours <= 0.0:
        return laxity_hours, 1.0, False
    norm = 1.0 - clamp(laxity_hours / l_max_hours, 0.0, 1.0)
    return laxity_hours, norm, False


def normalise_waiting(
    created_at: datetime,
    now: datetime,
    w_max_hours: float,
) -> tuple[float, float]:
    """Return ``(wait_hours, waiting_norm)``."""
    wait_hours = max(0.0, (now - created_at).total_seconds() / 3600.0)
    if w_max_hours <= 0.0:
        return wait_hours, 1.0 if wait_hours > 0 else 0.0
    return wait_hours, clamp(wait_hours / w_max_hours, 0.0, 1.0)


def normalise_fairness(served_jobs: int) -> tuple[float, float]:
    """Return ``(served_jobs, 1 / (1 + served_jobs))``."""
    s = max(0, int(served_jobs))
    return float(s), 1.0 / (1.0 + s)


def normalise_group(
    has_group: bool,
    pending_group_count: int,
    g_min_size: int,
    g_ref: int,
) -> tuple[float, float]:
    """Return ``(count, group_norm)``. Zero below ``g_min_size`` to prevent gaming."""
    count = max(0, int(pending_group_count)) if has_group else 0
    if not has_group or count < g_min_size:
        return float(count), 0.0
    if g_ref <= 0:
        return float(count), 1.0
    return float(count), clamp(count / float(g_ref), 0.0, 1.0)


def normalise_distance(
    nearest_travel_minutes: float | None,
    d_max_minutes: float,
    *,
    fixed_provider: bool = False,
) -> tuple[float | None, float]:
    """Return ``(nearest_minutes, distance_norm)``. Neutral 0.5 when fixed provider is active."""
    if fixed_provider:
        return nearest_travel_minutes, 0.5
    if nearest_travel_minutes is None:
        return None, 0.5
    raw = max(0.0, float(nearest_travel_minutes))
    if d_max_minutes <= 0.0:
        return raw, 0.0
    return raw, 1.0 - clamp(raw / d_max_minutes, 0.0, 1.0)


def score_booking(
    inputs: BookingInputs,
    params: FairQueueParams,
    weights: FairQueueWeights,
    now: datetime,
) -> tuple[float, FactorBreakdown, dict[str, bool], float, float | None]:
    """Score one booking purely from its inputs, returning breakdown, flags, wait, laxity."""
    validate_weights(weights)
    laxity_hours, u_norm, at_risk = normalise_urgency(
        inputs.deadline, now, inputs.est_duration_minutes, params.l_max_hours
    )
    wait_hours, w_norm = normalise_waiting(inputs.created_at, now, params.w_max_hours)
    f_raw, f_norm = normalise_fairness(inputs.served_jobs_this_season)
    g_raw, g_norm = normalise_group(
        inputs.has_group, inputs.pending_group_count, params.g_min_size, params.g_ref
    )
    d_raw, d_norm = normalise_distance(
        inputs.nearest_travel_minutes,
        params.d_max_minutes,
        fixed_provider=params.fixed_provider,
    )

    starvation = wait_hours > params.starvation_hours
    breakdown: FactorBreakdown = {
        "U": FactorDetail(laxity_hours, u_norm, weights.U, weights.U * u_norm),
        "W": FactorDetail(wait_hours, w_norm, weights.W, weights.W * w_norm),
        "F": FactorDetail(f_raw, f_norm, weights.F, weights.F * f_norm),
        "G": FactorDetail(g_raw, g_norm, weights.G, weights.G * g_norm),
        "D": FactorDetail(d_raw, d_norm, weights.D, weights.D * d_norm),
    }
    total = clamp(sum(fd.contribution for fd in breakdown.values()), 0.0, 1.0)
    flags = {
        "at_risk": at_risk,
        "starvation_guard": starvation,
    }
    return total, breakdown, flags, wait_hours, laxity_hours


def explain_entry(
    *,
    rank: int,
    wait_hours: float,
    laxity_hours: float | None,
    urgency_norm: float,
    served_jobs: int,
    at_risk: bool,
    starvation_guard: bool,
    override: OverrideInfo | None,
) -> tuple[str, str]:
    """Generate human-readable English and Hindi explanations for a ranked queue entry."""
    parts_en: list[str] = []
    parts_hi: list[str] = []

    if override is not None:
        if override.action == "pin_top":
            parts_en.append(f"pinned to top ({override.reason})")
            parts_hi.append(f"शीर्ष पर पिन किया गया ({override.reason})")
        elif override.action == "demote":
            parts_en.append(f"demoted ({override.reason})")
            parts_hi.append(f"नीचे खिसकाया गया ({override.reason})")

    if starvation_guard:
        parts_en.append(f"starvation guard active (waiting {int(round(wait_hours))} h)")
        parts_hi.append(f"प्रतीक्षा सीमा पार ({int(round(wait_hours))} घंटे)")

    if laxity_hours is not None:
        if at_risk:
            parts_en.append(f"deadline at risk (urgency {urgency_norm:.2f})")
            parts_hi.append(f"समय-सीमा जोखिम में (तातकालिकता {urgency_norm:.2f})")
        else:
            days = laxity_hours / 24.0
            if days >= 1.0:
                parts_en.append(f"window closes in {days:.1f} days (urgency {urgency_norm:.2f})")
                parts_hi.append(f"समय-सीमा {days:.1f} दिन में समाप्त (तातकालिकता {urgency_norm:.2f})")
            else:
                parts_en.append(
                    f"window closes in {laxity_hours:.0f} h (urgency {urgency_norm:.2f})"
                )
                parts_hi.append(
                    f"समय-सीमा {laxity_hours:.0f} घंटे में समाप्त (तातकालिकता {urgency_norm:.2f})"
                )

    parts_en.append(f"waiting {int(round(wait_hours))} h")
    parts_hi.append(f"प्रतीक्षा {int(round(wait_hours))} घंटे")

    if served_jobs == 0:
        parts_en.append("first job this season")
        parts_hi.append("इस सीजन का पहला काम")
    else:
        parts_en.append(f"{served_jobs} job(s) served this season")
        parts_hi.append(f"इस सीजन में {served_jobs} काम पूर्ण")

    en = f"Rank {rank}: " + ", ".join(parts_en)
    hi = f"रैंक {rank}: " + ", ".join(parts_hi)
    return en, hi


def rank_queue(
    entries: list[BookingInputs],
    params: FairQueueParams,
    weights: FairQueueWeights,
    now: datetime,
    overrides: dict[str, OverrideInfo] | None = None,
) -> list[RankedEntry]:
    """Rank all pending bookings using an IndexedMaxHeap built via O(n) Floyd heapify.

    Stateless: holds no global mutable state and is safe across multiple workers.
    Overrides never modify the underlying factor scores.
    """
    validate_weights(weights)
    if not entries:
        return []

    active_overrides: dict[str, OverrideInfo] = {}
    if overrides:
        for bid, ov in overrides.items():
            if ov.is_active_at(now):
                active_overrides[bid] = ov

    pin_top_bucket: list[tuple[str, PriorityKey]] = []
    starved_bucket: list[tuple[str, PriorityKey]] = []
    normal_bucket: list[tuple[str, PriorityKey]] = []
    demote_bucket: list[tuple[str, PriorityKey]] = []

    scored_map: dict[
        str, tuple[float, FactorBreakdown, dict[str, bool], float, float | None, BookingInputs]
    ] = {}

    for inp in entries:
        total, breakdown, flags, wait_hours, laxity_hours = score_booking(inp, params, weights, now)
        scored_map[inp.booking_id] = (total, breakdown, flags, wait_hours, laxity_hours, inp)
        ov = active_overrides.get(inp.booking_id)
        ts = inp.created_at.timestamp()

        if ov is not None and ov.action == "pin_top":
            # Earlier override first, then score/created_at/id
            pin_top_bucket.append(
                (inp.booking_id, PriorityKey.make(total, ov.created_at.timestamp(), inp.booking_id))
            )
        elif ov is not None and ov.action == "demote":
            demote_bucket.append((inp.booking_id, PriorityKey.make(total, ts, inp.booking_id)))
        elif flags["starvation_guard"]:
            # Oldest first: higher wait_hours => smaller created_at => higher neg_created_at_ts
            starved_bucket.append((inp.booking_id, PriorityKey.make(0.0, ts, inp.booking_id)))
        else:
            normal_bucket.append((inp.booking_id, PriorityKey.make(total, ts, inp.booking_id)))

    ordered_ids: list[str] = []
    for bucket in (pin_top_bucket, starved_bucket, normal_bucket, demote_bucket):
        if not bucket:
            continue
        heap = IndexedMaxHeap()
        heap.heapify_from(bucket)
        while heap:
            bid, _k = heap.pop()
            ordered_ids.append(bid)

    results: list[RankedEntry] = []
    for rank_idx, bid in enumerate(ordered_ids, start=1):
        total, breakdown, flags, wait_hours, laxity_hours, inp = scored_map[bid]
        ov = active_overrides.get(bid)
        en, hi = explain_entry(
            rank=rank_idx,
            wait_hours=wait_hours,
            laxity_hours=laxity_hours,
            urgency_norm=breakdown["U"].normalised,
            served_jobs=inp.served_jobs_this_season,
            at_risk=flags["at_risk"],
            starvation_guard=flags["starvation_guard"],
            override=ov,
        )
        full_flags: dict[str, Any] = {
            "at_risk": flags["at_risk"],
            "starvation_guard": flags["starvation_guard"],
            "override": ov.action if ov is not None else None,
        }
        results.append(
            RankedEntry(
                booking_id=bid,
                rank=rank_idx,
                score=round(total, 6),
                created_at=inp.created_at,
                factors=breakdown,
                flags=full_flags,
                override=ov,
                wait_hours=round(wait_hours, 2),
                laxity_hours=round(laxity_hours, 2) if laxity_hours is not None else None,
                served_jobs=inp.served_jobs_this_season,
                explanation=en,
                explanation_hi=hi,
            )
        )
    return results
