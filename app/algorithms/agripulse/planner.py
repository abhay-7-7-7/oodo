"""Pure deterministic demand-capacity planning, shortage detection, and greedy pre-positioning."""

from __future__ import annotations

from collections.abc import Callable, Sequence
from dataclasses import dataclass, field
from datetime import date
from typing import Any


@dataclass(frozen=True)
class ShortagePoint:
    day: date
    service_id: str
    service_name: str
    demand_acres: float
    remaining_capacity_acres: float
    shortage_acres: float
    bottleneck_pool: str | None


@dataclass(frozen=True)
class VillageDemandTarget:
    village_id: str
    village_name: str
    machine_type: str
    unmet_acres: float
    estimated_jobs: int = 1


@dataclass(frozen=True)
class IdleMachineCandidate:
    machine_id: str
    machine_code: str
    machine_type: str
    current_village_id: str
    current_village_name: str


@dataclass(frozen=True)
class PrepositionMove:
    machine_id: str
    machine_code: str
    machine_type: str
    from_village_id: str
    from_village_name: str
    to_village_id: str
    to_village_name: str
    one_way_travel_minutes: float
    baseline_travel_minutes: float
    travel_saved_minutes: float


@dataclass(frozen=True)
class RecommendationItem:
    id: str
    type: str
    title: str
    rationale: str
    impact: str
    params: dict[str, Any] = field(default_factory=dict)
    status: str = "proposed"


def detect_shortages(
    rows: Sequence[tuple[date, str, str, float, float, str | None]],
) -> list[ShortagePoint]:
    """Compute non-negative daily shortages from (day, svc_id, svc_name, demand, rem_cap, bottleneck).

    Complexity: O(N log N) due to deterministic sort by (day, service_id).
    """
    out: list[ShortagePoint] = []
    for day, svc_id, svc_name, demand, rem_cap, bottleneck in sorted(
        rows, key=lambda r: (r[0], r[1])
    ):
        d_val = max(0.0, float(demand))
        c_val = max(0.0, float(rem_cap))
        shortage = round(max(0.0, d_val - c_val), 4)
        out.append(
            ShortagePoint(
                day=day,
                service_id=svc_id,
                service_name=svc_name,
                demand_acres=round(d_val, 4),
                remaining_capacity_acres=round(c_val, 4),
                shortage_acres=shortage,
                bottleneck_pool=bottleneck,
            )
        )
    return out


