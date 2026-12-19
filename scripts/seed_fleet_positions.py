"""Deterministic fleet positioning & active tool-rental seeder.

Usage:
    python -m scripts.seed_fleet_positions --seed 42
"""

from __future__ import annotations

import argparse
import random
from datetime import timedelta
from decimal import Decimal

import app.models  # noqa: F401
from app.core.database import SessionLocal
from app.core.time_utils import now_utc
from app.modules.fleet.models import Machine, Operator, ToolItem
from app.modules.master.models import Farmer, Village
from app.modules.tools.models import ToolRental
from sqlalchemy import select
from sqlalchemy.orm import Session


def compute_fleet_assignment(
    machines: list[Machine],
    *,
    depot_id: object,
    village_id_by_name: dict[str, object],
    seed: int = 42,
) -> list[tuple[Machine, object, str, str]]:
    """Return list of (machine, village_id, status, note) following exact demo rules:

    - 8 tractors: 3 in the yard, 5 spread across villages (some may hold two)
    - rotavators (~60% yard: 5 in yard, 3 at villages)
    - seed drills (~60% yard: 3 in yard, 2 at villages)
    - combines: 1 in yard, 1 at Depalpur
    - straw reapers: 1 in yard, 1 at Hatod
    - 2 machines marked in_service in the yard
    """
    rng = random.Random(seed)
    village_names = sorted(village_id_by_name.keys())
    if not village_names:
        return [(m, depot_id, "available", "Parked at yard") for m in machines]

    by_type: dict[str, list[Machine]] = {}
    for m in sorted(machines, key=lambda x: x.code):
        by_type.setdefault(m.type, []).append(m)

    assignments: list[tuple[Machine, object, str, str]] = []
    yard_candidates_for_service: list[int] = []

    def _assign_group(
        group: list[Machine],
        yard_count: int,
        explicit_villages: list[str] | None = None,
    ) -> None:
        pool = list(group)
        rng.shuffle(pool)
        for idx, m in enumerate(pool):
            if idx < yard_count:
                assignments.append((m, depot_id, "available", "In inventory at yard"))
                if m.type in {"rotavator", "seed_drill"}:
                    yard_candidates_for_service.append(len(assignments) - 1)
            else:
                if explicit_villages and (idx - yard_count) < len(explicit_villages):
                    vname = explicit_villages[idx - yard_count]
                    vname = vname if vname in village_id_by_name else rng.choice(village_names)
                else:
                    vname = rng.choice(village_names)
                assignments.append(
                    (m, village_id_by_name[vname], "available", f"Deployed at {vname}")
                )

    tractors = by_type.get("tractor", [])
    _assign_group(tractors, min(3, len(tractors)))

    rotavators = by_type.get("rotavator", [])
    _assign_group(rotavators, round(len(rotavators) * 0.6))

    seed_drills = by_type.get("seed_drill", [])
    _assign_group(seed_drills, round(len(seed_drills) * 0.6))

    combines = by_type.get("combine_harvester", [])
    _assign_group(combines, min(1, len(combines)), explicit_villages=["Depalpur"])

    reapers = by_type.get("straw_reaper", [])
    _assign_group(reapers, min(1, len(reapers)), explicit_villages=["Hatod"])

    for mtype, group in by_type.items():
        if mtype in {"tractor", "rotavator", "seed_drill", "combine_harvester", "straw_reaper"}:
            continue
        _assign_group(group, max(1, round(len(group) * 0.6)))

    # Mark 2 yard machines as in_service (prefer 1 rotavator + 1 seed_drill so tractors stay ready)
    service_picks: list[int] = []
    seen_types: set[str] = set()
    for pos in yard_candidates_for_service:
        m = assignments[pos][0]
        if m.type not in seen_types:
            service_picks.append(pos)
            seen_types.add(m.type)
        if len(service_picks) == 2:
            break
    if len(service_picks) < 2:
        for pos, (_m, vid, _st, _note) in enumerate(assignments):
            if vid == depot_id and pos not in service_picks:
                service_picks.append(pos)
            if len(service_picks) == 2:
                break

    for pos in service_picks:
        m, vid, _st, _note = assignments[pos]
        assignments[pos] = (m, vid, "in_service", "Scheduled maintenance in yard")

    return assignments


