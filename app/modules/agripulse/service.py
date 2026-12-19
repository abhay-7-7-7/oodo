"""AgriPulse domain services: evaluation, simulation, demand/capacity planning, and maintenance."""

from __future__ import annotations

import logging
from datetime import UTC, date, datetime, time, timedelta
from decimal import Decimal
from typing import Any
from uuid import UUID

import httpx
from sqlalchemy import func, select
from sqlalchemy.orm import Session, selectinload

from app.algorithms.agripulse import (
    IdleMachineCandidate,
    VillageDemandTarget,
    compute_daily_capacity,
    compute_follow_up_demand,
    cumulative,
    detect_shortages,
    estimate_demand,
    first_crossing_index,
    generate_forecast_series,
    generate_recommendations,
    generate_scenario_series,
    greedy_preposition_machines,
    hours_to_service,
    mtbf,
    project_crossing,
    projected_crossing_date,
    risk_level,
    rolling_sum,
)
from app.core.audit import write_audit
from app.core.config import get_settings
from app.core.exceptions import (
    ConflictError,
    ForbiddenError,
    NotFoundError,
    ValidationAppError,
)
from app.core.strategies import FixedTravelTimeProvider, Strategies, build_default_strategies
from app.core.time_utils import ensure_utc, get_business_tz, now_utc, today_business
from app.modules.agripulse.models import (
    AgriPulsePlan,
    AgriPulseRule,
    AgriPulseSetting,
    DemandEstimate,
    DemandTrigger,
    RainfallForecast,
    RainfallObservation,
    RainfallScenario,
    SimulationRun,
)
from app.modules.agripulse.providers import (
    OpenMeteoProvider,
    RainfallSeriesResult,
    get_rainfall_provider,
)
from app.modules.agripulse.schemas import (
    AgriPulseOverviewResponse,
    AgriPulseSettingsUpdate,
    ApplyAllocationsRequest,
    ApplyAllocationsResponse,
    CapacityResponse,
    DailyCapacityOut,
    DailyDemandOut,
    DemandEstimateResponse,
    EvaluateResponse,
    FarmerAlertItem,
    MaintenanceMachineOutlookOut,
    MaintenanceOutlookResponse,
    ManualRainfallCreate,
    NotifyFarmersRequest,
    NotifyFarmersResponse,
    OverviewVillageItem,
    PlanOverrides,
    PlanPreviewRequest,
    PlanPreviewResponse,
    PlanRecommendationOut,
    RainfallSyncResponse,
    RuleCreate,
    RuleUpdate,
    SimulationAdvanceResponse,
    SimulationGenerateDemandRequest,
    SimulationGenerateDemandResponse,
    SimulationStartRequest,
    SimulationStatusOut,
    TriggerOut,
    VillageDemandOut,
)
from app.modules.auth.models import User, UserRole
from app.modules.bookings.models import Booking, BookingAllocation
from app.modules.bookings.schemas import BookingCreate, BookingScheduleRequest
from app.modules.fleet.models import Breakdown, Machine, Operator, OperatorLeave, SparePart
from app.modules.geo.graph import get_matrix_cache
from app.modules.geo.models import GeoSetting
from app.modules.jobs.models import Job
from app.modules.master.models import Farmer, Field, Service, Village
from app.modules.master.service import get_farmer_by_user
from app.modules.notifications.models import Notification
from app.modules.notifications.service import render_template

logger = logging.getLogger("dharti.agripulse")

FALLBACK_SETTINGS: dict[str, tuple[Any, bool]] = {
    "provider": ("simulated", False),
    "season_start_md": ("06-15", False),
    "shift_hours": (14, False),
    "utilisation_factor": (0.7, True),
    "default_adoption_rate": (0.6, True),
    "default_daily_profile": ([0.30, 0.30, 0.20, 0.12, 0.08], True),
    "forecast_lookahead_days": (7, False),
    "notify_cooldown_hours": (24, False),
    "auto_travel_adjust": (False, False),
    "travel_adjust_per_100mm": (0.5, True),
    "lead_days": (0, False),
}


def _village_slug(v: Village) -> str:
    return v.name.strip().split("/")[0].strip().lower()


def _season_start_for(ref_date: date, season_start_md: str) -> date:
    mm_s, dd_s = season_start_md.split("-")
    m, d = int(mm_s), int(dd_s)
    candidate = date(ref_date.year, m, d)
    if ref_date >= candidate:
        return candidate
    return date(ref_date.year - 1, m, d)


def get_settings_map(db: Session) -> dict[str, tuple[Any, bool]]:
    out = dict(FALLBACK_SETTINGS)
    for row in db.scalars(select(AgriPulseSetting)).all():
        out[row.key] = (row.value, bool(row.is_assumption))
    return out


def list_settings(db: Session) -> list[AgriPulseSetting]:
    rows = list(db.scalars(select(AgriPulseSetting).order_by(AgriPulseSetting.key.asc())).all())
    if rows:
        return rows
    now = now_utc()
    return [
        AgriPulseSetting(key=k, value=v, is_assumption=a, updated_at=now)
        for k, (v, a) in sorted(FALLBACK_SETTINGS.items())
    ]


def update_settings(
    db: Session,
    payload: AgriPulseSettingsUpdate,
    actor: User,
) -> list[AgriPulseSetting]:
    before: dict[str, Any] = {}
    after: dict[str, Any] = {}
    for k, raw_val in payload.values.items():
        if k not in FALLBACK_SETTINGS:
            raise ValidationAppError(f"Unknown AgriPulse setting '{k}'")
        if k == "provider" and raw_val not in {"simulated", "manual", "open_meteo"}:
            raise ValidationAppError("provider must be simulated, manual, or open_meteo")
        if k == "shift_hours" and not (0 < float(raw_val) <= 20):
            raise ValidationAppError("shift_hours must be in (0, 20]")
        if k == "utilisation_factor" and not (0 < float(raw_val) <= 1.0):
            raise ValidationAppError("utilisation_factor must be in (0, 1]")
        if k == "default_adoption_rate" and not (0 <= float(raw_val) <= 1.0):
            raise ValidationAppError("default_adoption_rate must be in [0, 1]")
        if k == "default_daily_profile":
            if not isinstance(raw_val, list) or not raw_val:
                raise ValidationAppError("default_daily_profile must be a non-empty list")
            if (
                any(float(x) < 0 for x in raw_val)
                or abs(sum(float(x) for x in raw_val) - 1.0) > 1e-4
            ):
                raise ValidationAppError(
                    "default_daily_profile weights must be non-negative and sum to 1.0"
                )
        if k == "travel_adjust_per_100mm" and not (0 <= float(raw_val) <= 2.0):
            raise ValidationAppError("travel_adjust_per_100mm must be in [0, 2.0]")

        row = db.get(AgriPulseSetting, k)
        if row is None:
            _, is_assump = FALLBACK_SETTINGS[k]
            before[k] = None
            row = AgriPulseSetting(
                key=k,
                value=raw_val,
                is_assumption=is_assump,
                updated_by=actor.id,
                updated_at=now_utc(),
            )
            db.add(row)
        else:
            before[k] = row.value
            row.value = raw_val
            row.updated_by = actor.id
            row.updated_at = now_utc()
        after[k] = raw_val

    write_audit(
        db,
        actor_id=actor.id,
        entity="agripulse_settings",
        entity_id=actor.id,
        action="updated",
        before=before,
        after=after,
        reason=payload.note,
    )
    db.commit()
    return list_settings(db)


def _active_sim_and_scenario(db: Session) -> tuple[SimulationRun | None, RainfallScenario | None]:
    run = db.scalar(
        select(SimulationRun)
        .where(SimulationRun.status == "active")
        .order_by(SimulationRun.id.desc())
    )
    if run is None:
        return None, None
    scen = db.get(RainfallScenario, run.scenario_id)
    return run, scen


def _simulation_status(db: Session) -> SimulationStatusOut:
    run, scen = _active_sim_and_scenario(db)
    if run is None:
        return SimulationStatusOut(active=False, run_id=0)
    return SimulationStatusOut(
        active=True,
        run_id=run.id,
        sim_today=run.sim_today,
        sim_start_date=run.sim_start_date,
        scenario_id=run.scenario_id,
        scenario_name=scen.name if scen else None,
        seed=run.seed,
        status=run.status,
    )


def _resolve_provider_and_series(
    db: Session,
    *,
    villages: list[Village],
    open_meteo_transport: httpx.BaseTransport | None = None,
) -> tuple[str, RainfallSeriesResult, date, dict[str, tuple[Any, bool]]]:
    smap = get_settings_map(db)
    provider_name = str(smap["provider"][0] or get_settings().agripulse_provider)
    run, _scen = _active_sim_and_scenario(db)
    lookahead = int(smap["forecast_lookahead_days"][0])
    season_start_md = str(smap["season_start_md"][0])

    if provider_name == "simulated" and run is not None:
        ref_date = run.sim_today
        season_start = run.sim_start_date
    else:
        ref_date = today_business()
        season_start = _season_start_for(ref_date, season_start_md)

    provider = get_rainfall_provider(
        provider_name,
        open_meteo_transport=open_meteo_transport,
    )
    series = provider.load_series(
        db,
        villages=villages,
        season_start=season_start,
        lookahead_days=lookahead,
    )
    # If scenario is historical replay archive, tag data_source honestly
    if provider_name == "simulated" and run is not None:
        scen = db.get(RainfallScenario, run.scenario_id)
        if scen and scen.definition.get("type") == "historical_replay":
            series = RainfallSeriesResult(
                data_source=str(scen.definition.get("data_source", "open_meteo_archive")),
                observations=series.observations,
                forecasts=series.forecasts,
                stale=False,
                attribution=scen.definition.get("attribution"),
                sim_run_id=series.sim_run_id,
                ref_today=series.ref_today,
            )
    return provider_name, series, season_start, smap


def _trigger_to_out(
    db: Session,
    tr: DemandTrigger,
    *,
    rules_by_id: dict[int, AgriPulseRule] | None = None,
    villages_by_id: dict[UUID, Village] | None = None,
    services_by_id: dict[UUID, Service] | None = None,
) -> TriggerOut:
    rule = rules_by_id.get(tr.rule_id) if rules_by_id else db.get(AgriPulseRule, tr.rule_id)
    village = (
        villages_by_id.get(tr.village_id) if villages_by_id else db.get(Village, tr.village_id)
    )
    svc = (
        (
            services_by_id.get(rule.service_id)
            if services_by_id
            else db.get(Service, rule.service_id)
        )
        if rule
        else None
    )
    return TriggerOut(
        id=tr.id,
        rule_id=tr.rule_id,
        rule_name=rule.name if rule else None,
        rule_type=rule.rule_type if rule else None,
        crop=rule.crop if rule else None,
        service_id=rule.service_id if rule else None,
        service_name=svc.name if svc else None,
        village_id=tr.village_id,
        village_name=village.name if village else None,
        kind=tr.kind,
        detected_on=tr.detected_on,
        cumulative_mm=tr.cumulative_mm,
        threshold_mm=tr.threshold_mm,
        expected_cross_date=tr.expected_cross_date,
        window_start=tr.window_start,
        window_end=tr.window_end,
        status=tr.status,
        sim_run_id=tr.sim_run_id,
        season_key=tr.season_key,
        data_source=tr.data_source,
        created_at=tr.created_at,
    )