def greedy_preposition_machines(
    *,
    demand_targets: Sequence[VillageDemandTarget],
    idle_machines: Sequence[IdleMachineCandidate],
    travel_minutes_fn: Callable[[str, str, str], float],
    depot_village_id: str | None = None,
    min_saving_minutes: float = 5.0,
) -> list[PrepositionMove]:
    """Greedy heuristic for pre-positioning idle machines to high-demand villages.

    NOTE: This is a deterministic greedy heuristic (descending unmet demand, nearest
    eligible idle machine), NOT a globally optimal bipartite assignment.

    Guaranteed never to increase total travel vs doing nothing: a move from current
    location `u` to demand village `v` is only emitted when `estimated_jobs >= 1` and
    total travel with pre-positioning (`T(u, v)` once) is <= baseline without
    pre-positioning (`max(1, estimated_jobs) * T(u, v)` and compared against dispatching
    from the depot or remote village). Strictly skips already-colocated machines (`u == v`).

    Complexity: O(V log V + V * M) where V = demand_targets, M = idle_machines.
    """
    ordered_targets = sorted(
        [t for t in demand_targets if t.unmet_acres > 0],
        key=lambda t: (-t.unmet_acres, t.village_id),
    )
    used_machines: set[str] = set()
    # Count machines already parked at each demand village so colocated ones aren't moved away
    colocated_ids: set[str] = {
        m.machine_id
        for m in idle_machines
        if any(
            t.village_id == m.current_village_id and t.machine_type == m.machine_type
            for t in ordered_targets
        )
    }

    moves: list[PrepositionMove] = []
    for target in ordered_targets:
        best_machine: IdleMachineCandidate | None = None
        best_mins = float("inf")
        best_baseline = 0.0
        best_saved = 0.0

        for m in sorted(idle_machines, key=lambda x: x.machine_code):
            if m.machine_id in used_machines or m.machine_id in colocated_ids:
                continue
            if m.machine_type != target.machine_type:
                continue
            if m.current_village_id == target.village_id:
                continue

            move_mins = max(
                0.0,
                float(travel_minutes_fn(m.current_village_id, target.village_id, m.machine_type)),
            )
            jobs = max(1, int(target.estimated_jobs))
            # Doing nothing incurs move_mins on every dispatched day/trip from home/depot;
            # depot dispatch reference when available ensures near-to-target beats far depot.
            depot_ref = (
                max(
                    0.0,
                    float(travel_minutes_fn(depot_village_id, target.village_id, m.machine_type)),
                )
                if depot_village_id is not None
                else move_mins
            )
            baseline_total = max(move_mins * jobs, depot_ref)
            saved = round(baseline_total - move_mins, 2)
            if saved < min_saving_minutes:
                continue
            if move_mins < best_mins or (
                move_mins == best_mins
                and best_machine is not None
                and m.machine_code < best_machine.machine_code
            ):
                best_machine = m
                best_mins = move_mins
                best_baseline = round(baseline_total, 2)
                best_saved = saved

        if best_machine is not None:
            used_machines.add(best_machine.machine_id)
            moves.append(
                PrepositionMove(
                    machine_id=best_machine.machine_id,
                    machine_code=best_machine.machine_code,
                    machine_type=best_machine.machine_type,
                    from_village_id=best_machine.current_village_id,
                    from_village_name=best_machine.current_village_name,
                    to_village_id=target.village_id,
                    to_village_name=target.village_name,
                    one_way_travel_minutes=round(best_mins, 2),
                    baseline_travel_minutes=best_baseline,
                    travel_saved_minutes=best_saved,
                )
            )
    return moves


