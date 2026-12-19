from datetime import UTC, date, datetime, time, timedelta
from decimal import Decimal
from typing import Any
from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.orm import Session, selectinload

from app.algorithms.fairqueue_scoring import (
    BookingInputs,
    FairQueueParams,
    FairQueueWeights,
    OverrideInfo,
    RankedEntry,
    rank_queue,
    validate_weights,
)
from app.core.audit import write_audit
from app.core.config import get_settings
from app.core.exceptions import ConflictError, ForbiddenError, NotFoundError, ValidationAppError
from app.core.strategies import FixedTravelTimeProvider, Strategies
from app.core.time_utils import ensure_utc, get_business_tz, now_utc, to_business_tz, today_business
from app.modules.auth.models import User
from app.modules.bookings.models import Booking, BookingAllocation
from app.modules.bookings.schemas import BookingScheduleRequest
from app.modules.bookings.service import schedule_booking
from app.modules.fairqueue.models import FairQueueConfig, FairQueueDecision, QueueOverride
from app.modules.fairqueue.schemas import (
    AllocateNextItemResult,
    AllocateNextRequest,
    AllocateNextResponse,
    FactorDetailOut,
    FairQueueCompareResponse,
    FairQueueConfigUpdateRequest,
    FairQueueEntryOut,
    FairQueueExplainResponse,
    FairQueueFlagsOut,
    FairQueueListResponse,
    FairQueueOverrideBrief,
    FairQueueSimulateRequest,
    FairQueueSimulateResponse,
    FarmerPositionItem,
    OverrideCreateRequest,
    PublicQueueItem,
    PublicQueueResponse,
    SimulateEntryOut,
    WhyNotHigherOut,
)
from app.modules.fleet.models import Machine
from app.modules.geo.graph import get_matrix_cache
from app.modules.jobs.models import Job
from app.modules.master.models import Farmer, Field, Service, Village
from app.modules.master.service import get_farmer_by_user


def _short_code(booking_id: UUID) -> str:
    return f"BK-{str(booking_id).replace('-', '')[:6].upper()}"


def _season_bounds_utc(ref_date: date, params: FairQueueParams) -> tuple[datetime, datetime]:
    """Return UTC (start, end) covering the current agricultural season (monsoon or winter)."""
    tz = get_business_tz()
    m, d = ref_date.month, ref_date.day
    ms = (params.monsoon_start_month, params.monsoon_start_day)
    me = (params.monsoon_end_month, params.monsoon_end_day)
    if ms <= (m, d) <= me:
        start_local = datetime(ref_date.year, ms[0], ms[1], 0, 0, tzinfo=tz)
        end_local = datetime(ref_date.year, me[0], me[1], 23, 59, 59, tzinfo=tz)
    else:
        # Winter spans Nov 1 -> Mar 31 across year boundary
        if (m, d) >= (params.winter_start_month, params.winter_start_day):
            start_local = datetime(
                ref_date.year, params.winter_start_month, params.winter_start_day, 0, 0, tzinfo=tz
            )
            end_local = datetime(
                ref_date.year + 1,
                params.winter_end_month,
                params.winter_end_day,
                23,
                59,
                59,
                tzinfo=tz,
            )
        else:
            start_local = datetime(
                ref_date.year - 1,
                params.winter_start_month,
                params.winter_start_day,
                0,
                0,
                tzinfo=tz,
            )
            end_local = datetime(
                ref_date.year, params.winter_end_month, params.winter_end_day, 23, 59, 59, tzinfo=tz
            )
    return start_local.astimezone(UTC), end_local.astimezone(UTC)


def get_active_config(db: Session) -> FairQueueConfig:
    cfg = db.scalar(select(FairQueueConfig).where(FairQueueConfig.is_active.is_(True)))
    if cfg is not None:
        return cfg
    # Safe in-memory fallback when config table has not been seeded yet
    return FairQueueConfig(
        version=0,
        weights=FairQueueWeights().as_dict(),
        params=FairQueueParams().as_dict(),
        is_active=True,
        created_at=now_utc(),
        note="Implicit default (unseeded)",
    )


def _primary_machine_type(service: Service) -> str:
    req_types = {r.machine_type for r in (service.requirements or [])}
    for preferred in ("tractor", "combine_harvester", "straw_reaper", "seed_drill"):
        if preferred in req_types:
            return preferred
    return next(iter(req_types), "tractor")