def _auto_adjust_travel_multiplier(
    db: Session,
    *,
    series: RainfallSeriesResult,
    smap: dict[str, tuple[Any, bool]],
    actor: User | None,
) -> float | None:
    if not bool(smap["auto_travel_adjust"][0]):
        return None
    per_100 = float(smap["travel_adjust_per_100mm"][0])
    ref_today = series.ref_today or today_business()
    max_24h = 0.0
    for pts in series.observations.values():
        for obs_dt, mm in pts:
            if obs_dt == ref_today:
                max_24h = max(max_24h, mm)

    target_mult = 1.0 + min(0.5, (max_24h / 100.0) * per_100)
    target_mult = round(max(1.0, min(1.5, target_mult)), 2)

    setting = db.get(GeoSetting, "rain_multiplier")
    prev_val = float(setting.value) if setting is not None else 1.0
    if abs(prev_val - target_mult) < 1e-6:
        return None

    if setting is None:
        db.add(GeoSetting(key="rain_multiplier", value=target_mult))
    else:
        setting.value = target_mult
    db.flush()

    write_audit(
        db,
        actor_id=actor.id if actor else None,
        entity="geo_settings",
        entity_id=actor.id if actor else UUID(int=0),
        action="agripulse_auto_travel_adjust",
        before={"rain_multiplier": prev_val},
        after={"rain_multiplier": target_mult, "max_24h_mm": max_24h},
        reason="AgriPulse automatic rain_multiplier update",
    )
    get_matrix_cache().rebuild(db)
    return target_mult


def _notify_managers_new_triggers(
    db: Session,
    *,
    triggers: list[DemandTrigger],
    rules_by_id: dict[int, AgriPulseRule],
    villages_by_id: dict[UUID, Village],
    strategies: Strategies,
) -> None:
    if not triggers:
        return
    admins = list(
        db.scalars(
            select(User).where(
                User.role.in_([UserRole.OWNER.value, UserRole.MANAGER.value]),
                User.is_active.is_(True),
            )
        ).all()
    )
    for tr in triggers:
        rule = rules_by_id.get(tr.rule_id)
        v = villages_by_id.get(tr.village_id)
        body = render_template(
            "agripulse_trigger_alert",
            kind=tr.kind,
            village_name=v.name if v else str(tr.village_id),
            rule_name=rule.name if rule else "AgriPulse",
            cumulative_mm=str(tr.cumulative_mm),
            threshold_mm=str(tr.threshold_mm),
            window_start=tr.window_start.isoformat(),
        )
        for u in admins:
            strategies.notifications.send(
                db,
                channel="in_app",
                template_key="agripulse_trigger_alert",
                body=body,
                language="hi",
                user_id=u.id,
                related_type="demand_trigger",
                related_id=None,
            )


def _store_demand_estimate_snapshot(
    db: Session,
    *,
    trigger: DemandTrigger,
    rule: AgriPulseRule,
    smap: dict[str, tuple[Any, bool]],
    adoption_override: float | None = None,
    profile_override: list[float] | None = None,
) -> DemandEstimate:
    est = compute_village_demand(
        db,
        rule=rule,
        village_id=trigger.village_id,
        window_start=trigger.window_start,
        window_end=trigger.window_end,
        adoption_rate=float(
            adoption_override
            if adoption_override is not None
            else (rule.adoption_rate or smap["default_adoption_rate"][0])
        ),
        daily_profile=list(
            profile_override
            if profile_override is not None
            else (rule.daily_profile or smap["default_daily_profile"][0])
        ),
    )
    snap = DemandEstimate(
        trigger_id=trigger.id,
        computed_at=now_utc(),
        params={
            "adoption_rate": {"value": est.adoption_rate, "is_assumption": True},
            "daily_profile": {
                "value": profile_override or rule.daily_profile,
                "is_assumption": True,
            },
            "rule_id": rule.id,
        },
        village_id=trigger.village_id,
        service_id=rule.service_id,
        registered_acres=Decimal(str(round(est.registered_acres, 2))),
        served_acres=Decimal(str(round(est.served_acres, 2))),
        booked_acres=Decimal(str(round(est.booked_acres, 2))),
        potential_acres=Decimal(str(round(est.potential_acres, 2))),
        expected_acres=Decimal(str(round(est.expected_total_acres, 2))),
        daily=[
            {
                "day": pt.day.isoformat(),
                "day_offset": pt.day_offset,
                "known_acres": pt.known_acres,
                "expected_additional_acres": pt.expected_additional_acres,
                "total_demand_acres": pt.total_demand_acres,
            }
            for pt in est.daily
        ],
    )
    db.add(snap)
    db.flush()
    return snap


def evaluate_agripulse(
    db: Session,
    *,
    actor: User | None,
    strategies: Strategies,
    open_meteo_transport: httpx.BaseTransport | None = None,
    commit: bool = True,
) -> EvaluateResponse:
    villages = list(
        db.scalars(
            select(Village).where(Village.is_depot.is_(False)).order_by(Village.name.asc())
        ).all()
    )
    villages_by_id = {v.id: v for v in villages}
    rules = list(
        db.scalars(
            select(AgriPulseRule)
            .where(AgriPulseRule.active.is_(True))
            .order_by(AgriPulseRule.id.asc())
        ).all()
    )
    rules_by_id = {r.id: r for r in rules}
    services_by_id = {s.id: s for s in db.scalars(select(Service)).all()}

    _pname, series, season_start, smap = _resolve_provider_and_series(
        db, villages=villages, open_meteo_transport=open_meteo_transport
    )
    ref_today = series.ref_today or today_business()
    lookahead = int(smap["forecast_lookahead_days"][0])
    season_key = f"{series.sim_run_id}:{season_start.isoformat()}"

    created_triggers: list[DemandTrigger] = []

    def _upsert_trigger(
        *,
        rule: AgriPulseRule,
        village: Village,
        kind: str,
        detected_on: date,
        cum_mm: float,
        threshold_mm: float,
        expected_cross_date: date | None,
        window_start: date,
        window_end: date,
    ) -> None:
        existing = db.scalar(
            select(DemandTrigger).where(
                DemandTrigger.rule_id == rule.id,
                DemandTrigger.village_id == village.id,
                DemandTrigger.kind == kind,
                DemandTrigger.sim_run_id == series.sim_run_id,
                DemandTrigger.season_key == season_key,
            )
        )
        if existing is not None:
            return
        tr = DemandTrigger(
            rule_id=rule.id,
            village_id=village.id,
            kind=kind,
            detected_on=detected_on,
            cumulative_mm=Decimal(str(round(cum_mm, 1))),
            threshold_mm=Decimal(str(round(threshold_mm, 1))),
            expected_cross_date=expected_cross_date,
            window_start=window_start,
            window_end=window_end,
            status="open",
            sim_run_id=series.sim_run_id,
            season_key=season_key,
            data_source=series.data_source,
            created_at=now_utc(),
        )
        db.add(tr)
        db.flush()
        _store_demand_estimate_snapshot(db, trigger=tr, rule=rule, smap=smap)
        created_triggers.append(tr)

    for rule in rules:
        if rule.rule_type == "calendar_window":
            if not rule.calendar_start_md:
                continue
            mm_s, dd_s = rule.calendar_start_md.split("-")
            cal_start = date(ref_today.year, int(mm_s), int(dd_s))
            cal_len = int(rule.calendar_length_days or rule.demand_window_days or 15)
            cal_end = cal_start + timedelta(days=cal_len)
            days_until = (cal_start - ref_today).days
            for v in villages:
                # Only trigger calendar rule in villages that actually have registered fields for that crop
                has_crop = db.scalar(
                    select(Field.id)
                    .where(Field.village_id == v.id, Field.crop == rule.crop)
                    .limit(1)
                )
                if has_crop is None:
                    continue
                if cal_start <= ref_today <= cal_end:
                    _upsert_trigger(
                        rule=rule,
                        village=v,
                        kind="crossed",
                        detected_on=ref_today,
                        cum_mm=0.0,
                        threshold_mm=0.0,
                        expected_cross_date=cal_start,
                        window_start=cal_start,
                        window_end=cal_end,
                    )
                elif 0 < days_until <= lookahead:
                    _upsert_trigger(
                        rule=rule,
                        village=v,
                        kind="forecast_warning",
                        detected_on=ref_today,
                        cum_mm=0.0,
                        threshold_mm=0.0,
                        expected_cross_date=cal_start,
                        window_start=cal_start,
                        window_end=cal_end,
                    )
            continue

        thresh = float(rule.threshold_mm or Decimal("100.0"))
        win_days = int(rule.demand_window_days or 5)
        for v in villages:
            obs_pts = series.observations.get(v.id, [])
            fc_pts = series.forecasts.get(v.id, [])
            obs_dates = [d for d, _ in obs_pts]
            obs_mm = [m for _, m in obs_pts]

            if rule.rule_type == "rainfall_rolling":
                r_days = int(rule.rolling_days or 3)
                roll = rolling_sum(obs_mm, r_days) if obs_mm else []
                cross_idx = next((i for i, val in enumerate(roll) if val >= thresh), None)
                cur_val = roll[-1] if roll else 0.0
            else:
                cum_arr = cumulative(obs_mm) if obs_mm else []
                cross_idx = first_crossing_index(cum_arr, thresh)
                cur_val = cum_arr[-1] if cum_arr else 0.0

            if cross_idx is not None:
                c_date = obs_dates[cross_idx]
                _upsert_trigger(
                    rule=rule,
                    village=v,
                    kind="crossed",
                    detected_on=c_date,
                    cum_mm=cur_val,
                    threshold_mm=thresh,
                    expected_cross_date=c_date,
                    window_start=c_date,
                    window_end=c_date + timedelta(days=win_days),
                )
            elif fc_pts:
                fc_vals = [m for _, m in fc_pts]
                offset = project_crossing(cur_val, fc_vals, thresh)
                if offset is not None and 1 <= offset <= lookahead:
                    exp_dt = ref_today + timedelta(days=offset)
                    _upsert_trigger(
                        rule=rule,
                        village=v,
                        kind="forecast_warning",
                        detected_on=ref_today,
                        cum_mm=cur_val,
                        threshold_mm=thresh,
                        expected_cross_date=exp_dt,
                        window_start=exp_dt,
                        window_end=exp_dt + timedelta(days=win_days),
                    )

    _notify_managers_new_triggers(
        db,
        triggers=created_triggers,
        rules_by_id=rules_by_id,
        villages_by_id=villages_by_id,
        strategies=strategies,
    )
    for tr in created_triggers:
        v_obj = villages_by_id.get(tr.village_id)
        v_name = v_obj.name if v_obj else str(tr.village_id)
        r_obj = rules_by_id.get(tr.rule_id)
        svc_obj = services_by_id.get(r_obj.service_id) if r_obj else None
        strategies.events.publish(
            "agripulse_trigger_created",
            {
                "db": db,
                "module": "agripulse",
                "actor_id": actor.id if actor else None,
                "actor_name": actor.name if actor else "AgriPulse",
                "entity_type": "demand_trigger",
                "entity_id": str(tr.id),
                "severity": "warning" if tr.kind == "crossed" else "info",
                "title_en": (
                    f"{v_name} crossed {tr.threshold_mm} mm"
                    if tr.kind == "crossed"
                    else f"{v_name} rainfall forecast warning"
                ),
                "title_hi": (
                    f"{v_name} में {tr.threshold_mm} मिमी वर्षा सीमा पार"
                    if tr.kind == "crossed"
                    else f"{v_name} वर्षा पूर्वानुमान चेतावनी"
                ),
                "detail_en": (
                    f"{svc_obj.name if svc_obj else 'Service'} window "
                    f"{tr.window_start} -> {tr.window_end} ({tr.cumulative_mm} mm)"
                ),
                "detail_hi": (
                    f"{svc_obj.name if svc_obj else 'सेवा'} अवधि "
                    f"{tr.window_start} -> {tr.window_end} ({tr.cumulative_mm} मिमी)"
                ),
            },
        )
    mult_updated = _auto_adjust_travel_multiplier(db, series=series, smap=smap, actor=actor)
    if commit:
        db.commit()

    return EvaluateResponse(
        evaluated_on=ref_today,
        data_source=series.data_source,
        sim_run_id=series.sim_run_id,
        new_triggers_count=len(created_triggers),
        triggers=[
            _trigger_to_out(
                db,
                t,
                rules_by_id=rules_by_id,
                villages_by_id=villages_by_id,
                services_by_id=services_by_id,
            )
            for t in created_triggers
        ],
        stale=series.stale,
        travel_multiplier_updated=mult_updated,
    )


