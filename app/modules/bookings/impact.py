"""Read-only Booking Impact View aggregating FairQueue, GeoRoute, AgriPulse, FieldProof, Billing & Activity."""

from __future__ import annotations

from datetime import datetime, time
from decimal import Decimal
from typing import Any
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.algorithms.billing_rules import compute_billing
from app.algorithms.fairqueue_scoring import FairQueueParams, FairQueueWeights, rank_queue
from app.core.config import get_settings
from app.core.exceptions import NotFoundError
from app.core.strategies import FixedTravelTimeProvider, Strategies
from app.core.time_utils import get_business_tz, now_utc
from app.modules.activity.models import ActivityEvent
from app.modules.agripulse.models import AgriPulseRule
from app.modules.agripulse.schemas import PlanPreviewRequest
from app.modules.agripulse.service import (
    compute_village_demand,
    get_village_rain_summary_map,
    preview_plan,
)
from app.modules.auth.models import User
from app.modules.bookings.models import Booking
from app.modules.bookings.schemas import (
    BookingImpactResponse,
    ImpactAgriPulseMetrics,
    ImpactAgriPulseSummary,
    ImpactBillingLine,
    ImpactBillingSummary,
    ImpactBookingSummary,
    ImpactDisplacedBooking,
    ImpactFairQueueSummary,
    ImpactFieldProofSummary,
    ImpactGeoRouteSummary,
    ImpactNearestMachine,
)
from app.modules.fairqueue.service import (
    _build_entries_and_meta,
    _load_active_overrides,
    get_active_config,
)
from app.modules.fieldproof.service import get_fp_settings
from app.modules.geo.graph import get_matrix_cache
from app.modules.geo.service import get_nearest_machines, get_route
from app.modules.master.models import Farmer, FarmerGroup, Field, GroupRate, Service, Village
from app.modules.notifications.models import Notification