def _load_active_overrides(db: Session, now: datetime) -> dict[str, OverrideInfo]:
    rows = db.scalars(
        select(QueueOverride)
        .where(QueueOverride.revoked_at.is_(None))
        .order_by(QueueOverride.created_at.desc())
    ).all()
    actor_ids = {r.created_by for r in rows if r.created_by is not None}
    users = (
        {u.id: u.name for u in db.scalars(select(User).where(User.id.in_(actor_ids))).all()}
        if actor_ids
        else {}
    )
    out: dict[str, OverrideInfo] = {}
    for r in rows:
        if r.expires_at is not None and r.expires_at <= now:
            continue
        bid_str = str(r.booking_id)
        if bid_str in out:
            continue  # latest active override wins
        out[bid_str] = OverrideInfo(
            override_id=str(r.id),
            action=r.action,
            reason=r.reason,
            created_by=users.get(r.created_by, "owner") if r.created_by else "owner",
            created_at=ensure_utc(r.created_at),
            expires_at=ensure_utc(r.expires_at) if r.expires_at else None,
        )
    return out


def _build_entries_and_meta(
    db: Session,
    *,
    strategies: Strategies,
    params: FairQueueParams,
    service_id: UUID | None = None,
    exclude_booking_ids: set[UUID] | None = None,
    now: datetime,
) -> tuple[list[BookingInputs], dict[str, dict[str, Any]]]:
    stmt = (
        select(Booking, Field, Village, Farmer, User, Service)
        .join(Field, Booking.field_id == Field.id)
        .join(Village, Field.village_id == Village.id)
        .join(Farmer, Booking.farmer_id == Farmer.id)
        .join(User, Farmer.user_id == User.id)
        .join(Service, Booking.service_id == Service.id)
        .options(selectinload(Service.requirements))
        .where(Booking.status == "requested")
    )
    if service_id is not None:
        stmt = stmt.where(Booking.service_id == service_id)
    if exclude_booking_ids:
        stmt = stmt.where(Booking.id.not_in(exclude_booking_ids))

    rows = db.execute(stmt).all()
    if not rows:
        return [], {}

    # 1. Served jobs in current season per farmer
    season_start, season_end = _season_bounds_utc(to_business_tz(now).date(), params)
    farmer_ids = {b.farmer_id for b, *_ in rows}
    served_map = dict(
        db.execute(
            select(Booking.farmer_id, func.count(Job.id))
            .join(Job, Job.booking_id == Booking.id)
            .where(
                Booking.farmer_id.in_(farmer_ids),
                Job.status == "verified",
                Job.farmer_confirmed_at >= season_start,
                Job.farmer_confirmed_at <= season_end,
            )
            .group_by(Booking.farmer_id)
        ).all()
    )

    # 2. Pending group counts per (group_id, service_id) across ALL pending bookings
    gc_stmt = select(Booking.group_id, Booking.service_id, func.count(Booking.id)).where(
        Booking.status == "requested", Booking.group_id.is_not(None)
    )
    if exclude_booking_ids:
        gc_stmt = gc_stmt.where(Booking.id.not_in(exclude_booking_ids))
    group_counts: dict[tuple[UUID, UUID], int] = {
        (gid, sid): int(cnt)
        for gid, sid, cnt in db.execute(
            gc_stmt.group_by(Booking.group_id, Booking.service_id)
        ).all()
    }

    # 3. Distance reference villages per (service_id, requested_date)
    fixed_provider = isinstance(strategies.travel_time, FixedTravelTimeProvider)
    depot_id = get_matrix_cache().get_snapshot(db).depot_id if not fixed_provider else None
    ref_map: dict[tuple[UUID, date], list[tuple[UUID, UUID | None]]] = {}
    for b, f, _v, _fr, _u, _s in rows:
        ref_map.setdefault((b.service_id, b.requested_date), []).append((f.village_id, b.id))

    # Also include scheduled bookings for the same (service_id, requested_date)
    sched_rows = db.execute(
        select(Booking.service_id, Booking.requested_date, Field.village_id)
        .join(Field, Booking.field_id == Field.id)
        .where(Booking.status == "scheduled")
    ).all()
    sched_villages: dict[tuple[UUID, date], list[UUID]] = {}
    for sid, rdate, vid in sched_rows:
        sched_villages.setdefault((sid, rdate), []).append(vid)

    inputs: list[BookingInputs] = []
    meta: dict[str, dict[str, Any]] = {}

    for b, f, v, farmer, fuser, svc in rows:
        nearest_mins: float | None = None
        if not fixed_provider:
            machine_type = _primary_machine_type(svc)
            candidates: list[UUID] = []
            if depot_id is not None:
                candidates.append(depot_id)
            for other_vid, other_bid in ref_map.get((b.service_id, b.requested_date), []):
                if other_bid != b.id:
                    candidates.append(other_vid)
            candidates.extend(sched_villages.get((b.service_id, b.requested_date), []))
            if candidates:
                best = None
                for ref_vid in candidates:
                    t = strategies.travel_time.travel_minutes(
                        f.village_id, ref_vid, machine_type, db=db
                    )
                    if best is None or t < best:
                        best = t
                nearest_mins = best

        eff_deadline = ensure_utc(b.deadline) if b.deadline else None
        urgency_source = "crop_window"
        if hasattr(strategies.urgency, "effective_deadline_for_booking"):
            eff_deadline, urgency_source = strategies.urgency.effective_deadline_for_booking(
                db,
                village_id=f.village_id,
                crop=f.crop,
                service_id=b.service_id,
                base_deadline=eff_deadline,
            )

        g_count = group_counts.get((b.group_id, b.service_id), 0) if b.group_id else 0
        inputs.append(
            BookingInputs(
                booking_id=str(b.id),
                created_at=ensure_utc(b.created_at),
                est_duration_minutes=b.est_duration_minutes,
                deadline=eff_deadline,
                served_jobs_this_season=int(served_map.get(b.farmer_id, 0)),
                has_group=b.group_id is not None,
                pending_group_count=g_count,
                nearest_travel_minutes=nearest_mins,
            )
        )
        meta[str(b.id)] = {
            "booking": b,
            "field": f,
            "village": v,
            "farmer": farmer,
            "farmer_user": fuser,
            "service": svc,
            "urgency_source": urgency_source,
        }
    return inputs, meta


