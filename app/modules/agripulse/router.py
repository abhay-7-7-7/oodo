"""FastAPI router for AgriPulse endpoints."""

from __future__ import annotations

from datetime import date
from uuid import UUID

from fastapi import APIRouter, Depends, Query, status
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.deps import (
    ADMIN_ROLES,
    STAFF_ROLES,
    PaginationParams,
    get_pagination,
    get_strategies,
    require_roles,
)
from app.core.strategies import Strategies
from app.core.types import PaginatedResponse
from app.modules.agripulse import service
from app.modules.agripulse.schemas import (
    AgriPulseOverviewResponse,
    AgriPulseSettingItem,
    AgriPulseSettingsUpdate,
    ApplyAllocationsRequest,
    ApplyAllocationsResponse,
    CapacityResponse,
    DemandEstimateResponse,
    EvaluateResponse,
    FarmerAlertItem,
    MaintenanceMachineOutlookOut,
    MaintenanceOutlookResponse,
    ManualRainfallCreate,
    NotifyFarmersRequest,
    NotifyFarmersResponse,
    PlanOut,
    PlanPreviewRequest,
    PlanPreviewResponse,
    RainfallForecastOut,
    RainfallObsOut,
    RainfallSeriesResponse,
    RainfallSyncResponse,
    RecommendationDismissRequest,
    RuleCreate,
    RuleOut,
    RuleUpdate,
    ScenarioOut,
    SimulationAdvanceRequest,
    SimulationAdvanceResponse,
    SimulationGenerateDemandRequest,
    SimulationGenerateDemandResponse,
    SimulationStartRequest,
    SimulationStatusOut,
    TriggerOut,
)
from app.modules.auth.models import User, UserRole

router = APIRouter(prefix="/agripulse", tags=["AgriPulse"])


@router.get("/overview", response_model=AgriPulseOverviewResponse)
def get_overview(
    _user: User = Depends(require_roles(*STAFF_ROLES)),
    db: Session = Depends(get_db),
) -> AgriPulseOverviewResponse:
    return service.get_overview(db)


@router.get("/rainfall", response_model=RainfallSeriesResponse)
def get_rainfall(
    village_id: UUID | None = Query(default=None),
    from_date: date | None = Query(default=None, alias="from"),
    to_date: date | None = Query(default=None, alias="to"),
    _user: User = Depends(require_roles(*STAFF_ROLES)),
    db: Session = Depends(get_db),
) -> RainfallSeriesResponse:
    data_source, attr, stale, obs, fcs = service.get_rainfall(
        db, village_id=village_id, from_date=from_date, to_date=to_date
    )
    return RainfallSeriesResponse(
        data_source=data_source,
        attribution=attr,
        stale=stale,
        observations=[RainfallObsOut.model_validate(o) for o in obs],
        forecasts=[RainfallForecastOut.model_validate(f) for f in fcs],
    )


@router.post("/rainfall", response_model=RainfallObsOut, status_code=status.HTTP_201_CREATED)
def log_manual_rainfall(
    payload: ManualRainfallCreate,
    actor: User = Depends(require_roles(*ADMIN_ROLES)),
    db: Session = Depends(get_db),
) -> RainfallObsOut:
    return RainfallObsOut.model_validate(service.add_manual_rainfall(db, payload, actor))


@router.post("/rainfall/sync", response_model=RainfallSyncResponse)
def sync_rainfall(
    actor: User = Depends(require_roles(*ADMIN_ROLES)),
    db: Session = Depends(get_db),
) -> RainfallSyncResponse:
    return service.sync_open_meteo(db, actor=actor)


@router.get("/scenarios", response_model=list[ScenarioOut])
def list_scenarios(
    _user: User = Depends(require_roles(*STAFF_ROLES)),
    db: Session = Depends(get_db),
) -> list[ScenarioOut]:
    return [ScenarioOut.model_validate(s) for s in service.list_scenarios(db)]