def get_village_rain_summary_map(db: Session) -> dict[UUID, dict[str, Any]]:
    """Lightweight rain summary per village used by both GET /agripulse/overview and GET /geo/villages."""
    villages = list(
        db.scalars(
            select(Village).where(Village.is_depot.is_(False)).order_by(Village.name.asc())
        ).all()
    )
    if not villages:
        return {}
    _pname, series, _season_start, smap = _resolve_provider_and_series(db, villages=villages)
    ref_today = series.ref_today or today_business()

    rain_rule = db.scalar(
        select(AgriPulseRule)
        .where(
            AgriPulseRule.active.is_(True),
            AgriPulseRule.rule_type.in_(["rainfall_cumulative", "rainfall_rolling"]),
        )
        .order_by(AgriPulseRule.id.asc())
    )
    thresh = float(rain_rule.threshold_mm or Decimal("100.0")) if rain_rule else 100.0

    open_triggers = list(
        db.scalars(
            select(DemandTrigger).where(
                DemandTrigger.sim_run_id == series.sim_run_id,
                DemandTrigger.status.in_(["open", "planned"]),
            )
        ).all()
    )
    tr_by_v: dict[UUID, DemandTrigger] = {}
    for tr in open_triggers:
        prev = tr_by_v.get(tr.village_id)
        if prev is None or (prev.kind != "crossed" and tr.kind == "crossed"):
            tr_by_v[tr.village_id] = tr

    lookahead = int(smap["forecast_lookahead_days"][0])
    out: dict[UUID, dict[str, Any]] = {}
    for v in villages:
        obs_pts = series.observations.get(v.id, [])
        fc_pts = series.forecasts.get(v.id, [])
        today_mm = sum(m for d, m in obs_pts if d == ref_today)
        cum_mm = sum(m for _, m in obs_pts)
        pct = round(min(100.0, (cum_mm / thresh * 100.0)) if thresh > 0 else 0.0, 1)
        tr = tr_by_v.get(v.id)
        exp_cross: date | None = None
        if tr is not None and tr.kind == "crossed":
            status = "crossed"
            exp_cross = tr.expected_cross_date or tr.detected_on
        elif cum_mm >= thresh:
            status = "crossed"
            exp_cross = ref_today
        elif tr is not None and tr.kind == "forecast_warning":
            status = "warning"
            exp_cross = tr.expected_cross_date
        else:
            offset = project_crossing(cum_mm, [m for _, m in fc_pts], thresh)
            if offset is not None and 1 <= offset <= lookahead:
                status = "warning"
                exp_cross = ref_today + timedelta(days=offset)
            elif cum_mm > 0:
                status = "building"
            else:
                status = "dry"

        out[v.id] = {
            "today_mm": round(today_mm, 1),
            "cumulative_mm": round(cum_mm, 1),
            "threshold_mm": thresh,
            "pct_of_threshold": pct,
            "status": status,
            "data_source": series.data_source,
            "expected_cross_date": exp_cross,
            "trigger_id": tr.id if tr else None,
        }
    return out


def get_overview(db: Session) -> AgriPulseOverviewResponse:
    villages = list(
        db.scalars(
            select(Village).where(Village.is_depot.is_(False)).order_by(Village.name.asc())
        ).all()
    )
    provider_name, series, season_start, _smap = _resolve_provider_and_series(db, villages=villages)
    summary_map = get_village_rain_summary_map(db)
    sim_out = _simulation_status(db)
    open_count = (
        db.scalar(
            select(func.count(DemandTrigger.id)).where(
                DemandTrigger.sim_run_id == series.sim_run_id,
                DemandTrigger.status == "open",
            )
        )
        or 0
    )
    last_tr = db.scalar(
        select(func.max(DemandTrigger.created_at)).where(
            DemandTrigger.sim_run_id == series.sim_run_id
        )
    )
    items = [
        OverviewVillageItem(
            village_id=v.id,
            name=v.name,
            today_mm=Decimal(str(summary_map[v.id]["today_mm"])),
            cumulative_mm=Decimal(str(summary_map[v.id]["cumulative_mm"])),
            threshold_mm=Decimal(str(summary_map[v.id]["threshold_mm"])),
            pct=float(summary_map[v.id]["pct_of_threshold"]),
            status=summary_map[v.id]["status"],
            expected_cross_date=summary_map[v.id]["expected_cross_date"],
            trigger_id=summary_map[v.id]["trigger_id"],
        )
        for v in villages
    ]
    return AgriPulseOverviewResponse(
        data_source=series.data_source,
        provider=provider_name,
        attribution=series.attribution,
        simulation=sim_out,
        season_start=season_start,
        villages=items,
        open_triggers=int(open_count),
        last_evaluated_at=last_tr,
        stale=series.stale,
    )


def get_rainfall(
    db: Session,
    *,
    village_id: UUID | None = None,
    from_date: date | None = None,
    to_date: date | None = None,
) -> tuple[str, str | None, bool, list[RainfallObservation], list[RainfallForecast]]:
    villages = list(
        db.scalars(
            select(Village).where(Village.is_depot.is_(False)).order_by(Village.name.asc())
        ).all()
    )
    _pname, series, season_start, smap = _resolve_provider_and_series(db, villages=villages)
    f_start = from_date or season_start
    f_end = to_date or (series.ref_today or today_business())
    fc_end = f_end + timedelta(days=int(smap["forecast_lookahead_days"][0]))

    obs_stmt = select(RainfallObservation).where(
        RainfallObservation.sim_run_id == series.sim_run_id,
        RainfallObservation.obs_date >= f_start,
        RainfallObservation.obs_date <= f_end,
    )
    fc_stmt = select(RainfallForecast).where(
        RainfallForecast.sim_run_id == series.sim_run_id,
        RainfallForecast.forecast_date > f_end,
        RainfallForecast.forecast_date <= fc_end,
    )
    if series.sim_run_id == 0:
        obs_stmt = obs_stmt.where(RainfallObservation.source == series.data_source)
        fc_stmt = fc_stmt.where(RainfallForecast.source == series.data_source)
    if village_id is not None:
        obs_stmt = obs_stmt.where(RainfallObservation.village_id == village_id)
        fc_stmt = fc_stmt.where(RainfallForecast.village_id == village_id)

    obs_rows = list(db.scalars(obs_stmt.order_by(RainfallObservation.obs_date.asc())).all())
    fc_rows = list(db.scalars(fc_stmt.order_by(RainfallForecast.forecast_date.asc())).all())
    return series.data_source, series.attribution, series.stale, obs_rows, fc_rows


def add_manual_rainfall(
    db: Session,
    payload: ManualRainfallCreate,
    actor: User,
) -> RainfallObservation:
    v = db.get(Village, payload.village_id)
    if v is None or v.is_depot:
        raise NotFoundError("Village not found")
    row = db.scalar(
        select(RainfallObservation).where(
            RainfallObservation.village_id == payload.village_id,
            RainfallObservation.obs_date == payload.date,
            RainfallObservation.source == "manual",
            RainfallObservation.sim_run_id == 0,
        )
    )
    if row is None:
        row = RainfallObservation(
            village_id=payload.village_id,
            obs_date=payload.date,
            mm=payload.mm,
            source="manual",
            sim_run_id=0,
            created_by=actor.id,
        )
        db.add(row)
        before = None
    else:
        before = {"mm": str(row.mm)}
        row.mm = payload.mm
        row.created_by = actor.id
    db.flush()
    write_audit(
        db,
        actor_id=actor.id,
        entity="rainfall_observation",
        entity_id=payload.village_id,
        action="manual_logged",
        before=before,
        after={"date": payload.date.isoformat(), "mm": str(payload.mm)},
    )
    db.commit()
    db.refresh(row)
    return row


def sync_open_meteo(
    db: Session,
    actor: User | None = None,
    *,
    open_meteo_transport: httpx.BaseTransport | None = None,
) -> RainfallSyncResponse:
    smap = get_settings_map(db)
    season_start_md = str(smap["season_start_md"][0])
    lookahead = int(smap["forecast_lookahead_days"][0])
    season_start = _season_start_for(today_business(), season_start_md)
    villages = list(
        db.scalars(
            select(Village).where(Village.is_depot.is_(False)).order_by(Village.name.asc())
        ).all()
    )
    provider = OpenMeteoProvider(transport=open_meteo_transport)
    synced = 0
    stale_count = 0
    for v in villages:
        ok, used_stale = provider.sync_village(
            db, v, season_start=season_start, lookahead_days=lookahead, force=True
        )
        if ok:
            synced += 1
        if used_stale:
            stale_count += 1
    if actor is not None:
        write_audit(
            db,
            actor_id=actor.id,
            entity="weather_cache",
            entity_id=actor.id,
            action="open_meteo_synced",
            after={"synced": synced, "stale": stale_count},
        )
    db.commit()
    return RainfallSyncResponse(
        provider="open_meteo",
        synced_villages=synced,
        stale_villages=stale_count,
        attribution="Weather data by Open-Meteo.com (CC BY 4.0)",
    )


def list_scenarios(db: Session) -> list[RainfallScenario]:
    return list(db.scalars(select(RainfallScenario).order_by(RainfallScenario.id.asc())).all())