def _to_entry_out(entry: RankedEntry, meta: dict[str, Any]) -> FairQueueEntryOut:
    b: Booking = meta["booking"]
    v: Village = meta["village"]
    f: Farmer = meta["farmer"]
    u: User = meta["farmer_user"]
    s: Service = meta["service"]
    ov_out = None
    if entry.override is not None:
        ov_out = FairQueueOverrideBrief(
            override_id=UUID(entry.override.override_id),
            action=entry.override.action,
            reason=entry.override.reason,
            created_by=entry.override.created_by,
            created_at=entry.override.created_at,
            expires_at=entry.override.expires_at,
        )
    return FairQueueEntryOut(
        booking_id=b.id,
        short_code=_short_code(b.id),
        farmer_id=f.id,
        farmer_name=u.name,
        village_id=v.id,
        village_name=v.name,
        service_id=s.id,
        service_name=s.name,
        group_id=b.group_id,
        requested_date=b.requested_date,
        deadline=b.deadline,
        rank=entry.rank,
        score=entry.score,
        wait_hours=entry.wait_hours,
        laxity_hours=entry.laxity_hours,
        served_jobs=entry.served_jobs,
        factors={
            k: FactorDetailOut(
                **v.as_dict(),
                source=meta.get("urgency_source", "crop_window") if k == "U" else None,
            )
            for k, v in entry.factors.items()
        },
        flags=FairQueueFlagsOut(**entry.flags),
        override=ov_out,
        explanation=entry.explanation,
        explanation_hi=entry.explanation_hi,
        urgency_source=meta.get("urgency_source", "crop_window"),
    )


def rank_pending_bookings(
    db: Session,
    *,
    strategies: Strategies,
    service_id: UUID | None = None,
    exclude_booking_ids: set[UUID] | None = None,
    weights_override: FairQueueWeights | None = None,
    params_override: FairQueueParams | None = None,
    now: datetime | None = None,
) -> tuple[list[RankedEntry], FairQueueConfig]:
    ref_now = ensure_utc(now) if now else now_utc()
    cfg = get_active_config(db)
    fixed_provider = isinstance(strategies.travel_time, FixedTravelTimeProvider)
    weights = weights_override or FairQueueWeights.from_dict(cfg.weights)
    params = params_override or FairQueueParams.from_dict(cfg.params, fixed_provider=fixed_provider)

    inputs, _meta = _build_entries_and_meta(
        db,
        strategies=strategies,
        params=params,
        service_id=service_id,
        exclude_booking_ids=exclude_booking_ids,
        now=ref_now,
    )
    overrides = _load_active_overrides(db, ref_now)
    ranked = rank_queue(inputs, params, weights, ref_now, overrides=overrides)
    return ranked, cfg


