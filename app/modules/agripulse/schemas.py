"""Pydantic v2 request and response schemas for AgriPulse."""

from __future__ import annotations

import datetime as dt
from decimal import Decimal
from typing import Any, Literal
from uuid import UUID

from pydantic import BaseModel, Field

from app.core.types import ORMModel


class SimulationStatusOut(BaseModel):
    active: bool
    run_id: int = 0
    sim_today: dt.date | None = None
    sim_start_date: dt.date | None = None
    scenario_id: int | None = None
    scenario_name: str | None = None
    seed: int | None = None
    status: str | None = None


class OverviewVillageItem(BaseModel):
    village_id: UUID
    name: str
    today_mm: Decimal
    cumulative_mm: Decimal
    threshold_mm: Decimal | None = None
    pct: float
    status: Literal["dry", "building", "warning", "crossed"]
    expected_cross_date: dt.date | None = None
    trigger_id: int | None = None


class AgriPulseOverviewResponse(BaseModel):
    data_source: str
    provider: str
    attribution: str | None = None
    simulation: SimulationStatusOut
    season_start: dt.date
    villages: list[OverviewVillageItem]
    open_triggers: int
    last_evaluated_at: dt.datetime | None = None
    stale: bool = False


class RainfallObsOut(ORMModel):
    id: int
    village_id: UUID
    obs_date: dt.date
    mm: Decimal
    source: str
    sim_run_id: int
    created_at: dt.datetime


class RainfallForecastOut(ORMModel):
    id: int
    village_id: UUID
    forecast_date: dt.date
    mm: Decimal
    issued_at: dt.datetime
    source: str
    sim_run_id: int


class RainfallSeriesResponse(BaseModel):
    data_source: str
    attribution: str | None = None
    stale: bool = False
    observations: list[RainfallObsOut]
    forecasts: list[RainfallForecastOut]


class ManualRainfallCreate(BaseModel):
    village_id: UUID
    date: dt.date
    mm: Decimal = Field(ge=0, le=500)


class RainfallSyncResponse(BaseModel):
    provider: str
    synced_villages: int
    stale_villages: int
    attribution: str | None = None


class ScenarioOut(ORMModel):
    id: int
    name: str
    description: str
    definition: dict[str, Any]
    built_in: bool


class SimulationStartRequest(BaseModel):
    scenario_id: int
    sim_start_date: dt.date | None = None
    seed: int | None = None


class SimulationAdvanceRequest(BaseModel):
    days: int = Field(default=1, ge=1, le=7)


class SimulationGenerateDemandRequest(BaseModel):
    trigger_id: int
    pct_of_expected: float = Field(default=0.5, gt=0.0, le=1.0)


class SimulationGenerateDemandResponse(BaseModel):
    trigger_id: int
    created_bookings: int
    booking_ids: list[UUID]


class TriggerOut(ORMModel):
    id: int
    rule_id: int
    rule_name: str | None = None
    rule_type: str | None = None
    crop: str | None = None
    service_id: UUID | None = None
    service_name: str | None = None
    village_id: UUID
    village_name: str | None = None
    kind: str
    detected_on: dt.date
    cumulative_mm: Decimal
    threshold_mm: Decimal
    expected_cross_date: dt.date | None = None
    window_start: dt.date
    window_end: dt.date
    status: str
    sim_run_id: int
    season_key: str
    data_source: str
    created_at: dt.datetime


class EvaluateResponse(BaseModel):
    evaluated_on: dt.date
    data_source: str
    sim_run_id: int
    new_triggers_count: int
    triggers: list[TriggerOut]
    stale: bool = False
    travel_multiplier_updated: float | None = None


class SimulationAdvanceResponse(BaseModel):
    simulation: SimulationStatusOut
    new_triggers: list[TriggerOut]


class DailyDemandOut(BaseModel):
    day: dt.date
    day_offset: int
    known_acres: float
    expected_additional_acres: float
    total_demand_acres: float


class VillageDemandOut(BaseModel):
    village_id: UUID
    village_name: str
    service_id: UUID
    registered_acres: float
    served_acres: float
    booked_acres: float
    potential_acres: float
    adoption_rate: float
    expected_total_acres: float
    daily: list[DailyDemandOut]


class DemandEstimateResponse(BaseModel):
    trigger_id: int | None = None
    rule_id: int
    service_id: UUID
    window_start: dt.date
    window_end: dt.date
    assumptions: dict[str, Any]
    total_expected_acres: float
    villages: list[VillageDemandOut]


class DailyCapacityOut(BaseModel):
    day: dt.date
    service_id: UUID
    service_name: str
    units: int
    bottleneck_pool: str | None = None
    pool_sizes: dict[str, int]
    effective_minutes: float
    avg_job_minutes: float
    travel_overhead_minutes: float
    efficiency: float
    capacity_acres_day: float
    committed_acres: float
    remaining_capacity_acres: float


class CapacityResponse(BaseModel):
    service_id: UUID
    from_date: dt.date
    to_date: dt.date
    days: list[DailyCapacityOut]


class PlanOverrides(BaseModel):
    adoption_rate: float | None = Field(default=None, ge=0.0, le=1.0)
    daily_profile: list[float] | None = None
    utilisation_factor: float | None = Field(default=None, gt=0.0, le=1.0)
    shift_hours: float | None = Field(default=None, gt=0.0, le=20.0)


class PlanPreviewRequest(BaseModel):
    trigger_ids: list[int] | None = None
    window_start: dt.date | None = None
    window_end: dt.date | None = None
    overrides: PlanOverrides | None = None