def start_simulation(
    db: Session,
    payload: SimulationStartRequest,
    actor: User | None,
    strategies: Strategies,
) -> EvaluateResponse:
    scen = db.get(RainfallScenario, payload.scenario_id)
    if scen is None:
        raise NotFoundError("Scenario not found")

    # Mark any active run finished cleanly
    for active in db.scalars(select(SimulationRun).where(SimulationRun.status == "active")).all():
        active.status = "finished"
    db.flush()

    seed_val = int(payload.seed if payload.seed is not None else scen.definition.get("seed", 42))
    start_dt = payload.sim_start_date or (
        date.fromisoformat(str(scen.definition["start_date"]))
        if scen.definition.get("start_date")
        else date(today_business().year, 6, 15)
    )
    run = SimulationRun(
        scenario_id=scen.id,
        seed=seed_val,
        sim_start_date=start_dt,
        sim_today=start_dt,
        status="active",
        created_by=actor.id if actor else None,
        created_at=now_utc(),
    )
    db.add(run)
    db.flush()

    villages = list(
        db.scalars(
            select(Village).where(Village.is_depot.is_(False)).order_by(Village.name.asc())
        ).all()
    )
    slug_to_v = {_village_slug(v): v for v in villages}
    series_by_slug = generate_scenario_series(
        definition=scen.definition,
        village_keys=sorted(slug_to_v.keys()),
        start_date=start_dt,
        seed=seed_val,
    )
    src = (
        str(scen.definition.get("data_source", "open_meteo_archive"))
        if scen.definition.get("type") == "historical_replay"
        else "simulated"
    )
    now = now_utc()
    for idx_v, (slug, pts) in enumerate(sorted(series_by_slug.items())):
        v = slug_to_v[slug]
        for obs_dt, mm in pts:
            db.add(
                RainfallObservation(
                    village_id=v.id,
                    obs_date=obs_dt,
                    mm=Decimal(str(round(mm, 1))),
                    source=src,
                    sim_run_id=run.id,
                    created_by=actor.id if actor else None,
                    created_at=now,
                )
            )
        fc_vals = generate_forecast_series(
            true_future_daily=[m for _, m in pts],
            seed=seed_val + 1000 + idx_v,
        )
        for (obs_dt, _), fmm in zip(pts, fc_vals, strict=True):
            db.add(
                RainfallForecast(
                    village_id=v.id,
                    forecast_date=obs_dt,
                    mm=Decimal(str(round(fmm, 1))),
                    issued_at=now,
                    source=src,
                    sim_run_id=run.id,
                )
            )
    db.flush()
    if actor is not None:
        write_audit(
            db,
            actor_id=actor.id,
            entity="simulation_run",
            entity_id=actor.id,
            action="started",
            after={"run_id": run.id, "scenario": scen.name, "seed": seed_val},
        )
    return evaluate_agripulse(db, actor=actor, strategies=strategies, commit=True)


def advance_simulation(
    db: Session,
    days: int,
    actor: User | None,
    strategies: Strategies,
) -> SimulationAdvanceResponse:
    run, _scen = _active_sim_and_scenario(db)
    if run is None:
        raise ConflictError("No active simulation run", code="INVALID_STATE_TRANSITION")

    all_new: list[TriggerOut] = []
    for _ in range(days):
        run.sim_today = run.sim_today + timedelta(days=1)
        db.flush()
        ev_res = evaluate_agripulse(db, actor=actor, strategies=strategies, commit=False)
        all_new.extend(ev_res.triggers)
    db.commit()
    return SimulationAdvanceResponse(simulation=_simulation_status(db), new_triggers=all_new)


def reset_simulation(db: Session, actor: User | None) -> SimulationStatusOut:
    active_runs = list(
        db.scalars(select(SimulationRun).where(SimulationRun.status == "active")).all()
    )
    for run in active_runs:
        run.status = "reset"
        for tr in db.scalars(select(DemandTrigger).where(DemandTrigger.sim_run_id == run.id)).all():
            tr.status = "resolved"
    if actor is not None:
        write_audit(
            db,
            actor_id=actor.id,
            entity="simulation_run",
            entity_id=actor.id,
            action="reset",
            after={"reset_runs": [r.id for r in active_runs]},
        )
    db.commit()
    return _simulation_status(db)


def generate_synthetic_demand(
    db: Session,
    payload: SimulationGenerateDemandRequest,
    actor: User,
    strategies: Strategies,
) -> SimulationGenerateDemandResponse:
    if not get_settings().demo_tools:
        raise ForbiddenError("Demo tools disabled (DEMO_TOOLS=false)")
    tr = db.get(DemandTrigger, payload.trigger_id)
    if tr is None:
        raise NotFoundError("Demand trigger not found")
    rule = db.get(AgriPulseRule, tr.rule_id)
    if rule is None:
        raise NotFoundError("AgriPulse rule not found")

    from app.modules.bookings.service import create_booking_internal

    est = compute_village_demand(
        db,
        rule=rule,
        village_id=tr.village_id,
        window_start=tr.window_start,
        window_end=tr.window_end,
        adoption_rate=float(rule.adoption_rate),
        daily_profile=list(rule.daily_profile),
    )
    target_acres = est.expected_total_acres * float(payload.pct_of_expected)
    # Find unbooked fields in this village for this crop
    open_field_ids = set(
        db.scalars(
            select(Booking.field_id).where(
                Booking.service_id == rule.service_id,
                Booking.status.in_(["requested", "scheduled", "in_progress"]),
            )
        ).all()
    )
    fields = list(
        db.scalars(
            select(Field)
            .where(Field.village_id == tr.village_id, Field.crop == rule.crop)
            .order_by(Field.id.asc())
        ).all()
    )
    created_ids: list[UUID] = []
    accum = 0.0
    for idx, fld in enumerate(fields):
        if fld.id in open_field_ids:
            continue
        if accum >= target_acres and created_ids:
            break
        req_day = tr.window_start + timedelta(
            days=idx % max(1, (tr.window_end - tr.window_start).days)
        )
        bk = create_booking_internal(
            db,
            BookingCreate(
                farmer_id=fld.farmer_id,
                field_id=fld.id,
                service_id=rule.service_id,
                source="agripulse_demo",
                requested_date=req_day,
                notes=f"Synthetic AgriPulse burst for trigger #{tr.id}",
            ),
            actor=actor,
            strategies=strategies,
        )
        created_ids.append(bk.id)
        accum += float(fld.area_acres)

    return SimulationGenerateDemandResponse(
        trigger_id=tr.id,
        created_bookings=len(created_ids),
        booking_ids=created_ids,
    )


def list_triggers(
    db: Session,
    *,
    status_filter: str | None = None,
    kind_filter: str | None = None,
    limit: int = 50,
    offset: int = 0,
) -> tuple[list[TriggerOut], int]:
    run, _ = _active_sim_and_scenario(db)
    smap = get_settings_map(db)
    provider_name = str(smap["provider"][0])
    sim_id = run.id if (provider_name == "simulated" and run is not None) else 0

    stmt = select(DemandTrigger).where(DemandTrigger.sim_run_id == sim_id)
    if status_filter:
        stmt = stmt.where(DemandTrigger.status == status_filter)
    if kind_filter:
        stmt = stmt.where(DemandTrigger.kind == kind_filter)

    total = db.scalar(select(func.count()).select_from(stmt.subquery())) or 0
    rows = list(
        db.scalars(
            stmt.order_by(DemandTrigger.detected_on.desc(), DemandTrigger.id.desc())
            .limit(limit)
            .offset(offset)
        ).all()
    )
    rules_by_id = {r.id: r for r in db.scalars(select(AgriPulseRule)).all()}
    villages_by_id = {v.id: v for v in db.scalars(select(Village)).all()}
    services_by_id = {s.id: s for s in db.scalars(select(Service)).all()}
    items = [
        _trigger_to_out(
            db,
            tr,
            rules_by_id=rules_by_id,
            villages_by_id=villages_by_id,
            services_by_id=services_by_id,
        )
        for tr in rows
    ]
    return items, int(total)


def get_trigger_detail(db: Session, trigger_id: int) -> tuple[TriggerOut, DemandEstimate | None]:
    tr = db.get(DemandTrigger, trigger_id)
    if tr is None:
        raise NotFoundError("Demand trigger not found")
    est = db.scalar(
        select(DemandEstimate)
        .where(DemandEstimate.trigger_id == tr.id)
        .order_by(DemandEstimate.computed_at.desc(), DemandEstimate.id.desc())
    )
    return _trigger_to_out(db, tr), est


def compute_village_demand(
    db: Session,
    *,
    rule: AgriPulseRule,
    village_id: UUID,
    window_start: date,
    window_end: date,
    adoption_rate: float,
    daily_profile: list[float],
    exclude_booking_ids: set[UUID] | None = None,
) -> Any:
    fields = list(
        db.scalars(
            select(Field).where(Field.village_id == village_id, Field.crop == rule.crop)
        ).all()
    )
    field_ids = [f.id for f in fields]
    field_areas = [f.area_acres for f in fields]

    served_acres = 0.0
    booked_acres = 0.0
    known_by_day: dict[date, float] = {}

    if field_ids:
        smap = get_settings_map(db)
        season_start = _season_start_for(window_start, str(smap["season_start_md"][0]))
        season_start_dt = datetime.combine(
            season_start, time(0, 0), tzinfo=get_business_tz()
        ).astimezone(UTC)

        served_sum = db.scalar(
            select(func.coalesce(func.sum(Booking.area_acres), 0))
            .join(Job, Job.booking_id == Booking.id)
            .where(
                Booking.field_id.in_(field_ids),
                Booking.service_id == rule.service_id,
                Job.status == "verified",
                Job.completed_at >= season_start_dt,
            )
        )
        served_acres = float(served_sum or 0)

        open_stmt = select(Booking).where(
            Booking.field_id.in_(field_ids),
            Booking.service_id == rule.service_id,
            Booking.status.in_(["requested", "scheduled", "in_progress"]),
        )
        if exclude_booking_ids:
            open_stmt = open_stmt.where(Booking.id.not_in(exclude_booking_ids))
        open_bks = list(db.scalars(open_stmt).all())
        booked_acres = sum(float(b.area_acres) for b in open_bks)
        for b in open_bks:
            known_by_day[b.requested_date] = known_by_day.get(b.requested_date, 0.0) + float(
                b.area_acres
            )

    return estimate_demand(
        field_areas=field_areas,
        served_acres=served_acres,
        booked_acres=booked_acres,
        adoption_rate=adoption_rate,
        daily_profile=daily_profile,
        window_start=window_start,
        known_by_day=known_by_day,
    )