def get_fairqueue_list(
    db: Session,
    *,
    strategies: Strategies,
    service_id: UUID | None = None,
    village_id: UUID | None = None,
    limit: int = 100,
) -> FairQueueListResponse:
    ref_now = now_utc()
    cfg = get_active_config(db)
    fixed_provider = isinstance(strategies.travel_time, FixedTravelTimeProvider)
    weights = FairQueueWeights.from_dict(cfg.weights)
    params = FairQueueParams.from_dict(cfg.params, fixed_provider=fixed_provider)
    inputs, meta = _build_entries_and_meta(
        db, strategies=strategies, params=params, service_id=service_id, now=ref_now
    )
    overrides = _load_active_overrides(db, ref_now)
    ranked = rank_queue(inputs, params, weights, ref_now, overrides=overrides)

    items: list[FairQueueEntryOut] = []
    for entry in ranked:
        m = meta[entry.booking_id]
        if village_id is not None and m["village"].id != village_id:
            continue
        items.append(_to_entry_out(entry, m))
        if len(items) >= limit:
            break
    return FairQueueListResponse(
        config_version=cfg.version,
        queue_size=len(ranked),
        computed_at=ref_now,
        items=items,
    )


def explain_booking(
    db: Session,
    booking_id: UUID,
    *,
    strategies: Strategies,
) -> FairQueueExplainResponse:
    ref_now = now_utc()
    cfg = get_active_config(db)
    fixed_provider = isinstance(strategies.travel_time, FixedTravelTimeProvider)
    weights = FairQueueWeights.from_dict(cfg.weights)
    params = FairQueueParams.from_dict(cfg.params, fixed_provider=fixed_provider)
    inputs, meta = _build_entries_and_meta(db, strategies=strategies, params=params, now=ref_now)
    overrides = _load_active_overrides(db, ref_now)
    ranked = rank_queue(inputs, params, weights, ref_now, overrides=overrides)

    bid_str = str(booking_id)
    idx = next((i for i, r in enumerate(ranked) if r.booking_id == bid_str), None)
    if idx is None:
        raise NotFoundError("Booking not found in pending queue")

    cur = ranked[idx]
    why: WhyNotHigherOut | None = None
    if idx > 0:
        above = ranked[idx - 1]
        diffs = {
            k: round(above.factors[k].contribution - cur.factors[k].contribution, 6)
            for k in ("U", "W", "F", "G", "D")
        }
        top_reason = max(diffs.items(), key=lambda kv: kv[1])[0]
        if above.override and above.override.action == "pin_top":
            summary = (
                f"Entry ranked directly above is manually pinned to top ({above.override.reason})."
            )
        elif above.flags["starvation_guard"] and not cur.flags["starvation_guard"]:
            summary = "Entry ranked directly above is protected by the starvation guard."
        else:
            summary = (
                f"Ranked below {above.booking_id[:8]} by {above.score - cur.score:.4f} points; "
                f"largest advantage is factor {top_reason} (+{diffs[top_reason]:.4f})."
            )
        why = WhyNotHigherOut(
            above_booking_id=UUID(above.booking_id),
            above_rank=above.rank,
            above_score=above.score,
            score_gap=round(above.score - cur.score, 6),
            factor_diffs=diffs,
            summary=summary,
        )

    return FairQueueExplainResponse(
        config_version=cfg.version,
        queue_size=len(ranked),
        entry=_to_entry_out(cur, meta[bid_str]),
        why_not_higher=why,
    )