def seed_fleet_positions(
    db: Session,
    *,
    seed: int = 42,
    seed_tool_rentals: bool = True,
    preserve_broken: bool = False,
) -> dict[str, int]:
    depot = db.scalar(
        select(Village).where(Village.is_depot.is_(True)).order_by(Village.name.asc())
    )
    villages = list(
        db.scalars(
            select(Village).where(Village.is_depot.is_(False)).order_by(Village.name.asc())
        ).all()
    )
    if depot is None:
        if not villages:
            return {"machines_updated": 0, "operators_updated": 0, "tools_out": 0}
        depot = villages[0]

    village_id_by_name = {v.name: v.id for v in villages}
    machines = list(db.scalars(select(Machine).order_by(Machine.code.asc())).all())
    plan = compute_fleet_assignment(
        machines,
        depot_id=depot.id,
        village_id_by_name=village_id_by_name,
        seed=seed,
    )

    now = now_utc()
    machines_updated = 0
    for m, vid, status, note in plan:
        m.current_village_id = vid  # type: ignore[assignment]
        m.location_note = note
        m.location_updated_at = now
        if not (preserve_broken and m.status == "broken"):
            m.status = status
        machines_updated += 1

    # Assign operator home villages deterministically
    rng_op = random.Random(seed + 100)
    operators = list(db.scalars(select(Operator).order_by(Operator.created_at.asc())).all())
    home_pool = [depot.id, depot.id, depot.id, *[v.id for v in villages]]
    operators_updated = 0
    for op in operators:
        op.home_village_id = rng_op.choice(home_pool)
        operators_updated += 1

    tools_out = 0
    if seed_tool_rentals:
        farmers = list(db.scalars(select(Farmer).order_by(Farmer.created_at.asc())).all())
        active_rentals = list(
            db.scalars(select(ToolRental).where(ToolRental.returned_at.is_(None))).all()
        )
        tools_out = len(active_rentals)
        if not active_rentals and farmers:
            sprayers = list(
                db.scalars(
                    select(ToolItem)
                    .where(ToolItem.type == "sprayer", ToolItem.status == "in_store")
                    .order_by(ToolItem.code.asc())
                    .limit(4)
                ).all()
            )
            pumps = list(
                db.scalars(
                    select(ToolItem)
                    .where(ToolItem.type == "pump", ToolItem.status == "in_store")
                    .order_by(ToolItem.code.asc())
                    .limit(2)
                ).all()
            )
            chosen_tools = sprayers + pumps
            rng_t = random.Random(seed + 200)
            for idx, tool in enumerate(chosen_tools):
                farmer = farmers[idx % len(farmers)]
                checked_out = now - timedelta(days=rng_t.randint(1, 2))
                due_at = checked_out + timedelta(days=3 if idx < 5 else -1)
                tool.status = "out"
                db.add(
                    ToolRental(
                        tool_item_id=tool.id,
                        farmer_id=farmer.id,
                        checked_out_at=checked_out,
                        due_at=due_at,
                        out_condition=tool.condition,
                        deposit_amount=Decimal("1000.00"),
                        notes="Seeded active tool rental",
                    )
                )
                tools_out += 1

    db.flush()
    return {
        "machines_updated": machines_updated,
        "operators_updated": operators_updated,
        "tools_out": tools_out,
    }


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Seed deterministic fleet positions & tool rentals"
    )
    parser.add_argument("--seed", type=int, default=42)
    args = parser.parse_args()
    with SessionLocal() as db:
        summary = seed_fleet_positions(db, seed=args.seed)
        db.commit()
    print(f"Fleet positions seeded (seed={args.seed}): {summary}")


if __name__ == "__main__":
    main()