def get_demand_estimate(
    db: Session,
    *,
    trigger_id: int | None = None,
    rule_id: int | None = None,
    village_ids: list[UUID] | None = None,
    adoption_override: float | None = None,
    profile_override: list[float] | None = None,
) -> DemandEstimateResponse:
    smap = get_settings_map(db)
    if trigger_id is not None:
        tr = db.get(DemandTrigger, trigger_id)
        if tr is None:
            raise NotFoundError("Demand trigger not found")
        rule = db.get(AgriPulseRule, tr.rule_id)
        if rule is None:
            raise NotFoundError("AgriPulse rule not found")
        target_vids = village_ids or [tr.village_id]
        w_start, w_end = tr.window_start, tr.window_end
    elif rule_id is not None:
        rule = db.get(AgriPulseRule, rule_id)
        if rule is None:
            raise NotFoundError("AgriPulse rule not found")
        target_vids = village_ids or list(
            db.scalars(select(Village.id).where(Village.is_depot.is_(False))).all()
        )
        w_start = today_business()
        w_end = w_start + timedelta(days=int(rule.demand_window_days))
    else:
        raise ValidationAppError("Provide either trigger_id or rule_id")

    adoption = float(
        adoption_override
        if adoption_override is not None
        else (rule.adoption_rate or smap["default_adoption_rate"][0])
    )
    profile = list(
        profile_override
        if profile_override is not None
        else (rule.daily_profile or smap["default_daily_profile"][0])
    )
    villages_by_id = {v.id: v for v in db.scalars(select(Village)).all()}

    v_outs: list[VillageDemandOut] = []
    total_expected = 0.0
    for vid in target_vids:
        v = villages_by_id.get(vid)
        if v is None or v.is_depot:
            continue
        res = compute_village_demand(
            db,
            rule=rule,
            village_id=vid,
            window_start=w_start,
            window_end=w_end,
            adoption_rate=adoption,
            daily_profile=profile,
        )
        total_expected += res.expected_total_acres
        v_outs.append(
            VillageDemandOut(
                village_id=vid,
                village_name=v.name,
                service_id=rule.service_id,
                registered_acres=res.registered_acres,
                served_acres=res.served_acres,
                booked_acres=res.booked_acres,
                potential_acres=res.potential_acres,
                adoption_rate=res.adoption_rate,
                expected_total_acres=res.expected_total_acres,
                daily=[
                    DailyDemandOut(
                        day=pt.day,
                        day_offset=pt.day_offset,
                        known_acres=pt.known_acres,
                        expected_additional_acres=pt.expected_additional_acres,
                        total_demand_acres=pt.total_demand_acres,
                    )
                    for pt in res.daily
                ],
            )
        )

    return DemandEstimateResponse(
        trigger_id=trigger_id,
        rule_id=rule.id,
        service_id=rule.service_id,
        window_start=w_start,
        window_end=w_end,
        assumptions={
            "adoption_rate": {"value": adoption, "is_assumption": True},
            "daily_profile": {"value": profile, "is_assumption": True},
            "disclaimer": "Transparent formula estimate based on configurable assumptions; not a validated forecast.",
        },
        total_expected_acres=round(total_expected, 2),
        villages=v_outs,
    )


def _compute_day_capacity_for_service(
    db: Session,
    *,
    service: Service,
    target_day: date,
    demand_village_weights: dict[UUID, float] | None,
    strategies: Strategies,
    shift_hours: float,
    utilisation_factor: float,
) -> DailyCapacityOut:
    machines = list(db.scalars(select(Machine).where(Machine.status == "available")).all())
    req_types = {r.machine_type: r.qty for r in service.requirements}
    pool_sizes: dict[str, int] = {}
    for mtype, qty in req_types.items():
        cnt = sum(1 for m in machines if m.type == mtype)
        pool_key = "tractors" if mtype == "tractor" else mtype
        pool_sizes[pool_key] = cnt // max(1, qty)

    if service.needs_operator:
        req_skills = set(req_types.keys())
        leave_ids = set(
            db.scalars(
                select(OperatorLeave.operator_id).where(
                    OperatorLeave.from_date <= target_day,
                    OperatorLeave.to_date >= target_day,
                )
            ).all()
        )
        weekday = target_day.weekday()
        ops = list(db.scalars(select(Operator).where(Operator.is_active.is_(True))).all())
        eligible_ops = 0
        for op in ops:
            if op.id in leave_ids:
                continue
            if weekday not in (op.works_days or []):
                continue
            if req_skills and not req_skills.issubset(set(op.skills or [])):
                continue
            eligible_ops += 1
        pool_sizes["operators"] = eligible_ops

    # Mean job minutes from fields or nominal 3 acres
    throughput = float(service.throughput_acres_per_hour or Decimal("1.5"))
    mean_acres = 3.0
    if demand_village_weights:
        f_areas = list(
            db.scalars(
                select(Field.area_acres).where(
                    Field.village_id.in_(list(demand_village_weights.keys()))
                )
            ).all()
        )
        if f_areas:
            mean_acres = sum(float(a) for a in f_areas) / len(f_areas)
    avg_job_minutes = (mean_acres / max(0.1, throughput)) * 60.0

    # Demand-weighted travel overhead across affected villages
    fixed_provider = isinstance(strategies.travel_time, FixedTravelTimeProvider)
    if fixed_provider or not demand_village_weights:
        travel_overhead = 25.0
    else:
        primary_mtype = "combine_harvester" if "combine_harvester" in req_types else "tractor"
        vids = list(demand_village_weights.keys())
        if len(vids) == 1:
            depot = db.scalar(select(Village).where(Village.is_depot.is_(True)))
            origin = depot.id if depot else vids[0]
            travel_overhead = strategies.travel_time.travel_minutes(
                origin, vids[0], primary_mtype, db=db
            )
        else:
            weighted_sum = 0.0
            total_w = 0.0
            for v1 in vids:
                w1 = max(0.1, demand_village_weights[v1])
                nearest_other = min(
                    strategies.travel_time.travel_minutes(v1, v2, primary_mtype, db=db)
                    for v2 in vids
                    if v2 != v1
                )
                weighted_sum += w1 * nearest_other
                total_w += w1
            travel_overhead = weighted_sum / max(0.1, total_w)

    # Committed acres by existing scheduled/in_progress allocations that day
    tz = get_business_tz()
    d_start = datetime.combine(target_day, time(0, 0), tzinfo=tz).astimezone(UTC)
    d_end = d_start + timedelta(days=1)
    committed_sum = db.scalar(
        select(func.coalesce(func.sum(Booking.area_acres), 0)).where(
            Booking.service_id == service.id,
            Booking.status.in_(["scheduled", "in_progress"]),
            Booking.id.in_(
                select(BookingAllocation.booking_id).where(
                    BookingAllocation.status == "active",
                    func.upper(BookingAllocation.during) > d_start,
                    func.lower(BookingAllocation.during) < d_end,
                )
            ),
        )
    )
    committed_acres = float(committed_sum or 0.0)

    cap = compute_daily_capacity(
        pool_sizes=pool_sizes,
        shift_hours=shift_hours,
        utilisation_factor=utilisation_factor,
        throughput_acres_per_hour=throughput,
        avg_job_minutes=avg_job_minutes,
        travel_overhead_minutes=travel_overhead,
        committed_acres=committed_acres,
    )
    return DailyCapacityOut(
        day=target_day,
        service_id=service.id,
        service_name=service.name,
        units=cap.units,
        bottleneck_pool=cap.bottleneck_pool,
        pool_sizes=cap.pool_sizes,
        effective_minutes=cap.effective_minutes,
        avg_job_minutes=cap.avg_job_minutes,
        travel_overhead_minutes=cap.travel_overhead_minutes,
        efficiency=cap.efficiency,
        capacity_acres_day=cap.capacity_acres_day,
        committed_acres=cap.committed_acres,
        remaining_capacity_acres=cap.remaining_capacity_acres,
    )


def get_capacity(
    db: Session,
    *,
    service_id: UUID,
    from_date: date,
    to_date: date,
    strategies: Strategies,
) -> CapacityResponse:
    if to_date < from_date:
        raise ValidationAppError("to date must be on or after from date")
    service = db.scalar(
        select(Service).options(selectinload(Service.requirements)).where(Service.id == service_id)
    )
    if service is None:
        raise NotFoundError("Service not found")
    smap = get_settings_map(db)
    shift_hours = float(smap["shift_hours"][0])
    util_factor = float(smap["utilisation_factor"][0])

    days: list[DailyCapacityOut] = []
    cur = from_date
    while cur <= to_date:
        days.append(
            _compute_day_capacity_for_service(
                db,
                service=service,
                target_day=cur,
                demand_village_weights=None,
                strategies=strategies,
                shift_hours=shift_hours,
                utilisation_factor=util_factor,
            )
        )
        cur += timedelta(days=1)
    return CapacityResponse(service_id=service_id, from_date=from_date, to_date=to_date, days=days)