def compare_bookings(
    db: Session,
    a_id: UUID,
    b_id: UUID,
    *,
    strategies: Strategies,
) -> FairQueueCompareResponse:
    ref_now = now_utc()
    cfg = get_active_config(db)
    fixed_provider = isinstance(strategies.travel_time, FixedTravelTimeProvider)
    weights = FairQueueWeights.from_dict(cfg.weights)
    params = FairQueueParams.from_dict(cfg.params, fixed_provider=fixed_provider)
    inputs, meta = _build_entries_and_meta(db, strategies=strategies, params=params, now=ref_now)
    overrides = _load_active_overrides(db, ref_now)
    ranked = rank_queue(inputs, params, weights, ref_now, overrides=overrides)
    by_id = {r.booking_id: r for r in ranked}
    sa, sb = str(a_id), str(b_id)
    if sa not in by_id or sb not in by_id:
        raise NotFoundError("One or both bookings are not in the pending queue")

    ea, eb = by_id[sa], by_id[sb]
    diffs = {
        k: round(ea.factors[k].contribution - eb.factors[k].contribution, 6)
        for k in ("U", "W", "F", "G", "D")
    }
    winner_is_a = ea.rank < eb.rank
    winning_factors = [k for k, v in diffs.items() if (v > 0 if winner_is_a else v < 0)]
    return FairQueueCompareResponse(
        config_version=cfg.version,
        a=_to_entry_out(ea, meta[sa]),
        b=_to_entry_out(eb, meta[sb]),
        score_diff_a_minus_b=round(ea.score - eb.score, 6),
        factor_diffs_a_minus_b=diffs,
        winner_booking_id=a_id if winner_is_a else b_id,
        winning_factors=winning_factors,
    )


def simulate_queue(
    db: Session,
    payload: FairQueueSimulateRequest,
    *,
    strategies: Strategies,
) -> FairQueueSimulateResponse:
    ref_now = now_utc()
    cfg = get_active_config(db)
    fixed_provider = isinstance(strategies.travel_time, FixedTravelTimeProvider)
    active_weights = FairQueueWeights.from_dict(cfg.weights)
    active_params = FairQueueParams.from_dict(cfg.params, fixed_provider=fixed_provider)

    cand_weights = (
        FairQueueWeights.from_dict({**active_weights.as_dict(), **payload.weights})
        if payload.weights
        else active_weights
    )
    try:
        validate_weights(cand_weights)
    except ValueError as exc:
        raise ValidationAppError(str(exc)) from exc

    cand_params = (
        FairQueueParams.from_dict(
            {**active_params.as_dict(), **payload.params}, fixed_provider=fixed_provider
        )
        if payload.params
        else active_params
    )

    inputs_active, meta = _build_entries_and_meta(
        db,
        strategies=strategies,
        params=active_params,
        service_id=payload.service_id,
        now=ref_now,
    )
    inputs_sim, _ = _build_entries_and_meta(
        db,
        strategies=strategies,
        params=cand_params,
        service_id=payload.service_id,
        now=ref_now,
    )
    overrides = _load_active_overrides(db, ref_now)
    active_ranked = rank_queue(inputs_active, active_params, active_weights, ref_now, overrides)
    sim_ranked = rank_queue(inputs_sim, cand_params, cand_weights, ref_now, overrides)
    active_by_id = {r.booking_id: r for r in active_ranked}

    items: list[SimulateEntryOut] = []
    for sr in sim_ranked:
        ar = active_by_id[sr.booking_id]
        m = meta[sr.booking_id]
        items.append(
            SimulateEntryOut(
                booking_id=UUID(sr.booking_id),
                village_name=m["village"].name,
                service_name=m["service"].name,
                active_rank=ar.rank,
                simulated_rank=sr.rank,
                rank_delta=ar.rank - sr.rank,
                active_score=ar.score,
                simulated_score=sr.score,
                flags=FairQueueFlagsOut(**sr.flags),
                urgency_source=m.get("urgency_source", "crop_window"),
            )
        )
    return FairQueueSimulateResponse(
        active_config_version=cfg.version,
        candidate_weights=cand_weights.as_dict(),
        candidate_params=cand_params.as_dict(),
        items=items,
    )


def list_config_history(db: Session) -> list[FairQueueConfig]:
    return list(db.scalars(select(FairQueueConfig).order_by(FairQueueConfig.version.desc())).all())