@router.get("/simulation", response_model=SimulationStatusOut)
def get_simulation(
    _user: User = Depends(require_roles(*STAFF_ROLES)),
    db: Session = Depends(get_db),
) -> SimulationStatusOut:
    return service._simulation_status(db)


@router.post("/simulation/start", response_model=EvaluateResponse)
def start_simulation(
    payload: SimulationStartRequest,
    actor: User = Depends(require_roles(*ADMIN_ROLES)),
    strategies: Strategies = Depends(get_strategies),
    db: Session = Depends(get_db),
) -> EvaluateResponse:
    return service.start_simulation(db, payload, actor, strategies)


@router.post("/simulation/advance", response_model=SimulationAdvanceResponse)
def advance_simulation(
    payload: SimulationAdvanceRequest,
    actor: User = Depends(require_roles(*ADMIN_ROLES)),
    strategies: Strategies = Depends(get_strategies),
    db: Session = Depends(get_db),
) -> SimulationAdvanceResponse:
    return service.advance_simulation(db, payload.days, actor, strategies)


@router.post("/simulation/reset", response_model=SimulationStatusOut)
def reset_simulation(
    actor: User = Depends(require_roles(*ADMIN_ROLES)),
    db: Session = Depends(get_db),
) -> SimulationStatusOut:
    return service.reset_simulation(db, actor)


@router.post("/simulation/generate-demand", response_model=SimulationGenerateDemandResponse)
def generate_simulation_demand(
    payload: SimulationGenerateDemandRequest,
    actor: User = Depends(require_roles(UserRole.OWNER)),
    strategies: Strategies = Depends(get_strategies),
    db: Session = Depends(get_db),
) -> SimulationGenerateDemandResponse:
    return service.generate_synthetic_demand(db, payload, actor, strategies)


@router.post("/evaluate", response_model=EvaluateResponse)
def evaluate_rules(
    actor: User = Depends(require_roles(*ADMIN_ROLES)),
    strategies: Strategies = Depends(get_strategies),
    db: Session = Depends(get_db),
) -> EvaluateResponse:
    return service.evaluate_agripulse(db, actor=actor, strategies=strategies, commit=True)


@router.get("/triggers", response_model=PaginatedResponse[TriggerOut])
def list_triggers(
    status_filter: str | None = Query(default=None, alias="status"),
    kind: str | None = Query(default=None),
    pagination: PaginationParams = Depends(get_pagination),
    _user: User = Depends(require_roles(*STAFF_ROLES)),
    db: Session = Depends(get_db),
) -> PaginatedResponse[TriggerOut]:
    items, total = service.list_triggers(
        db,
        status_filter=status_filter,
        kind_filter=kind,
        limit=pagination.limit,
        offset=pagination.offset,
    )
    return PaginatedResponse(items=items, total=total)


@router.get("/triggers/{trigger_id}")
def get_trigger(
    trigger_id: int,
    _user: User = Depends(require_roles(*STAFF_ROLES)),
    db: Session = Depends(get_db),
) -> dict:
    tr_out, est = service.get_trigger_detail(db, trigger_id)
    return {
        "trigger": tr_out.model_dump(mode="json"),
        "latest_estimate": (
            {
                "id": est.id,
                "computed_at": est.computed_at.isoformat(),
                "params": est.params,
                "registered_acres": str(est.registered_acres),
                "served_acres": str(est.served_acres),
                "booked_acres": str(est.booked_acres),
                "potential_acres": str(est.potential_acres),
                "expected_acres": str(est.expected_acres),
                "daily": est.daily,
            }
            if est is not None
            else None
        ),
    }


@router.get("/demand", response_model=DemandEstimateResponse)
def get_demand_estimate(
    trigger_id: int | None = Query(default=None),
    rule_id: int | None = Query(default=None),
    village_ids: list[UUID] | None = Query(default=None),
    _user: User = Depends(require_roles(*STAFF_ROLES)),
    db: Session = Depends(get_db),
) -> DemandEstimateResponse:
    return service.get_demand_estimate(
        db, trigger_id=trigger_id, rule_id=rule_id, village_ids=village_ids
    )