def preview_plan(
    db: Session,
    payload: PlanPreviewRequest,
    *,
    strategies: Strategies,
    exclude_booking_ids: set[UUID] | None = None,
) -> PlanPreviewResponse:
    smap = get_settings_map(db)
    run, _ = _active_sim_and_scenario(db)
    sim_id = run.id if (str(smap["provider"][0]) == "simulated" and run is not None) else 0

    if payload.trigger_ids:
        triggers = list(
            db.scalars(select(DemandTrigger).where(DemandTrigger.id.in_(payload.trigger_ids))).all()
        )
        if not triggers:
            raise NotFoundError("No matching demand triggers found")
    else:
        triggers = list(
            db.scalars(
                select(DemandTrigger)
                .where(DemandTrigger.sim_run_id == sim_id, DemandTrigger.status == "open")
                .order_by(DemandTrigger.id.asc())
            ).all()
        )

    ov = payload.overrides or PlanOverrides()
    util_factor = float(ov.utilisation_factor or smap["utilisation_factor"][0])
    shift_hours = float(ov.shift_hours or smap["shift_hours"][0])

    if triggers:
        w_start = payload.window_start or min(t.window_start for t in triggers)
        w_end = payload.window_end or max(t.window_end for t in triggers)
    else:
        w_start = payload.window_start or today_business()
        w_end = payload.window_end or (w_start + timedelta(days=5))

    rules_by_id = {r.id: r for r in db.scalars(select(AgriPulseRule)).all()}
    services_by_id = {
        s.id: s
        for s in db.scalars(select(Service).options(selectinload(Service.requirements))).all()
    }
    villages_by_id = {v.id: v for v in db.scalars(select(Village)).all()}

    # Aggregate daily demand by (service_id, day) & village totals
    svc_day_demand: dict[tuple[UUID, date], float] = {}
    svc_village_demand: dict[tuple[UUID, UUID], float] = {}
    expected_additional_total = 0.0
    per_trigger_demand: list[dict[str, Any]] = []

    for tr in triggers:
        rule = rules_by_id.get(tr.rule_id)
        if rule is None:
            continue
        adopt = float(ov.adoption_rate if ov.adoption_rate is not None else rule.adoption_rate)
        prof = list(ov.daily_profile if ov.daily_profile is not None else rule.daily_profile)
        est = compute_village_demand(
            db,
            rule=rule,
            village_id=tr.village_id,
            window_start=tr.window_start,
            window_end=tr.window_end,
            adoption_rate=adopt,
            daily_profile=prof,
            exclude_booking_ids=exclude_booking_ids,
        )
        per_trigger_demand.append(
            {
                "trigger_id": tr.id,
                "village_id": str(tr.village_id),
                "village_name": villages_by_id[tr.village_id].name
                if tr.village_id in villages_by_id
                else "",
                "service_id": str(rule.service_id),
                "potential_acres": est.potential_acres,
                "expected_total_acres": est.expected_total_acres,
            }
        )
        for pt in est.daily:
            if w_start <= pt.day <= w_end:
                key = (rule.service_id, pt.day)
                svc_day_demand[key] = svc_day_demand.get(key, 0.0) + pt.total_demand_acres
                expected_additional_total += pt.expected_additional_acres
        svc_village_demand[(rule.service_id, tr.village_id)] = (
            svc_village_demand.get((rule.service_id, tr.village_id), 0.0) + est.expected_total_acres
        )
        if rule.follow_up_service_id and rule.follow_up_area_pct:
            fu_map = compute_follow_up_demand(
                primary_daily=est.daily,
                follow_up_area_pct=rule.follow_up_area_pct,
                lag_days=2,
            )
            for fday, facres in fu_map.items():
                if w_start <= fday <= w_end:
                    key = (rule.follow_up_service_id, fday)
                    svc_day_demand[key] = svc_day_demand.get(key, 0.0) + facres

    affected_sids = sorted({sid for sid, _ in svc_day_demand}, key=str)
    if not affected_sids:
        sd = db.scalar(select(Service).where(Service.code == "seed_drill"))
        if sd:
            affected_sids = [sd.id]

    capacity_days: list[dict[str, Any]] = []
    shortage_rows: list[tuple[date, str, str, float, float, str | None]] = []
    bottleneck_summary: dict[str, int] = {}

    cur = w_start
    while cur <= w_end:
        for sid in affected_sids:
            svc = services_by_id.get(sid)
            if svc is None:
                continue
            vw = {
                vid: amt for (s_k, vid), amt in svc_village_demand.items() if s_k == sid and amt > 0
            }
            cap = _compute_day_capacity_for_service(
                db,
                service=svc,
                target_day=cur,
                demand_village_weights=vw or None,
                strategies=strategies,
                shift_hours=shift_hours,
                utilisation_factor=util_factor,
            )
            capacity_days.append(cap.model_dump(mode="json"))
            dem = svc_day_demand.get((sid, cur), 0.0)
            shortage_rows.append(
                (cur, str(sid), svc.name, dem, cap.remaining_capacity_acres, cap.bottleneck_pool)
            )
            if cap.bottleneck_pool:
                bottleneck_summary[cap.bottleneck_pool] = (
                    bottleneck_summary.get(cap.bottleneck_pool, 0) + 1
                )
        cur += timedelta(days=1)

    shortages = detect_shortages(shortage_rows)
    shortage_dicts = [
        {
            "day": s.day.isoformat(),
            "service_id": s.service_id,
            "service_name": s.service_name,
            "demand_acres": s.demand_acres,
            "remaining_capacity_acres": s.remaining_capacity_acres,
            "shortage_acres": s.shortage_acres,
            "bottleneck_pool": s.bottleneck_pool,
        }
        for s in shortages
    ]

    # Greedy pre-positioning moves (using GeoRoute travel_time seam)
    depot = db.scalar(select(Village).where(Village.is_depot.is_(True)))
    all_machines = list(db.scalars(select(Machine)).all())
    idle_cands = [
        IdleMachineCandidate(
            machine_id=str(m.id),
            machine_code=m.code,
            machine_type=m.type,
            current_village_id=str(m.current_village_id or (depot.id if depot else "")),
            current_village_name=(
                villages_by_id[m.current_village_id].name
                if m.current_village_id and m.current_village_id in villages_by_id
                else (depot.name if depot else "Yard")
            ),
        )
        for m in all_machines
        if m.status == "available" and (m.current_village_id or depot)
    ]
    demand_targets: list[VillageDemandTarget] = []
    for (sid, vid), amt in svc_village_demand.items():
        if amt <= 0 or vid not in villages_by_id:
            continue
        svc = services_by_id.get(sid)
        mtype = (
            "combine_harvester"
            if svc and any(r.machine_type == "combine_harvester" for r in svc.requirements)
            else "tractor"
        )
        demand_targets.append(
            VillageDemandTarget(
                village_id=str(vid),
                village_name=villages_by_id[vid].name,
                machine_type=mtype,
                unmet_acres=amt,
                estimated_jobs=max(1, int(round(amt / 3.0))),
            )
        )

    def _travel_str(u_s: str, v_s: str, mt: str) -> float:
        return strategies.travel_time.travel_minutes(UUID(u_s), UUID(v_s), mt, db=db)

    moves = greedy_preposition_machines(
        demand_targets=demand_targets,
        idle_machines=idle_cands,
        travel_minutes_fn=_travel_str,
        depot_village_id=str(depot.id) if depot else None,
    )

    # Pre-season service, in-service workshop machines, operator leaves, low spares, clusters
    outlook = get_maintenance_outlook(db, window_start=w_start, window_end=w_end)
    pre_serv = [
        {"machine_id": str(m.machine_id), "code": m.code, "hours_remaining": m.hours_remaining}
        for m in outlook.machines
        if m.risk_level == "high" and m.status == "available"
    ]
    in_serv = [
        {"machine_id": str(m.id), "code": m.code, "type": m.type, "status": m.status}
        for m in all_machines
        if m.status == "in_service"
    ]
    leaves = list(
        db.scalars(
            select(OperatorLeave).where(
                OperatorLeave.from_date <= w_end,
                OperatorLeave.to_date >= w_start,
            )
        ).all()
    )
    op_alerts: list[dict[str, Any]] = []
    if leaves:
        op_alerts.append(
            {
                "reason": "operator_leaves",
                "count": len(leaves),
                "rationale": f"{len(leaves)} operator leave(s) overlap the {w_start}..{w_end} demand window.",
            }
        )
    if "operators" in bottleneck_summary:
        op_alerts.append(
            {
                "reason": "operator_bottleneck",
                "days": bottleneck_summary["operators"],
                "rationale": "Operators are the smallest resource pool on high-demand days.",
            }
        )

    low_spares = [
        {
            "id": str(sp.id),
            "name": sp.name,
            "sku": sp.sku,
            "qty_on_hand": sp.qty_on_hand,
            "reorder_level": sp.reorder_level,
        }
        for sp in db.scalars(
            select(SparePart).where(SparePart.qty_on_hand <= SparePart.reorder_level)
        ).all()
    ]

    vids_with_demand = sorted({t.village_id for t in demand_targets})
    clusters: list[dict[str, Any]] = []
    if len(vids_with_demand) >= 2:
        for i, u in enumerate(vids_with_demand):
            for v in vids_with_demand[i + 1 :]:
                tm = _travel_str(u, v, "tractor")
                if tm <= 35.0:
                    clusters.append(
                        {
                            "pair": f"{villages_by_id[UUID(u)].name} <-> {villages_by_id[UUID(v)].name}",
                            "minutes": round(tm, 1),
                        }
                    )

    avg_overhead = (
        sum(d["travel_overhead_minutes"] for d in capacity_days) / len(capacity_days)
        if capacity_days
        else 0.0
    )
    shortage_total = sum(s.shortage_acres for s in shortages)
    recs_raw = generate_recommendations(
        moves=moves,
        pre_service_machines=pre_serv,
        in_service_machines=in_serv,
        operators_on_leave_or_bottleneck=op_alerts,
        shift_end_hour=int(min(20, 6 + round(shift_hours))),
        travel_overhead_minutes=avg_overhead,
        adjacent_clusters=clusters,
        low_spare_parts=low_spares,
        expected_additional_acres=expected_additional_total,
        shortage_total_acres=shortage_total,
    )
    recs = [
        PlanRecommendationOut(
            id=r.id,
            type=r.type,
            title=r.title,
            rationale=r.rationale,
            impact=r.impact,
            params=r.params,
            status=r.status,
        )
        for r in recs_raw
    ]

    # Proposed allocations from pending bookings matching triggered services & villages (ranked via FairQueue)
    from app.modules.fairqueue.service import rank_pending_bookings

    proposed: list[dict[str, Any]] = []
    triggered_vids = {tr.village_id for tr in triggers}
    ranked_entries, _cfg = rank_pending_bookings(db, strategies=strategies)
    bk_map = {
        str(b.id): b for b in db.scalars(select(Booking).where(Booking.status == "requested")).all()
    }
    fld_map = {f.id: f for f in db.scalars(select(Field)).all()}
    for entry in ranked_entries:
        b = bk_map.get(entry.booking_id)
        if b is None:
            continue
        f = fld_map.get(b.field_id)
        if triggered_vids and (f is None or f.village_id not in triggered_vids):
            continue
        if affected_sids and b.service_id not in affected_sids:
            continue
        proposed.append(
            {
                "booking_id": str(b.id),
                "service_id": str(b.service_id),
                "village_id": str(f.village_id) if f else None,
                "requested_date": b.requested_date.isoformat(),
                "area_acres": str(b.area_acres),
                "fairqueue_rank": entry.rank,
                "fairqueue_score": entry.score,
            }
        )

    data_src = triggers[0].data_source if triggers else str(smap["provider"][0])
    return PlanPreviewResponse(
        trigger_ids=[t.id for t in triggers],
        window_start=w_start,
        window_end=w_end,
        data_source=data_src,
        inputs={
            "utilisation_factor": {"value": util_factor, "is_assumption": True},
            "shift_hours": {"value": shift_hours, "is_assumption": False},
            "adoption_override": ov.adoption_rate,
            "daily_profile_override": ov.daily_profile,
        },
        demand={
            "per_trigger": per_trigger_demand,
            "total_expected_additional_acres": round(expected_additional_total, 2),
        },
        capacity={"days": capacity_days},
        shortages=shortage_dicts,
        bottlenecks=bottleneck_summary,
        recommendations=recs,
        proposed_allocations=proposed,
    )


def create_plan(
    db: Session,
    payload: PlanPreviewRequest,
    actor: User,
    strategies: Strategies,
) -> AgriPulsePlan:
    preview = preview_plan(db, payload, strategies=strategies)
    plan = AgriPulsePlan(
        trigger_ids=preview.trigger_ids,
        window_start=preview.window_start,
        window_end=preview.window_end,
        status="draft",
        created_by=actor.id,
        created_at=now_utc(),
        inputs=preview.inputs,
        demand=preview.demand,
        capacity=preview.capacity,
        shortages=preview.shortages,
        bottlenecks=preview.bottlenecks,
        recommendations=[r.model_dump(mode="json") for r in preview.recommendations],
        proposed_allocations=preview.proposed_allocations,
    )
    db.add(plan)
    db.flush()
    for tid in preview.trigger_ids:
        tr = db.get(DemandTrigger, tid)
        if tr is not None and tr.status == "open":
            tr.status = "planned"
    write_audit(
        db,
        actor_id=actor.id,
        entity="agripulse_plan",
        entity_id=actor.id,
        action="created",
        after={"plan_id": plan.id, "trigger_ids": plan.trigger_ids},
    )
    db.commit()
    db.refresh(plan)
    return plan