def update_config(
    db: Session,
    payload: FairQueueConfigUpdateRequest,
    actor: User,
) -> FairQueueConfig:
    try:
        weights = FairQueueWeights.from_dict(payload.weights)
        validate_weights(weights)
    except ValueError as exc:
        raise ValidationAppError(str(exc)) from exc

    prev = db.scalar(select(FairQueueConfig).where(FairQueueConfig.is_active.is_(True)))
    max_ver = db.scalar(select(func.coalesce(func.max(FairQueueConfig.version), 0))) or 0
    merged_params = FairQueueParams.from_dict(
        {**(prev.params if prev else {}), **(payload.params or {})}
    ).as_dict()

    before = (
        {"version": prev.version, "weights": prev.weights, "params": prev.params}
        if prev is not None
        else None
    )
    if prev is not None:
        prev.is_active = False
        db.flush()

    new_cfg = FairQueueConfig(
        version=int(max_ver) + 1,
        weights=weights.as_dict(),
        params=merged_params,
        is_active=True,
        created_by=actor.id,
        note=payload.note,
    )
    db.add(new_cfg)
    db.flush()
    write_audit(
        db,
        actor_id=actor.id,
        entity="fairqueue_config",
        entity_id=new_cfg.id,
        action="updated",
        before=before,
        after={"version": new_cfg.version, "weights": new_cfg.weights, "params": new_cfg.params},
        reason=payload.note,
    )
    db.commit()
    db.refresh(new_cfg)
    return new_cfg


def list_overrides(db: Session, *, include_revoked: bool = False) -> list[QueueOverride]:
    stmt = select(QueueOverride)
    if not include_revoked:
        stmt = stmt.where(QueueOverride.revoked_at.is_(None))
    return list(db.scalars(stmt.order_by(QueueOverride.created_at.desc())).all())


def create_override(db: Session, payload: OverrideCreateRequest, actor: User) -> QueueOverride:
    booking = db.get(Booking, payload.booking_id)
    if booking is None:
        raise NotFoundError("Booking not found")
    if booking.status != "requested":
        raise ConflictError(
            f"Overrides apply only to 'requested' bookings (current='{booking.status}')",
            code="INVALID_STATE_TRANSITION",
        )

    cfg = get_active_config(db)
    max_per_day = int(cfg.params.get("max_overrides_per_day", 3))
    today = today_business()
    tz = get_business_tz()
    day_start = datetime.combine(today, time(0, 0), tzinfo=tz).astimezone(UTC)
    day_end = day_start + timedelta(days=1)

    used_today = (
        db.scalar(
            select(func.count(QueueOverride.id)).where(
                QueueOverride.created_at >= day_start,
                QueueOverride.created_at < day_end,
            )
        )
        or 0
    )
    if int(used_today) >= max_per_day:
        raise ConflictError(
            f"Daily override limit reached ({max_per_day} per day)",
            code="OVERRIDE_LIMIT_EXCEEDED",
        )

    ov = QueueOverride(
        booking_id=payload.booking_id,
        action=payload.action,
        reason=payload.reason,
        created_by=actor.id,
        expires_at=ensure_utc(payload.expires_at) if payload.expires_at else None,
    )
    db.add(ov)
    db.flush()
    write_audit(
        db,
        actor_id=actor.id,
        entity="queue_override",
        entity_id=ov.id,
        action="created",
        after={"booking_id": ov.booking_id, "action": ov.action, "reason": ov.reason},
        reason=ov.reason,
    )
    db.commit()
    db.refresh(ov)
    return ov


def revoke_override(db: Session, override_id: UUID, reason: str, actor: User) -> QueueOverride:
    ov = db.get(QueueOverride, override_id)
    if ov is None:
        raise NotFoundError("Override not found")
    if ov.revoked_at is not None:
        raise ConflictError("Override is already revoked", code="INVALID_STATE_TRANSITION")
    ov.revoked_at = now_utc()
    ov.revoked_by = actor.id
    ov.revoke_reason = reason
    write_audit(
        db,
        actor_id=actor.id,
        entity="queue_override",
        entity_id=ov.id,
        action="revoked",
        before={"action": ov.action, "booking_id": ov.booking_id},
        after={"revoked_at": ov.revoked_at, "revoke_reason": reason},
        reason=reason,
    )
    db.commit()
    db.refresh(ov)
    return ov


def _candidate_slots(target_date: date, duration_minutes: int) -> list[datetime]:
    settings = get_settings()
    tz = get_business_tz()
    start_h = settings.business_day_start_hour
    end_h = settings.business_day_end_hour
    cur = datetime.combine(target_date, time(start_h, 0), tzinfo=tz)
    day_end = datetime.combine(target_date, time(end_h, 0), tzinfo=tz)
    slots: list[datetime] = []
    while cur + timedelta(minutes=duration_minutes) <= day_end:
        slots.append(cur.astimezone(UTC))
        cur += timedelta(minutes=30)
    return slots