@router.get("/capacity", response_model=CapacityResponse)
def get_capacity(
    service_id: UUID = Query(),
    from_date: date = Query(alias="from"),
    to_date: date = Query(alias="to"),
    _user: User = Depends(require_roles(*STAFF_ROLES)),
    strategies: Strategies = Depends(get_strategies),
    db: Session = Depends(get_db),
) -> CapacityResponse:
    return service.get_capacity(
        db, service_id=service_id, from_date=from_date, to_date=to_date, strategies=strategies
    )


@router.post("/plans/preview", response_model=PlanPreviewResponse)
def preview_plan(
    payload: PlanPreviewRequest,
    _actor: User = Depends(require_roles(*ADMIN_ROLES)),
    strategies: Strategies = Depends(get_strategies),
    db: Session = Depends(get_db),
) -> PlanPreviewResponse:
    return service.preview_plan(db, payload, strategies=strategies)


@router.post("/plans", response_model=PlanOut, status_code=status.HTTP_201_CREATED)
def create_plan(
    payload: PlanPreviewRequest,
    actor: User = Depends(require_roles(*ADMIN_ROLES)),
    strategies: Strategies = Depends(get_strategies),
    db: Session = Depends(get_db),
) -> PlanOut:
    return PlanOut.model_validate(service.create_plan(db, payload, actor, strategies))


@router.get("/plans", response_model=PaginatedResponse[PlanOut])
def list_plans(
    pagination: PaginationParams = Depends(get_pagination),
    _user: User = Depends(require_roles(*STAFF_ROLES)),
    db: Session = Depends(get_db),
) -> PaginatedResponse[PlanOut]:
    rows, total = service.list_plans(db, limit=pagination.limit, offset=pagination.offset)
    return PaginatedResponse(items=[PlanOut.model_validate(r) for r in rows], total=total)


@router.get("/plans/{plan_id}", response_model=PlanOut)
def get_plan(
    plan_id: int,
    _user: User = Depends(require_roles(*STAFF_ROLES)),
    db: Session = Depends(get_db),
) -> PlanOut:
    return PlanOut.model_validate(service.get_plan(db, plan_id))


@router.post("/plans/{plan_id}/approve", response_model=PlanOut)
def approve_plan(
    plan_id: int,
    actor: User = Depends(require_roles(*ADMIN_ROLES)),
    strategies: Strategies = Depends(get_strategies),
    db: Session = Depends(get_db),
) -> PlanOut:
    return PlanOut.model_validate(service.approve_plan(db, plan_id, actor, strategies=strategies))


@router.post("/plans/{plan_id}/discard", response_model=PlanOut)
def discard_plan(
    plan_id: int,
    actor: User = Depends(require_roles(*ADMIN_ROLES)),
    db: Session = Depends(get_db),
) -> PlanOut:
    return PlanOut.model_validate(service.discard_plan(db, plan_id, actor))


@router.post("/plans/{plan_id}/recommendations/{rec_id}/apply", response_model=PlanOut)
def apply_recommendation(
    plan_id: int,
    rec_id: str,
    actor: User = Depends(require_roles(*ADMIN_ROLES)),
    strategies: Strategies = Depends(get_strategies),
    db: Session = Depends(get_db),
) -> PlanOut:
    return PlanOut.model_validate(
        service.apply_recommendation(db, plan_id, rec_id, actor, strategies)
    )


@router.post("/plans/{plan_id}/recommendations/{rec_id}/dismiss", response_model=PlanOut)
def dismiss_recommendation(
    plan_id: int,
    rec_id: str,
    payload: RecommendationDismissRequest,
    actor: User = Depends(require_roles(*ADMIN_ROLES)),
    db: Session = Depends(get_db),
) -> PlanOut:
    return PlanOut.model_validate(
        service.dismiss_recommendation(db, plan_id, rec_id, payload.reason, actor)
    )