def list_plans(db: Session, *, limit: int = 50, offset: int = 0) -> tuple[list[AgriPulsePlan], int]:
    total = db.scalar(select(func.count(AgriPulsePlan.id))) or 0
    rows = list(
        db.scalars(
            select(AgriPulsePlan).order_by(AgriPulsePlan.id.desc()).limit(limit).offset(offset)
        ).all()
    )
    return rows, int(total)


def get_plan(db: Session, plan_id: int) -> AgriPulsePlan:
    plan = db.get(AgriPulsePlan, plan_id)
    if plan is None:
        raise NotFoundError("AgriPulse plan not found")
    return plan


def approve_plan(
    db: Session,
    plan_id: int,
    actor: User,
    *,
    strategies: Strategies | None = None,
) -> AgriPulsePlan:
    plan = get_plan(db, plan_id)
    if plan.status != "draft":
        raise ConflictError(
            f"Only draft plans can be approved (current='{plan.status}')",
            code="INVALID_STATE_TRANSITION",
        )
    plan.status = "approved"
    write_audit(
        db,
        actor_id=actor.id,
        entity="agripulse_plan",
        entity_id=actor.id,
        action="approved",
        before={"status": "draft"},
        after={"status": "approved", "plan_id": plan.id},
    )
    strat = strategies or build_default_strategies()
    strat.events.publish(
        "agripulse_plan_approved",
        {
            "db": db,
            "module": "agripulse",
            "actor_id": actor.id,
            "actor_name": actor.name,
            "entity_type": "agripulse_plan",
            "entity_id": str(plan.id),
            "severity": "success",
            "title_en": f"AgriPulse plan #{plan.id} approved",
            "title_hi": f"एग्रीपल्स योजना #{plan.id} स्वीकृत",
            "detail_en": f"Window {plan.window_start} -> {plan.window_end}",
            "detail_hi": f"अवधि {plan.window_start} -> {plan.window_end}",
        },
    )
    db.commit()
    db.refresh(plan)
    return plan


def discard_plan(db: Session, plan_id: int, actor: User) -> AgriPulsePlan:
    plan = get_plan(db, plan_id)
    if plan.status == "applied":
        raise ConflictError("Applied plans cannot be discarded", code="INVALID_STATE_TRANSITION")
    before = plan.status
    plan.status = "discarded"
    write_audit(
        db,
        actor_id=actor.id,
        entity="agripulse_plan",
        entity_id=actor.id,
        action="discarded",
        before={"status": before},
        after={"status": "discarded", "plan_id": plan.id},
    )
    db.commit()
    db.refresh(plan)
    return plan


def apply_recommendation(
    db: Session,
    plan_id: int,
    rec_id: str,
    actor: User,
    strategies: Strategies,
) -> AgriPulsePlan:
    from app.modules.fleet.schemas import MachineLocationUpdate
    from app.modules.fleet.service import update_machine_location

    plan = get_plan(db, plan_id)
    if plan.status == "discarded":
        raise ConflictError("Cannot act on a discarded plan", code="INVALID_STATE_TRANSITION")
    recs = [dict(r) for r in (plan.recommendations or [])]
    target = next((r for r in recs if r.get("id") == rec_id), None)
    if target is None:
        raise NotFoundError("Recommendation not found in plan")
    if target.get("status") == "applied":
        return plan

    if target.get("type") == "MOVE_MACHINE":
        params = target.get("params") or {}
        m_id = UUID(str(params["machine_id"]))
        v_id = UUID(str(params["to_village_id"]))
        update_machine_location(
            db,
            m_id,
            MachineLocationUpdate(
                village_id=v_id,
                note=f"AgriPulse plan #{plan.id} pre-positioning ({rec_id})",
            ),
            actor,
            strategies,
        )

    target["status"] = "applied"
    target["acted_by"] = str(actor.id)
    target["acted_at"] = now_utc().isoformat()
    plan.recommendations = recs
    write_audit(
        db,
        actor_id=actor.id,
        entity="agripulse_plan",
        entity_id=actor.id,
        action="recommendation_applied",
        after={"plan_id": plan.id, "rec_id": rec_id, "type": target.get("type")},
    )
    strategies.events.publish(
        "agripulse_recommendation_applied",
        {
            "db": db,
            "module": "agripulse",
            "actor_id": actor.id,
            "actor_name": actor.name,
            "entity_type": "agripulse_plan",
            "entity_id": str(plan.id),
            "severity": "success",
            "title_en": f"Plan #{plan.id}: {target.get('title', rec_id)}",
            "title_hi": f"योजना #{plan.id}: सिफारिश लागू ({target.get('type')})",
            "detail_en": str(target.get("rationale") or "Recommendation applied"),
            "detail_hi": str(target.get("impact") or "सिफारिश सफलतापूर्वक लागू हुई"),
        },
    )
    db.commit()
    db.refresh(plan)
    return plan


def dismiss_recommendation(
    db: Session,
    plan_id: int,
    rec_id: str,
    reason: str,
    actor: User,
) -> AgriPulsePlan:
    plan = get_plan(db, plan_id)
    recs = [dict(r) for r in (plan.recommendations or [])]
    target = next((r for r in recs if r.get("id") == rec_id), None)
    if target is None:
        raise NotFoundError("Recommendation not found in plan")

    target["status"] = "dismissed"
    target["acted_by"] = str(actor.id)
    target["acted_at"] = now_utc().isoformat()
    target["dismiss_reason"] = reason
    plan.recommendations = recs
    write_audit(
        db,
        actor_id=actor.id,
        entity="agripulse_plan",
        entity_id=actor.id,
        action="recommendation_dismissed",
        after={"plan_id": plan.id, "rec_id": rec_id},
        reason=reason,
    )
    db.commit()
    db.refresh(plan)
    return plan


def apply_plan_allocations(
    db: Session,
    plan_id: int,
    payload: ApplyAllocationsRequest,
    actor: User,
    strategies: Strategies,
) -> ApplyAllocationsResponse:
    from app.modules.bookings.service import schedule_booking
    from app.modules.fairqueue.service import _candidate_slots

    plan = get_plan(db, plan_id)
    if plan.status not in {"approved", "applied"}:
        raise ConflictError(
            "Plan must be approved by a manager/owner before applying allocations",
            code="INVALID_STATE_TRANSITION",
        )

    prev_summary = dict(plan.applied_summary or {})
    prev_done = set(prev_summary.get("scheduled_booking_ids") or [])
    items = list(plan.proposed_allocations or [])
    if payload.max is not None:
        items = items[: payload.max]

    scheduled_cnt = 0
    skipped_cnt = 0
    already_cnt = 0
    outcomes: list[dict[str, Any]] = []

    for item in items:
        bid_str = str(item["booking_id"])
        bid = UUID(bid_str)
        booking = db.get(Booking, bid)
        if booking is None or booking.status != "requested" or bid_str in prev_done:
            already_cnt += 1
            outcomes.append({"booking_id": bid_str, "outcome": "already_scheduled"})
            continue

        slots = _candidate_slots(booking.requested_date, booking.est_duration_minutes)
        booked = False
        last_reason = "No feasible slot found"
        for slot_start in slots:
            try:
                schedule_booking(
                    db,
                    bid,
                    BookingScheduleRequest(start=slot_start),
                    actor,
                    strategies,
                )
                prev_done.add(bid_str)
                scheduled_cnt += 1
                booked = True
                outcomes.append(
                    {
                        "booking_id": bid_str,
                        "outcome": "scheduled",
                        "start": slot_start.isoformat(),
                    }
                )
                break
            except Exception as exc:  # noqa: BLE001
                db.rollback()
                # Re-attach plan after rollback of single booking transaction
                plan = get_plan(db, plan_id)
                last_reason = str(exc)

        if not booked:
            skipped_cnt += 1
            outcomes.append(
                {
                    "booking_id": bid_str,
                    "outcome": "skipped",
                    "reason": last_reason,
                }
            )

    plan.status = "applied"
    plan.applied_summary = {
        "scheduled_booking_ids": sorted(prev_done),
        "last_run_at": now_utc().isoformat(),
        "scheduled_count": len(prev_done),
    }
    write_audit(
        db,
        actor_id=actor.id,
        entity="agripulse_plan",
        entity_id=actor.id,
        action="allocations_applied",
        after={"plan_id": plan.id, "scheduled_now": scheduled_cnt, "skipped_now": skipped_cnt},
    )
    db.commit()
    return ApplyAllocationsResponse(
        plan_id=plan.id,
        status=plan.status,
        scheduled_count=scheduled_cnt,
        skipped_count=skipped_cnt,
        already_scheduled_count=already_cnt,
        outcomes=outcomes,
    )


def notify_farmers_for_trigger(
    db: Session,
    trigger_id: int,
    payload: NotifyFarmersRequest,
    actor: User,
    strategies: Strategies,
) -> NotifyFarmersResponse:
    tr = db.get(DemandTrigger, trigger_id)
    if tr is None:
        raise NotFoundError("Demand trigger not found")
    rule = db.get(AgriPulseRule, tr.rule_id)
    if rule is None:
        raise NotFoundError("AgriPulse rule not found")
    svc = db.get(Service, rule.service_id)
    smap = get_settings_map(db)
    cooldown_hours = float(smap["notify_cooldown_hours"][0])
    cutoff = now_utc() - timedelta(hours=cooldown_hours)

    target_vids = payload.village_ids or [tr.village_id]
    rows = db.execute(
        select(Farmer, User, Village)
        .join(User, Farmer.user_id == User.id)
        .join(Village, Farmer.village_id == Village.id)
        .where(
            Farmer.village_id.in_(target_vids),
            Farmer.id.in_(
                select(Field.farmer_id).where(
                    Field.crop == rule.crop, Field.village_id.in_(target_vids)
                )
            ),
        )
        .order_by(Village.name.asc(), Farmer.id.asc())
    ).all()

    recent_farmer_ids = set(
        db.scalars(
            select(Notification.farmer_id).where(
                Notification.template_key == "agripulse_farmer_outreach",
                Notification.created_at >= cutoff,
                Notification.farmer_id.is_not(None),
            )
        ).all()
    )

    by_village: dict[str, int] = {}
    samples: list[str] = []
    sent_count = 0
    skipped_cooldown = 0

    for farmer, fuser, village in rows:
        if (
            payload.max_per_village is not None
            and by_village.get(village.name, 0) >= payload.max_per_village
        ):
            continue
        if farmer.id in recent_farmer_ids:
            skipped_cooldown += 1
            continue
        body = render_template(
            "agripulse_farmer_outreach",
            farmer_name=fuser.name,
            village_name=village.name,
            service_name=svc.name if svc else "सेवा",
            window_start=tr.window_start.strftime("%d-%m-%Y"),
            window_end=tr.window_end.strftime("%d-%m-%Y"),
        )
        by_village[village.name] = by_village.get(village.name, 0) + 1
        sent_count += 1
        if len(samples) < 3:
            samples.append(body)

        if not payload.dry_run:
            strategies.notifications.send(
                db,
                channel="whatsapp",
                template_key="agripulse_farmer_outreach",
                body=body,
                language="hi",
                farmer_id=farmer.id,
                user_id=fuser.id,
                related_type="demand_trigger",
                related_id=None,
            )

    if not payload.dry_run:
        write_audit(
            db,
            actor_id=actor.id,
            entity="demand_trigger",
            entity_id=actor.id,
            action="farmers_notified",
            after={
                "trigger_id": tr.id,
                "recipients": sent_count,
                "skipped_cooldown": skipped_cooldown,
            },
        )
        strategies.events.publish(
            "agripulse_outreach_sent",
            {
                "db": db,
                "module": "agripulse",
                "actor_id": actor.id,
                "actor_name": actor.name,
                "entity_type": "demand_trigger",
                "entity_id": str(tr.id),
                "severity": "success",
                "title_en": f"AgriPulse Hindi outreach sent to {sent_count} farmer(s)",
                "title_hi": f"{sent_count} किसानों को एग्रीपल्स संदेश भेजा गया",
                "detail_en": f"Trigger #{tr.id}; {skipped_cooldown} skipped by cooldown",
                "detail_hi": f"ट्रिगर #{tr.id}; {skipped_cooldown} कूलडाउन में",
            },
        )
        db.commit()

    return NotifyFarmersResponse(
        trigger_id=tr.id,
        dry_run=payload.dry_run,
        total_recipients=sent_count,
        skipped_cooldown=skipped_cooldown,
        by_village=by_village,
        sample_messages=samples,
    )