class PlanRecommendationOut(BaseModel):
    id: str
    type: str
    title: str
    rationale: str
    impact: str
    params: dict[str, Any] = Field(default_factory=dict)
    status: str = "proposed"
    acted_by: UUID | None = None
    acted_at: dt.datetime | None = None
    dismiss_reason: str | None = None


class PlanOut(ORMModel):
    id: int
    trigger_ids: list[int]
    window_start: dt.date
    window_end: dt.date
    status: str
    created_by: UUID | None = None
    created_at: dt.datetime
    inputs: dict[str, Any]
    demand: dict[str, Any]
    capacity: dict[str, Any]
    shortages: list[dict[str, Any]]
    bottlenecks: dict[str, Any]
    recommendations: list[dict[str, Any]]
    proposed_allocations: list[dict[str, Any]]
    applied_summary: dict[str, Any] | None = None


class PlanPreviewResponse(BaseModel):
    trigger_ids: list[int]
    window_start: dt.date
    window_end: dt.date
    data_source: str
    inputs: dict[str, Any]
    demand: dict[str, Any]
    capacity: dict[str, Any]
    shortages: list[dict[str, Any]]
    bottlenecks: dict[str, Any]
    recommendations: list[PlanRecommendationOut]
    proposed_allocations: list[dict[str, Any]]


class RecommendationDismissRequest(BaseModel):
    reason: str = Field(min_length=3, max_length=500)


class ApplyAllocationsRequest(BaseModel):
    max: int | None = Field(default=None, ge=1, le=200)


class ApplyAllocationsResponse(BaseModel):
    plan_id: int
    status: str
    scheduled_count: int
    skipped_count: int
    already_scheduled_count: int
    outcomes: list[dict[str, Any]]


class NotifyFarmersRequest(BaseModel):
    dry_run: bool = True
    village_ids: list[UUID] | None = None
    max_per_village: int | None = Field(default=None, ge=1, le=500)


class NotifyFarmersResponse(BaseModel):
    trigger_id: int
    dry_run: bool
    total_recipients: int
    skipped_cooldown: int
    by_village: dict[str, int]
    sample_messages: list[str]


class MaintenanceMachineOutlookOut(BaseModel):
    machine_id: UUID
    code: str
    type: str
    status: str
    engine_hours: Decimal
    last_service_at_hours: Decimal
    service_interval_hours: Decimal
    hours_remaining: float
    projected_daily_hours: float
    projected_crossing_date: dt.date | None = None
    breakdowns_90d: int
    mtbf_hours: float | None = None
    insufficient_data: bool
    risk_level: str
    rationale: str
    confidence: str = "rule_based"


class MaintenanceOutlookResponse(BaseModel):
    window_start: dt.date
    window_end: dt.date
    confidence: str = "rule_based"
    machines: list[MaintenanceMachineOutlookOut]


class FarmerAlertItem(BaseModel):
    trigger_id: int
    kind: str
    village_id: UUID
    village_name: str
    crop: str
    service_id: UUID
    service_name: str
    window_start: dt.date
    window_end: dt.date
    cumulative_mm: Decimal
    threshold_mm: Decimal
    data_source: str
    message_hi: str
    cta: str = "book_now"


class RuleOut(ORMModel):
    id: int
    name: str
    rule_type: str
    crop: str
    service_id: UUID
    threshold_mm: Decimal | None = None
    rolling_days: int | None = None
    calendar_start_md: str | None = None
    calendar_length_days: int | None = None
    demand_window_days: int
    adoption_rate: Decimal
    daily_profile: list[float]
    follow_up_service_id: UUID | None = None
    follow_up_area_pct: Decimal | None = None
    active: bool
    created_at: dt.datetime


class RuleCreate(BaseModel):
    name: str = Field(min_length=3, max_length=160)
    rule_type: Literal["rainfall_cumulative", "rainfall_rolling", "calendar_window"]
    crop: str = Field(min_length=2, max_length=40)
    service_id: UUID
    threshold_mm: Decimal | None = Field(default=None, ge=0)
    rolling_days: int | None = Field(default=None, ge=1, le=30)
    calendar_start_md: str | None = Field(default=None, pattern=r"^\d{2}-\d{2}$")
    calendar_length_days: int | None = Field(default=None, ge=1, le=90)
    demand_window_days: int = Field(default=5, ge=1, le=60)
    adoption_rate: Decimal = Field(default=Decimal("0.60"), ge=0, le=1)
    daily_profile: list[float]
    follow_up_service_id: UUID | None = None
    follow_up_area_pct: Decimal | None = Field(default=None, ge=0, le=2)
    active: bool = True


class RuleUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=3, max_length=160)
    threshold_mm: Decimal | None = Field(default=None, ge=0)
    rolling_days: int | None = Field(default=None, ge=1, le=30)
    calendar_start_md: str | None = Field(default=None, pattern=r"^\d{2}-\d{2}$")
    calendar_length_days: int | None = Field(default=None, ge=1, le=90)
    demand_window_days: int | None = Field(default=None, ge=1, le=60)
    adoption_rate: Decimal | None = Field(default=None, ge=0, le=1)
    daily_profile: list[float] | None = None
    follow_up_service_id: UUID | None = None
    follow_up_area_pct: Decimal | None = Field(default=None, ge=0, le=2)
    active: bool | None = None


class AgriPulseSettingItem(ORMModel):
    key: str
    value: Any
    is_assumption: bool
    updated_at: dt.datetime


class AgriPulseSettingsUpdate(BaseModel):
    values: dict[str, Any]
    note: str | None = None