@router.post("/plans/{plan_id}/apply-allocations", response_model=ApplyAllocationsResponse)
def apply_allocations(
    plan_id: int,
    payload: ApplyAllocationsRequest | None = None,
    actor: User = Depends(require_roles(*ADMIN_ROLES)),
    strategies: Strategies = Depends(get_strategies),
    db: Session = Depends(get_db),
) -> ApplyAllocationsResponse:
    return service.apply_plan_allocations(
        db, plan_id, payload or ApplyAllocationsRequest(), actor, strategies
    )


@router.post("/triggers/{trigger_id}/notify-farmers", response_model=NotifyFarmersResponse)
def notify_farmers(
    trigger_id: int,
    payload: NotifyFarmersRequest,
    actor: User = Depends(require_roles(*ADMIN_ROLES)),
    strategies: Strategies = Depends(get_strategies),
    db: Session = Depends(get_db),
) -> NotifyFarmersResponse:
    return service.notify_farmers_for_trigger(db, trigger_id, payload, actor, strategies)


@router.get("/maintenance/outlook", response_model=MaintenanceOutlookResponse)
def maintenance_outlook(
    window_start: date | None = Query(default=None),
    window_end: date | None = Query(default=None),
    _user: User = Depends(require_roles(*STAFF_ROLES)),
    db: Session = Depends(get_db),
) -> MaintenanceOutlookResponse:
    return service.get_maintenance_outlook(db, window_start=window_start, window_end=window_end)


@router.get("/maintenance/machines/{machine_id}", response_model=MaintenanceMachineOutlookOut)
def machine_maintenance_outlook(
    machine_id: UUID,
    _user: User = Depends(require_roles(*STAFF_ROLES)),
    db: Session = Depends(get_db),
) -> MaintenanceMachineOutlookOut:
    return service.get_machine_maintenance_outlook(db, machine_id)


@router.get("/my-alerts", response_model=list[FarmerAlertItem])
def farmer_my_alerts(
    user: User = Depends(require_roles(UserRole.FARMER)),
    db: Session = Depends(get_db),
) -> list[FarmerAlertItem]:
    return service.get_farmer_my_alerts(db, user)


@router.get("/rules", response_model=list[RuleOut])
def list_rules(
    _user: User = Depends(require_roles(*STAFF_ROLES)),
    db: Session = Depends(get_db),
) -> list[RuleOut]:
    return [RuleOut.model_validate(r) for r in service.list_rules(db)]


@router.post("/rules", response_model=RuleOut, status_code=status.HTTP_201_CREATED)
def create_rule(
    payload: RuleCreate,
    actor: User = Depends(require_roles(UserRole.OWNER)),
    db: Session = Depends(get_db),
) -> RuleOut:
    return RuleOut.model_validate(service.create_rule(db, payload, actor))


@router.put("/rules/{rule_id}", response_model=RuleOut)
def update_rule(
    rule_id: int,
    payload: RuleUpdate,
    actor: User = Depends(require_roles(UserRole.OWNER)),
    db: Session = Depends(get_db),
) -> RuleOut:
    return RuleOut.model_validate(service.update_rule(db, rule_id, payload, actor))


@router.get("/settings", response_model=list[AgriPulseSettingItem])
def list_settings(
    _user: User = Depends(require_roles(*STAFF_ROLES)),
    db: Session = Depends(get_db),
) -> list[AgriPulseSettingItem]:
    return [AgriPulseSettingItem.model_validate(s) for s in service.list_settings(db)]


@router.put("/settings", response_model=list[AgriPulseSettingItem])
def update_settings(
    payload: AgriPulseSettingsUpdate,
    actor: User = Depends(require_roles(UserRole.OWNER)),
    db: Session = Depends(get_db),
) -> list[AgriPulseSettingItem]:
    return [
        AgriPulseSettingItem.model_validate(s) for s in service.update_settings(db, payload, actor)
    ]