def allocate_next(
    db: Session,
    payload: AllocateNextRequest,
    actor: User,
    strategies: Strategies,
) -> AllocateNextResponse:
    ref_now = now_utc()
    cfg = get_active_config(db)
    fixed_provider = isinstance(strategies.travel_time, FixedTravelTimeProvider)
    weights = FairQueueWeights.from_dict(cfg.weights)
    params = FairQueueParams.from_dict(cfg.params, fixed_provider=fixed_provider)

    inputs, meta = _build_entries_and_meta(
        db,
        strategies=strategies,
        params=params,
        service_id=payload.service_id,
        now=ref_now,
    )
    overrides = _load_active_overrides(db, ref_now)
    ranked = rank_queue(inputs, params, weights, ref_now, overrides=overrides)
    queue_size = len(ranked)

    # Track dry-run tentative busy ranges so dry_run never double-books resources either
    tentative_busy: dict[UUID, list[tuple[datetime, datetime]]] = {}
    results: list[AllocateNextItemResult] = []
    scheduled_count = 0
    skipped_count = 0

    for entry in ranked[: payload.max_bookings]:
        m = meta[entry.booking_id]
        booking: Booking = m["booking"]
        svc: Service = m["service"]
        target_date = payload.date or booking.requested_date
        slots = _candidate_slots(target_date, booking.est_duration_minutes)

        scheduled_ok = False
        last_reason = "No feasible slot found within working hours"
        chosen_slot: tuple[datetime, datetime] | None = None
        chosen_job_id: UUID | None = None
        chosen_resources: list[UUID] = []

        if payload.dry_run:
            req_types = {r.machine_type for r in svc.requirements}
            for slot_start in slots:
                slot_end = slot_start + timedelta(minutes=booking.est_duration_minutes)
                # Find eligible machines not overlapping DB or tentative dry-run slots
                chosen_machines: list[UUID] = []
                ok = True
                for req in svc.requirements:
                    cands = list(
                        db.scalars(
                            select(Machine)
                            .where(Machine.type == req.machine_type, Machine.status == "available")
                            .order_by(Machine.code.asc())
                        ).all()
                    )
                    picked: list[UUID] = []
                    for cm in cands:
                        overlap_db = db.scalar(
                            select(BookingAllocation.id).where(
                                BookingAllocation.resource_id == cm.id,
                                BookingAllocation.status == "active",
                                func.lower(BookingAllocation.during) < slot_end,
                                func.upper(BookingAllocation.during) > slot_start,
                            )
                        )
                        overlap_tent = any(
                            s < slot_end and e > slot_start
                            for s, e in tentative_busy.get(cm.id, [])
                        )
                        if overlap_db is None and not overlap_tent:
                            picked.append(cm.id)
                            if len(picked) >= req.qty:
                                break
                    if len(picked) < req.qty:
                        ok = False
                        break
                    chosen_machines.extend(picked)
                if ok:
                    chosen_slot = (slot_start, slot_end)
                    chosen_resources = chosen_machines
                    for rid in chosen_machines:
                        tentative_busy.setdefault(rid, []).append((slot_start, slot_end))
                    scheduled_ok = True
                    break
            if not scheduled_ok and req_types:
                last_reason = "No eligible machine set free for any slot on requested date"
        else:
            for slot_start in slots:
                try:
                    resp = schedule_booking(
                        db,
                        booking.id,
                        BookingScheduleRequest(start=slot_start),
                        actor,
                        strategies,
                    )
                    chosen_slot = (
                        slot_start,
                        slot_start + timedelta(minutes=booking.est_duration_minutes),
                    )
                    chosen_job_id = resp.job_id
                    chosen_resources = [a.resource_id for a in resp.allocations]
                    scheduled_ok = True
                    break
                except (ConflictError, ValidationAppError) as exc:
                    db.rollback()
                    last_reason = exc.message
                    continue

        outcome = "scheduled" if scheduled_ok else "skipped"
        if scheduled_ok:
            scheduled_count += 1
        else:
            skipped_count += 1

        if not payload.dry_run:
            db.add(
                FairQueueDecision(
                    booking_id=booking.id,
                    config_version=cfg.version,
                    score=Decimal(f"{entry.score:.6f}"),
                    factors={k: v.as_dict() for k, v in entry.factors.items()},
                    rank=entry.rank,
                    queue_size=queue_size,
                    outcome=outcome,
                    skip_reason=None if scheduled_ok else last_reason,
                )
            )
            db.commit()

        results.append(
            AllocateNextItemResult(
                booking_id=booking.id,
                rank=entry.rank,
                score=entry.score,
                outcome=outcome,  # type: ignore[arg-type]
                skip_reason=None if scheduled_ok else last_reason,
                slot_start=chosen_slot[0] if chosen_slot else None,
                slot_end=chosen_slot[1] if chosen_slot else None,
                job_id=chosen_job_id,
                resource_ids=chosen_resources,
            )
        )

    return AllocateNextResponse(
        config_version=cfg.version,
        dry_run=payload.dry_run,
        scheduled_count=scheduled_count,
        skipped_count=skipped_count,
        results=results,
    )