def generate_recommendations(
    *,
    moves: Sequence[PrepositionMove],
    pre_service_machines: Sequence[dict[str, Any]],
    in_service_machines: Sequence[dict[str, Any]],
    operators_on_leave_or_bottleneck: Sequence[dict[str, Any]],
    shift_end_hour: int,
    travel_overhead_minutes: float,
    adjacent_clusters: Sequence[dict[str, Any]],
    low_spare_parts: Sequence[dict[str, Any]],
    expected_additional_acres: float,
    shortage_total_acres: float,
    outreach_min_acres: float = 15.0,
) -> list[RecommendationItem]:
    """Deterministically build quantified recommendations across all 8 catalog types.

    Complexity: O(R) linear in total input alert items.
    """
    recs: list[RecommendationItem] = []
    seq = 1

    def next_id(prefix: str) -> str:
        nonlocal seq
        rid = f"rec-{prefix}-{seq:03d}"
        seq += 1
        return rid

    for mv in moves:
        recs.append(
            RecommendationItem(
                id=next_id("move"),
                type="MOVE_MACHINE",
                title=f"Pre-position {mv.machine_code} to {mv.to_village_name}",
                rationale=(
                    f"{mv.machine_code} is idle at {mv.from_village_name}; moving it before peak days "
                    f"eliminates repeated deadhead trips into {mv.to_village_name}."
                ),
                impact=f"Saves ~{mv.travel_saved_minutes:.1f} min travel vs remote dispatch",
                params={
                    "machine_id": mv.machine_id,
                    "machine_code": mv.machine_code,
                    "from_village_id": mv.from_village_id,
                    "to_village_id": mv.to_village_id,
                    "to_village_name": mv.to_village_name,
                    "saved_minutes": mv.travel_saved_minutes,
                },
            )
        )

    for pm in sorted(pre_service_machines, key=lambda x: str(x.get("code", ""))):
        recs.append(
            RecommendationItem(
                id=next_id("serv"),
                type="PRE_SEASON_SERVICE",
                title=f"Service {pm['code']} before peak demand window",
                rationale=(
                    f"{pm['code']} has {pm['hours_remaining']:.1f} h before scheduled service "
                    "and is projected to cross due threshold inside this demand window."
                ),
                impact="Avoids mid-window breakdown & allocation releases",
                params=dict(pm),
            )
        )

    for im in sorted(in_service_machines, key=lambda x: str(x.get("code", ""))):
        recs.append(
            RecommendationItem(
                id=next_id("back"),
                type="BRING_BACK_MACHINE",
                title=f"Return {im['code']} from workshop",
                rationale=(
                    f"{im['code']} ({im['type']}) is currently {im['status']} and restoring it "
                    "adds active capacity for the demand window."
                ),
                impact=f"+1 {im['type']} unit in active pool",
                params=dict(im),
            )
        )

    for op in sorted(operators_on_leave_or_bottleneck, key=lambda x: str(x.get("reason", ""))):
        recs.append(
            RecommendationItem(
                id=next_id("op"),
                type="OPERATOR_COVER",
                title="Arrange operator cover for peak window",
                rationale=str(
                    op.get("rationale", "Operator availability bottlenecks service pool.")
                ),
                impact="Removes operator-pool capacity ceiling",
                params=dict(op),
            )
        )

    if shortage_total_acres > 0 and shift_end_hour < 20:
        extra_hours = 20 - shift_end_hour
        recs.append(
            RecommendationItem(
                id=next_id("shift"),
                type="EXTEND_SHIFT",
                title=f"Extend operating window from {shift_end_hour:02d}:00 to 20:00",
                rationale=(
                    f"Demand shortage of {shortage_total_acres:.1f} acres exists while working "
                    f"hours end at {shift_end_hour:02d}:00 (legal window allows up to 20:00)."
                ),
                impact=f"+{extra_hours}h per day (+{extra_hours / max(1, shift_end_hour - 6) * 100:.0f}% window)",
                params={"current_end_hour": shift_end_hour, "proposed_end_hour": 20},
            )
        )

    if travel_overhead_minutes >= 25.0 and adjacent_clusters:
        names = [str(c.get("pair", "")) for c in adjacent_clusters[:2]]
        recs.append(
            RecommendationItem(
                id=next_id("cluster"),
                type="CLUSTER_VILLAGES",
                title="Cluster adjacent villages on same dispatch day",
                rationale=(
                    f"Average travel overhead is {travel_overhead_minutes:.1f} min/job; batching "
                    f"adjacent pairs ({', '.join(names)}) reduces road time."
                ),
                impact="Reduces travel overhead fraction and increases acres/day efficiency",
                params={"clusters": list(adjacent_clusters)},
            )
        )

    for sp in sorted(low_spare_parts, key=lambda x: str(x.get("sku", ""))):
        recs.append(
            RecommendationItem(
                id=next_id("spares"),
                type="SPARES_LOW",
                title=f"Reorder spare part: {sp['name']} ({sp['sku']})",
                rationale=(
                    f"On-hand quantity ({sp['qty_on_hand']}) is at or below reorder level "
                    f"({sp['reorder_level']})."
                ),
                impact="Prevents repair delays during peak demand",
                params=dict(sp),
            )
        )

    if expected_additional_acres >= outreach_min_acres:
        recs.append(
            RecommendationItem(
                id=next_id("outreach"),
                type="FARMER_OUTREACH",
                title="Send proactive Hindi booking reminders to potential farmers",
                rationale=(
                    f"Estimated {expected_additional_acres:.1f} additional unbooked acres exist across "
                    "triggered villages; early booking improves routing efficiency."
                ),
                impact="Converts unbooked potential acres into clustered scheduled slots",
                params={"expected_additional_acres": round(expected_additional_acres, 2)},
            )
        )

    return recs