def get_booking_impact(
    db: Session,
    booking_id: UUID,
    strategies: Strategies,
) -> BookingImpactResponse:
    booking = db.get(Booking, booking_id)
    if booking is None:
        raise NotFoundError("Booking not found")

    field = db.get(Field, booking.field_id)
    farmer = db.get(Farmer, booking.farmer_id)
    farmer_user = db.get(User, farmer.user_id) if farmer else None
    village = db.get(Village, field.village_id) if field else None
    service = db.scalar(
        select(Service)
        .options(selectinload(Service.requirements))
        .where(Service.id == booking.service_id)
    )
    if field is None or farmer is None or village is None or service is None:
        raise NotFoundError("Related booking entities not found")

    # 1. Billing & estimate via billing_rules
    group_rate_val: Decimal | None = None
    group_name: str | None = None
    if booking.group_id is not None:
        gr = db.scalar(
            select(GroupRate).where(
                GroupRate.group_id == booking.group_id,
                GroupRate.service_id == service.id,
            )
        )
        grp = db.get(FarmerGroup, booking.group_id)
        group_name = grp.name if grp else None
        if gr is not None:
            group_rate_val = gr.rate

    est_hours = Decimal(booking.est_duration_minutes) / Decimal("60")
    bill_calc = compute_billing(
        service_code=service.code,
        verified_hours=est_hours,
        verified_acres=booking.area_acres,
        rate=service.rate,
        group_rate=group_rate_val,
        unbillable_downtime_hours=Decimal("0.00"),
    )
    eff_rate = group_rate_val if group_rate_val is not None else service.rate

    booking_summary = ImpactBookingSummary(
        id=booking.id,
        status=booking.status,
        service_id=service.id,
        service_code=service.code,
        service_name=service.name,
        farmer_id=farmer.id,
        farmer_name=farmer_user.name if farmer_user else "Farmer",
        village_id=village.id,
        village_name=village.name,
        area_acres=booking.area_acres,
        entered_value=field.entered_value,
        entered_unit=field.entered_unit,
        requested_date=booking.requested_date,
        est_duration_minutes=booking.est_duration_minutes,
        est_amount=bill_calc.total,
    )

    billing_summary = ImpactBillingSummary(
        lines=[
            ImpactBillingLine(
                description=ln.description,
                formula=ln.formula,
                qty=ln.qty,
                unit=ln.unit,
                rate=ln.rate,
                amount=ln.amount,
            )
            for ln in bill_calc.lines
        ],
        total=bill_calc.total,
        tax=Decimal("0.00"),
        group_rate_applied=group_rate_val is not None,
        group_name=group_name,
        effective_rate=eff_rate,
    )

    # 2. FairQueue rank & displaced bookings
    ref_now = now_utc()
    cfg = get_active_config(db)
    fixed_provider = isinstance(strategies.travel_time, FixedTravelTimeProvider)
    weights = FairQueueWeights.from_dict(cfg.weights)
    params = FairQueueParams.from_dict(cfg.params, fixed_provider=fixed_provider)
    overrides = _load_active_overrides(db, ref_now)

    inputs_with, meta_with = _build_entries_and_meta(
        db, strategies=strategies, params=params, now=ref_now
    )
    ranked_with = rank_queue(inputs_with, params, weights, ref_now, overrides=overrides)
    b_str = str(booking.id)
    me_entry = next((r for r in ranked_with if r.booking_id == b_str), None)

    if me_entry is not None:
        inputs_without, _ = _build_entries_and_meta(
            db,
            strategies=strategies,
            params=params,
            exclude_booking_ids={booking.id},
            now=ref_now,
        )
        ranked_without = rank_queue(inputs_without, params, weights, ref_now, overrides=overrides)
        old_ranks = {r.booking_id: r.rank for r in ranked_without}
        displaced_all: list[ImpactDisplacedBooking] = []
        for r in ranked_with:
            if r.booking_id == b_str:
                continue
            old_r = old_ranks.get(r.booking_id)
            if old_r is not None and r.rank > old_r:
                m = meta_with[r.booking_id]
                displaced_all.append(
                    ImpactDisplacedBooking(
                        booking_id=UUID(r.booking_id),
                        farmer_name=m["farmer_user"].name,
                        village_name=m["village"].name,
                        old_rank=old_r,
                        new_rank=r.rank,
                    )
                )
        displaced_all.sort(key=lambda d: d.new_rank)
        u_src = meta_with[b_str].get("urgency_source", "crop_window")
        fq_summary = ImpactFairQueueSummary(
            in_queue=True,
            rank=me_entry.rank,
            queue_size=len(ranked_with),
            score=round(me_entry.score, 4),
            factors={
                k: ({**v.as_dict(), "source": u_src} if k == "U" else v.as_dict())
                for k, v in me_entry.factors.items()
            },
            urgency_source=u_src,
            flags=me_entry.flags,
            displaced_count=len(displaced_all),
            displaced_top_5=displaced_all[:5],
        )
    else:
        fq_summary = ImpactFairQueueSummary(
            in_queue=False,
            rank=None,
            queue_size=len(ranked_with),
        )

    # 3. GeoRoute: nearest 3 feasible machines, depot travel, and route
    target_start = booking.preferred_window_start or datetime.combine(
        booking.requested_date,
        time(get_settings().business_day_start_hour + 2, 0),
        tzinfo=get_business_tz(),
    )
    nearest_resp = get_nearest_machines(
        db,
        village_id=village.id,
        service_id=service.id,
        start=target_start,
        strategies=strategies,
    )
    feasible_top3 = [m for m in nearest_resp.items if m.feasible][:3]
    if not feasible_top3:
        feasible_top3 = nearest_resp.items[:3]

    snap = get_matrix_cache().get_snapshot(db)
    req_types = {r.machine_type for r in (service.requirements or [])}
    primary_mtype = (
        "combine_harvester"
        if "combine_harvester" in req_types
        else ("tractor" if "tractor" in req_types else next(iter(req_types), "tractor"))
    )
    depot_id = snap.depot_id
    depot_travel = (
        round(snap.travel_minutes(depot_id, village.id, primary_mtype), 1)
        if depot_id is not None
        else 0.0
    )
    route_data: dict[str, Any] | None = None
    if depot_id is not None and depot_id != village.id:
        route_data = get_route(
            db, from_id=depot_id, to_id=village.id, machine_type=primary_mtype
        ).model_dump(mode="json")

    georoute_summary = ImpactGeoRouteSummary(
        nearest_machines=[
            ImpactNearestMachine(
                machine_id=m.machine_id,
                code=m.code,
                type=m.type,
                current_village_name=m.current_village_name,
                travel_minutes=m.travel_minutes,
                feasible=m.feasible,
                earliest_feasible_start=m.earliest_feasible_start,
            )
            for m in feasible_top3
        ],
        depot_travel_minutes=depot_travel,
        route=route_data,
    )

    # 4. AgriPulse: village rain status + before/after known, expected_additional, shortage_days
    rain_map = get_village_rain_summary_map(db)
    v_rain = rain_map.get(village.id, {})
    rule = db.scalar(
        select(AgriPulseRule)
        .where(
            AgriPulseRule.service_id == service.id,
            AgriPulseRule.crop == field.crop,
            AgriPulseRule.active.is_(True),
        )
        .limit(1)
    ) or db.scalar(
        select(AgriPulseRule)
        .where(AgriPulseRule.service_id == service.id, AgriPulseRule.active.is_(True))
        .limit(1)
    )

    before_known = 0.0
    after_known = 0.0
    before_exp = 0.0
    after_exp = 0.0
    before_shortage = 0
    after_shortage = 0
    if rule is not None:
        prof = list(rule.daily_profile or [0.3, 0.3, 0.2, 0.12, 0.08])
        adopt = float(rule.adoption_rate or 0.6)
        w_start = booking.requested_date
        w_end = w_start + __import__("datetime").timedelta(days=max(1, len(prof) - 1))
        d_before = compute_village_demand(
            db,
            rule=rule,
            village_id=village.id,
            window_start=w_start,
            window_end=w_end,
            adoption_rate=adopt,
            daily_profile=prof,
            exclude_booking_ids={booking.id},
        )
        d_after = compute_village_demand(
            db,
            rule=rule,
            village_id=village.id,
            window_start=w_start,
            window_end=w_end,
            adoption_rate=adopt,
            daily_profile=prof,
            exclude_booking_ids=None,
        )
        before_known = round(sum(p.known_acres for p in d_before.daily), 2)
        after_known = round(sum(p.known_acres for p in d_after.daily), 2)
        before_exp = round(d_before.expected_total_acres, 2)
        after_exp = round(d_after.expected_total_acres, 2)

    p_req = PlanPreviewRequest()
    prev_before = preview_plan(db, p_req, strategies=strategies, exclude_booking_ids={booking.id})
    prev_after = preview_plan(db, p_req, strategies=strategies, exclude_booking_ids=None)
    before_shortage = len({s.day for s in prev_before.shortages})
    after_shortage = len({s.day for s in prev_after.shortages})

    agripulse_summary = ImpactAgriPulseSummary(
        data_source=str(v_rain.get("data_source", prev_after.data_source)),
        village_status=str(v_rain.get("status", "dry")),
        cumulative_mm=float(v_rain.get("cumulative_mm", 0.0)),
        threshold_mm=float(v_rain.get("threshold_mm", 100.0)),
        expected_cross_date=v_rain.get("expected_cross_date"),
        before=ImpactAgriPulseMetrics(
            known_acres=before_known,
            expected_additional_acres=before_exp,
            shortage_days=before_shortage,
        ),
        after=ImpactAgriPulseMetrics(
            known_acres=after_known,
            expected_additional_acres=after_exp,
            shortage_days=after_shortage,
        ),
    )

    # 5. FieldProof requirements
    fp_settings = get_fp_settings(db)
    req_cats = list(fp_settings.get("required_photo_categories", ["field_after"]))
    req_ev = [f"Photo: {cat}" for cat in req_cats]
    req_ev.append("GPS end location")
    if service.billing_basis == "hour":
        req_ev.append("Start & End hour-meter readings")
    else:
        req_ev.append("Verified area in acres (or boundary trace)")

    fp_summary = ImpactFieldProofSummary(
        billing_basis=service.billing_basis,
        required_photo_categories=req_cats,
        required_evidence=req_ev,
    )

    # 6. Notifications & Timeline for this booking
    notifs = list(
        db.scalars(
            select(Notification)
            .where(Notification.related_id == booking.id)
            .order_by(Notification.created_at.desc())
            .limit(20)
        ).all()
    )
    events = list(
        db.scalars(
            select(ActivityEvent)
            .where(
                ActivityEvent.entity_type == "booking",
                ActivityEvent.entity_id == str(booking.id),
            )
            .order_by(ActivityEvent.id.desc())
            .limit(30)
        ).all()
    )

    return BookingImpactResponse(
        booking=booking_summary,
        fairqueue=fq_summary,
        georoute=georoute_summary,
        agripulse=agripulse_summary,
        fieldproof=fp_summary,
        billing=billing_summary,
        notifications=[
            {
                "id": str(n.id),
                "channel": n.channel,
                "template_key": n.template_key,
                "language": n.language,
                "body": n.body,
                "status": n.status,
                "created_at": n.created_at.isoformat(),
            }
            for n in notifs
        ],
        timeline=[
            {
                "id": ev.id,
                "at": ev.at.isoformat(),
                "module": ev.module,
                "title_en": ev.title_en,
                "title_hi": ev.title_hi,
                "detail_en": ev.detail_en,
                "detail_hi": ev.detail_hi,
                "severity": ev.severity,
            }
            for ev in events
        ],
    )