def _machine_outlook_item(
    db: Session,
    m: Machine,
    *,
    w_start: date,
    w_end: date,
    preloaded_breakdowns: list[Breakdown] | None = None,
    preloaded_recent_jobs: list[Job] | None = None,
) -> MaintenanceMachineOutlookOut:
    now = now_utc()
    cutoff_90d = now - timedelta(days=90)
    cutoff_14d = now - timedelta(days=14)

    all_bds = (
        preloaded_breakdowns
        if preloaded_breakdowns is not None
        else list(
            db.scalars(
                select(Breakdown)
                .where(Breakdown.machine_id == m.id)
                .order_by(Breakdown.reported_at.asc())
            ).all()
        )
    )
    bds_90d = sum(1 for b in all_bds if ensure_utc(b.reported_at) >= cutoff_90d)
    bd_hours = [
        float(b.engine_hours_at_report) for b in all_bds if b.engine_hours_at_report is not None
    ]
    mtbf_val = mtbf(bd_hours)

    # Projected daily hours from recent 14-day completed/verified jobs or nominal demand share
    recent_jobs = (
        preloaded_recent_jobs
        if preloaded_recent_jobs is not None
        else list(
            db.scalars(
                select(Job).where(
                    Job.primary_machine_id == m.id,
                    Job.ended_at >= cutoff_14d,
                    Job.end_meter.is_not(None),
                    Job.start_meter.is_not(None),
                )
            ).all()
        )
    )
    recent_hrs = sum(max(0.0, float(j.end_meter - j.start_meter)) for j in recent_jobs)
    proj_daily = (
        round(recent_hrs / 14.0, 2)
        if recent_hrs > 0
        else (3.5 if m.type in {"tractor", "combine_harvester"} else 1.5)
    )

    rem_hrs = hours_to_service(
        engine_hours=float(m.engine_hours),
        last_service_at_hours=float(m.last_service_at_hours),
        service_interval_hours=float(m.service_interval_hours),
    )
    cross_dt = projected_crossing_date(
        hours_remaining=rem_hrs,
        projected_daily_hours=proj_daily,
        start_date=w_start,
    )
    r_lvl, r_reason = risk_level(
        hours_remaining=rem_hrs,
        service_interval_hours=float(m.service_interval_hours),
        projected_crossing=cross_dt,
        window_end=w_end,
        breakdowns_90d=bds_90d,
    )

    return MaintenanceMachineOutlookOut(
        machine_id=m.id,
        code=m.code,
        type=m.type,
        status=m.status,
        engine_hours=m.engine_hours,
        last_service_at_hours=m.last_service_at_hours,
        service_interval_hours=m.service_interval_hours,
        hours_remaining=rem_hrs,
        projected_daily_hours=proj_daily,
        projected_crossing_date=cross_dt,
        breakdowns_90d=bds_90d,
        mtbf_hours=mtbf_val,
        insufficient_data=(mtbf_val is None),
        risk_level=r_lvl,
        rationale=r_reason,
        confidence="rule_based",
    )


def get_maintenance_outlook(
    db: Session,
    *,
    window_start: date | None = None,
    window_end: date | None = None,
) -> MaintenanceOutlookResponse:
    w_start = window_start or today_business()
    w_end = window_end or (w_start + timedelta(days=7))
    machines = list(db.scalars(select(Machine).order_by(Machine.code.asc())).all())
    cutoff_14d = now_utc() - timedelta(days=14)
    bd_by_m: dict[UUID, list[Breakdown]] = {}
    for bd in db.scalars(select(Breakdown).order_by(Breakdown.reported_at.asc())).all():
        bd_by_m.setdefault(bd.machine_id, []).append(bd)
    jobs_by_m: dict[UUID, list[Job]] = {}
    for jb in db.scalars(
        select(Job).where(
            Job.primary_machine_id.is_not(None),
            Job.ended_at >= cutoff_14d,
            Job.end_meter.is_not(None),
            Job.start_meter.is_not(None),
        )
    ).all():
        if jb.primary_machine_id is not None:
            jobs_by_m.setdefault(jb.primary_machine_id, []).append(jb)

    return MaintenanceOutlookResponse(
        window_start=w_start,
        window_end=w_end,
        confidence="rule_based",
        machines=[
            _machine_outlook_item(
                db,
                m,
                w_start=w_start,
                w_end=w_end,
                preloaded_breakdowns=bd_by_m.get(m.id, []),
                preloaded_recent_jobs=jobs_by_m.get(m.id, []),
            )
            for m in machines
        ],
    )


def get_machine_maintenance_outlook(db: Session, machine_id: UUID) -> MaintenanceMachineOutlookOut:
    m = db.get(Machine, machine_id)
    if m is None:
        raise NotFoundError("Machine not found")
    w_start = today_business()
    w_end = w_start + timedelta(days=7)
    return _machine_outlook_item(db, m, w_start=w_start, w_end=w_end)


def get_farmer_my_alerts(db: Session, user: User) -> list[FarmerAlertItem]:
    farmer = get_farmer_by_user(db, user)
    fields = list(db.scalars(select(Field).where(Field.farmer_id == farmer.id)).all())
    my_vids = {farmer.village_id} | {f.village_id for f in fields}
    my_crops = {f.crop for f in fields}

    run, _ = _active_sim_and_scenario(db)
    smap = get_settings_map(db)
    sim_id = run.id if (str(smap["provider"][0]) == "simulated" and run is not None) else 0

    triggers = list(
        db.scalars(
            select(DemandTrigger).where(
                DemandTrigger.sim_run_id == sim_id,
                DemandTrigger.status.in_(["open", "planned"]),
                DemandTrigger.village_id.in_(my_vids),
            )
        ).all()
    )
    rules_by_id = {r.id: r for r in db.scalars(select(AgriPulseRule)).all()}
    villages_by_id = {
        v.id: v for v in db.scalars(select(Village).where(Village.id.in_(my_vids))).all()
    }
    services_by_id = {s.id: s for s in db.scalars(select(Service)).all()}

    alerts: list[FarmerAlertItem] = []
    for tr in triggers:
        rule = rules_by_id.get(tr.rule_id)
        if rule is None:
            continue
        if my_crops and rule.crop not in my_crops:
            continue
        v = villages_by_id.get(tr.village_id)
        svc = services_by_id.get(rule.service_id)
        vname = v.name if v else ""
        sname = svc.name if svc else "सेवा"
        alerts.append(
            FarmerAlertItem(
                trigger_id=tr.id,
                kind=tr.kind,
                village_id=tr.village_id,
                village_name=vname,
                crop=rule.crop,
                service_id=rule.service_id,
                service_name=sname,
                window_start=tr.window_start,
                window_end=tr.window_end,
                cumulative_mm=tr.cumulative_mm,
                threshold_mm=tr.threshold_mm,
                data_source=tr.data_source,
                message_hi=(
                    f"{vname} में {rule.crop} के लिए {sname} की उपयुक्त अवधि "
                    f"{tr.window_start.strftime('%d-%m')} से {tr.window_end.strftime('%d-%m')} तक है।"
                ),
            )
        )
    return alerts


def list_rules(db: Session) -> list[AgriPulseRule]:
    return list(db.scalars(select(AgriPulseRule).order_by(AgriPulseRule.id.asc())).all())


def create_rule(db: Session, payload: RuleCreate, actor: User) -> AgriPulseRule:
    svc = db.get(Service, payload.service_id)
    if svc is None:
        raise NotFoundError("Service not found")
    if abs(sum(payload.daily_profile) - 1.0) > 1e-4:
        raise ValidationAppError("daily_profile must sum to 1.0")
    rule = AgriPulseRule(
        name=payload.name,
        rule_type=payload.rule_type,
        crop=payload.crop,
        service_id=payload.service_id,
        threshold_mm=payload.threshold_mm,
        rolling_days=payload.rolling_days,
        calendar_start_md=payload.calendar_start_md,
        calendar_length_days=payload.calendar_length_days,
        demand_window_days=payload.demand_window_days,
        adoption_rate=payload.adoption_rate,
        daily_profile=payload.daily_profile,
        follow_up_service_id=payload.follow_up_service_id,
        follow_up_area_pct=payload.follow_up_area_pct,
        active=payload.active,
        created_at=now_utc(),
    )
    db.add(rule)
    db.flush()
    write_audit(
        db,
        actor_id=actor.id,
        entity="agripulse_rule",
        entity_id=actor.id,
        action="created",
        after={"rule_id": rule.id, "name": rule.name},
    )
    db.commit()
    db.refresh(rule)
    return rule


def update_rule(db: Session, rule_id: int, payload: RuleUpdate, actor: User) -> AgriPulseRule:
    rule = db.get(AgriPulseRule, rule_id)
    if rule is None:
        raise NotFoundError("AgriPulse rule not found")
    data = payload.model_dump(exclude_unset=True)
    if "daily_profile" in data and data["daily_profile"] is not None:
        if abs(sum(data["daily_profile"]) - 1.0) > 1e-4:
            raise ValidationAppError("daily_profile must sum to 1.0")
    before = {k: getattr(rule, k) for k in data}
    for k, v in data.items():
        setattr(rule, k, v)
    write_audit(
        db,
        actor_id=actor.id,
        entity="agripulse_rule",
        entity_id=actor.id,
        action="updated",
        before=before,
        after=data,
    )
    db.commit()
    db.refresh(rule)
    return rule