def list_decisions(
    db: Session,
    *,
    booking_id: UUID | None = None,
    limit: int = 50,
    offset: int = 0,
) -> tuple[list[FairQueueDecision], int]:
    stmt = select(FairQueueDecision)
    if booking_id is not None:
        stmt = stmt.where(FairQueueDecision.booking_id == booking_id)
    total = db.scalar(select(func.count()).select_from(stmt.subquery())) or 0
    rows = db.scalars(
        stmt.order_by(FairQueueDecision.decided_at.desc()).limit(limit).offset(offset)
    ).all()
    return list(rows), total


def get_my_position(
    db: Session,
    current_user: User,
    *,
    strategies: Strategies,
) -> list[FarmerPositionItem]:
    farmer = get_farmer_by_user(db, current_user.id)
    if farmer is None:
        raise ForbiddenError("Only farmer accounts can query /fairqueue/my-position")
    ref_now = now_utc()
    cfg = get_active_config(db)
    fixed_provider = isinstance(strategies.travel_time, FixedTravelTimeProvider)
    weights = FairQueueWeights.from_dict(cfg.weights)
    params = FairQueueParams.from_dict(cfg.params, fixed_provider=fixed_provider)
    inputs, meta = _build_entries_and_meta(db, strategies=strategies, params=params, now=ref_now)
    overrides = _load_active_overrides(db, ref_now)
    ranked = rank_queue(inputs, params, weights, ref_now, overrides=overrides)
    total = len(ranked)

    items: list[FarmerPositionItem] = []
    for entry in ranked:
        m = meta[entry.booking_id]
        if m["farmer"].id != farmer.id:
            continue
        b: Booking = m["booking"]
        items.append(
            FarmerPositionItem(
                booking_id=b.id,
                short_code=_short_code(b.id),
                service_name=m["service"].name,
                requested_date=b.requested_date,
                rank=entry.rank,
                queue_size=total,
                explanation=entry.explanation,
                explanation_hi=entry.explanation_hi,
                flags=FairQueueFlagsOut(**entry.flags),
            )
        )
    return items


def get_public_queue(
    db: Session,
    *,
    strategies: Strategies,
    service_id: UUID | None = None,
) -> PublicQueueResponse:
    """Anonymised public queue: zero PII (no names, phones, or amounts)."""
    ref_now = now_utc()
    cfg = get_active_config(db)
    fixed_provider = isinstance(strategies.travel_time, FixedTravelTimeProvider)
    weights = FairQueueWeights.from_dict(cfg.weights)
    params = FairQueueParams.from_dict(cfg.params, fixed_provider=fixed_provider)
    inputs, meta = _build_entries_and_meta(
        db, strategies=strategies, params=params, service_id=service_id, now=ref_now
    )
    overrides = _load_active_overrides(db, ref_now)
    ranked = rank_queue(inputs, params, weights, ref_now, overrides=overrides)

    items: list[PublicQueueItem] = []
    for entry in ranked:
        m = meta[entry.booking_id]
        b: Booking = m["booking"]
        reason = (
            entry.explanation.split(": ", 1)[1] if ": " in entry.explanation else entry.explanation
        )
        items.append(
            PublicQueueItem(
                short_code=_short_code(b.id),
                village_name=m["village"].name,
                service_name=m["service"].name,
                requested_date=b.requested_date,
                rank=entry.rank,
                approx_wait_hours=int(round(entry.wait_hours)),
                reason=reason,
                starvation_guard=bool(entry.flags["starvation_guard"]),
                override=entry.flags["override"] is not None,
            )
        )
    return PublicQueueResponse(
        generated_at=ref_now,
        queue_size=len(items),
        items=items,
    )
