"""Interactive CLI demonstration of AgriPulse Monsoon Onset simulation and planning.

Usage:
    python -m scripts.agripulse_demo
"""

from __future__ import annotations

from datetime import date

import app.models  # noqa: F401
from app.core.database import SessionLocal
from app.core.strategies import build_default_strategies
from app.modules.agripulse.models import RainfallScenario
from app.modules.agripulse.schemas import PlanPreviewRequest, SimulationStartRequest
from app.modules.agripulse.service import (
    advance_simulation,
    approve_plan,
    create_plan,
    get_overview,
    start_simulation,
)
from app.modules.auth.models import User, UserRole
from sqlalchemy import select

from scripts.seed_agripulse import seed_agripulse


def main() -> None:
    strategies = build_default_strategies()
    with SessionLocal() as db:
        seed_agripulse(db)
        db.commit()

        owner = db.scalar(select(User).where(User.role == UserRole.OWNER.value))
        scen = db.scalar(select(RainfallScenario).where(RainfallScenario.name == "Monsoon onset"))
        if owner is None or scen is None:
            raise RuntimeError("Run 'make seed-demo' first so owner and scenarios exist.")

        print("=== AgriPulse Demo: Monsoon Onset (data_source=simulated, seed=42) ===")
        ev0 = start_simulation(
            db,
            SimulationStartRequest(
                scenario_id=scen.id,
                sim_start_date=date(2026, 6, 15),
                seed=42,
            ),
            owner,
            strategies,
        )

        ov = get_overview(db)
        v_names = [v.name for v in ov.villages]
        print(f"\nDay  | Date       | {' | '.join(f'{n:<10}' for n in v_names)} | New Triggers")
        print("-" * (22 + len(v_names) * 13 + 20))

        def _print_row(day_num: int, new_trigs: list) -> None:
            cur_ov = get_overview(db)
            cells = [f"{float(v.cumulative_mm):>6.1f}({v.status[0]})" for v in cur_ov.villages]
            trig_txt = ", ".join(f"{t.village_name}:{t.kind}" for t in new_trigs) or "-"
            print(
                f"{day_num:>4} | {cur_ov.simulation.sim_today} | "
                f"{' | '.join(f'{c:<10}' for c in cells)} | {trig_txt}"
            )

        _print_row(1, ev0.triggers)
        for day in range(2, 9):
            adv = advance_simulation(db, 1, owner, strategies)
            _print_row(day, adv.new_triggers)

        plan = create_plan(db, PlanPreviewRequest(), owner, strategies)
        plan = approve_plan(db, plan.id, owner)
        print(f"\n=== Approved Plan #{plan.id} ({plan.window_start} .. {plan.window_end}) ===")
        print(
            f"Expected additional demand: {plan.demand.get('total_expected_additional_acres', 0)} acres"
        )
        print(f"Bottleneck counts across days: {plan.bottlenecks}")
        print("\nShortage Schedule (Day | Service | Demand | Rem Cap | Shortage | Bottleneck):")
        for s in plan.shortages:
            print(
                f"  {s['day']} | {s['service_name']:<18} | "
                f"{s['demand_acres']:>6.1f} | {s['remaining_capacity_acres']:>7.1f} | "
                f"{s['shortage_acres']:>8.1f} | {s['bottleneck_pool']}"
            )
        print(f"\nRecommendations ({len(plan.recommendations)}):")
        for rec in plan.recommendations:
            print(f"  - [{rec['type']}] {rec['title']} -> {rec['impact']}")
        print(f"\nProposed FairQueue-ranked allocations queued: {len(plan.proposed_allocations)}")


if __name__ == "__main__":
    main()
