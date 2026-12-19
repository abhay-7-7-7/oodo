"""Pure deterministic AgriPulse algorithms (zero framework or database imports)."""

from app.algorithms.agripulse.capacity import CapacityResult, compute_daily_capacity
from app.algorithms.agripulse.demand import (
    DailyDemandPoint,
    DemandEstimateResult,
    compute_follow_up_demand,
    estimate_demand,
)
from app.algorithms.agripulse.maintenance import (
    hours_to_service,
    mtbf,
    projected_crossing_date,
    risk_level,
)
from app.algorithms.agripulse.planner import (
    IdleMachineCandidate,
    PrepositionMove,
    RecommendationItem,
    ShortagePoint,
    VillageDemandTarget,
    detect_shortages,
    generate_recommendations,
    greedy_preposition_machines,
)
from app.algorithms.agripulse.rainfall import (
    cumulative,
    detect_crossing,
    first_crossing_index,
    project_crossing,
    rolling_sum,
)
from app.algorithms.agripulse.simulation import (
    generate_forecast_series,
    generate_scenario_series,
)

__all__ = [
    "cumulative",
    "first_crossing_index",
    "project_crossing",
    "rolling_sum",
    "detect_crossing",
    "DailyDemandPoint",
    "DemandEstimateResult",
    "estimate_demand",
    "compute_follow_up_demand",
    "CapacityResult",
    "compute_daily_capacity",
    "ShortagePoint",
    "VillageDemandTarget",
    "IdleMachineCandidate",
    "PrepositionMove",
    "RecommendationItem",
    "detect_shortages",
    "greedy_preposition_machines",
    "generate_recommendations",
    "hours_to_service",
    "projected_crossing_date",
    "mtbf",
    "risk_level",
    "generate_scenario_series",
    "generate_forecast_series",
]
