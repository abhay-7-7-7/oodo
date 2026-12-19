"""Travel-feasibility checks, advisory locks, and alternative suggestions for scheduling."""

from __future__ import annotations

import math
from dataclasses import dataclass
from datetime import datetime, time, timedelta
from typing import Any
from uuid import UUID

from sqlalchemy import func, select, text
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.strategies import Strategies
from app.core.time_utils import (
    business_day_bounds_utc,
    get_business_tz,
    is_within_business_window,
    to_business_tz,
)
from app.modules.auth.models import User
from app.modules.bookings.models import BookingAllocation
from app.modules.fleet.models import Machine, Operator
from app.modules.geo.graph import get_matrix_cache
from app.modules.jobs.models import Job
from app.modules.master.models import Service


def advisory_lock_resources(db: Session, resource_ids: list[UUID]) -> None:
    """Acquire transaction-scoped Postgres advisory locks in sorted order (deadlock-free)."""
    unique_sorted = sorted({str(rid) for rid in resource_ids})
    for rid_str in unique_sorted:
        db.execute(
            text("SELECT pg_advisory_xact_lock(hashtextextended(:key, 0))"),
            {"key": f"resource:{rid_str}"},
        )


def choose_primary_machine_obj(machines: list[Machine]) -> Machine | None:
    if not machines:
        return None
    for preferred in ("tractor", "combine_harvester", "straw_reaper", "seed_drill"):
        for m in machines:
            if m.type == preferred:
                return m
    return machines[0]


def _day_shift_start_utc(start_utc: datetime, shift_start: time | None = None) -> datetime:
    settings = get_settings()
    local_date = to_business_tz(start_utc).date()
    st = shift_start or time(settings.business_day_start_hour, 0)
    return datetime.combine(local_date, st, tzinfo=get_business_tz()).astimezone(start_utc.tzinfo)


def _node_info(db: Session, node_id: UUID | None) -> dict[str, Any] | None:
    if node_id is None:
        return None
    snap = get_matrix_cache().get_snapshot(db)
    meta = snap.nodes.get(node_id)
    if meta is not None:
        return {"id": str(meta.id), "name": meta.name, "is_depot": meta.is_depot}
    return {"id": str(node_id), "name": str(node_id), "is_depot": False}


def _neighbor_allocations_same_day(
    db: Session,
    resource_id: UUID,
    start_utc: datetime,
    end_utc: datetime,
    *,
    exclude_booking_id: UUID | None = None,
) -> tuple[BookingAllocation | None, BookingAllocation | None]:
    local_date = to_business_tz(start_utc).date()
    day_start_utc, day_end_utc = business_day_bounds_utc(local_date)

    stmt = select(BookingAllocation).where(
        BookingAllocation.resource_id == resource_id,
        BookingAllocation.status == "active",
        func.upper(BookingAllocation.during) > day_start_utc,
        func.lower(BookingAllocation.during) < day_end_utc,
    )
    if exclude_booking_id is not None:
        stmt = stmt.where(BookingAllocation.booking_id != exclude_booking_id)

    allocs = list(db.scalars(stmt.order_by(func.lower(BookingAllocation.during).asc())).all())
    prev_alloc: BookingAllocation | None = None
    next_alloc: BookingAllocation | None = None
    for a in allocs:
        if a.during.upper <= start_utc:
            prev_alloc = a
        elif a.during.lower >= end_utc and next_alloc is None:
            next_alloc = a
    return prev_alloc, next_alloc


@dataclass
class ResourceTravelCheck:
    resource_id: UUID
    resource_type: str
    resource_label: str
    speed_machine_type: str
    feasible: bool
    direction: str | None = None  # "from_previous" | "to_next" | "overlap"
    previous_alloc: BookingAllocation | None = None
    previous_village_id: UUID | None = None
    next_alloc: BookingAllocation | None = None
    next_village_id: UUID | None = None
    travel_minutes_from_previous: float = 0.0
    available_minutes_from_previous: float = 0.0
    travel_minutes_to_next: float | None = None
    available_minutes_to_next: float | None = None
    earliest_feasible_start: datetime | None = None
    reason: str | None = None


def check_resource_travel(
    db: Session,
    *,
    resource_id: UUID,
    resource_type: str,
    resource_label: str,
    speed_machine_type: str,
    target_village_id: UUID,
    start_utc: datetime,
    end_utc: datetime,
    strategies: Strategies,
    shift_start: time | None = None,
    exclude_booking_id: UUID | None = None,
) -> ResourceTravelCheck:
    snap = get_matrix_cache().get_snapshot(db)
    depot_id = snap.depot_id

    # Check direct overlap first
    local_date = to_business_tz(start_utc).date()
    day_start_utc, day_end_utc = business_day_bounds_utc(local_date)
    overlap_stmt = select(BookingAllocation).where(
        BookingAllocation.resource_id == resource_id,
        BookingAllocation.status == "active",
        func.lower(BookingAllocation.during) < end_utc,
        func.upper(BookingAllocation.during) > start_utc,
        func.upper(BookingAllocation.during) > day_start_utc,
        func.lower(BookingAllocation.during) < day_end_utc,
    )
    if exclude_booking_id is not None:
        overlap_stmt = overlap_stmt.where(BookingAllocation.booking_id != exclude_booking_id)
    overlapping = db.scalar(overlap_stmt.limit(1))
    if overlapping is not None:
        return ResourceTravelCheck(
            resource_id=resource_id,
            resource_type=resource_type,
            resource_label=resource_label,
            speed_machine_type=speed_machine_type,
            feasible=False,
            direction="overlap",
            previous_alloc=overlapping,
            previous_village_id=overlapping.village_id,
            earliest_feasible_start=overlapping.during.upper,
            reason="Resource already has an overlapping active allocation",
        )

    prev_alloc, next_alloc = _neighbor_allocations_same_day(
        db, resource_id, start_utc, end_utc, exclude_booking_id=exclude_booking_id
    )

    if prev_alloc is not None:
        origin_id = prev_alloc.village_id or depot_id
        origin_end = prev_alloc.during.upper
    else:
        origin_id = depot_id
        if resource_type == "machine":
            m_row = db.get(Machine, resource_id)
            if m_row is not None and getattr(m_row, "current_village_id", None) is not None:
                origin_id = m_row.current_village_id
        elif resource_type == "operator":
            op_row = db.get(Operator, resource_id)
            if op_row is not None and getattr(op_row, "home_village_id", None) is not None:
                origin_id = op_row.home_village_id
        origin_end = _day_shift_start_utc(start_utc, shift_start=shift_start)

    travel_prev = strategies.travel_time.travel_minutes(
        origin_id,
        target_village_id,
        speed_machine_type,
        at=origin_end,
        db=db,
    )
    avail_prev = (start_utc - origin_end).total_seconds() / 60.0
    earliest_start = origin_end + timedelta(minutes=math.ceil(travel_prev))

    if avail_prev + 1e-6 < travel_prev:
        return ResourceTravelCheck(
            resource_id=resource_id,
            resource_type=resource_type,
            resource_label=resource_label,
            speed_machine_type=speed_machine_type,
            feasible=False,
            direction="from_previous",
            previous_alloc=prev_alloc,
            previous_village_id=origin_id,
            next_alloc=next_alloc,
            next_village_id=next_alloc.village_id if next_alloc else None,
            travel_minutes_from_previous=round(travel_prev, 2),
            available_minutes_from_previous=round(avail_prev, 2),
            earliest_feasible_start=earliest_start,
            reason=(
                f"Needs {travel_prev:.1f} min travel from previous location, "
                f"only {avail_prev:.1f} min available"
            ),
        )

    # Check travel to the next allocation the same day
    travel_next: float | None = None
    avail_next: float | None = None
    if next_alloc is not None:
        next_vid = next_alloc.village_id or depot_id
        travel_next = strategies.travel_time.travel_minutes(
            target_village_id,
            next_vid,
            speed_machine_type,
            at=end_utc,
            db=db,
        )
        avail_next = (next_alloc.during.lower - end_utc).total_seconds() / 60.0
        if avail_next + 1e-6 < travel_next:
            return ResourceTravelCheck(
                resource_id=resource_id,
                resource_type=resource_type,
                resource_label=resource_label,
                speed_machine_type=speed_machine_type,
                feasible=False,
                direction="to_next",
                previous_alloc=prev_alloc,
                previous_village_id=origin_id,
                next_alloc=next_alloc,
                next_village_id=next_vid,
                travel_minutes_from_previous=round(travel_prev, 2),
                available_minutes_from_previous=round(avail_prev, 2),
                travel_minutes_to_next=round(travel_next, 2),
                available_minutes_to_next=round(avail_next, 2),
                earliest_feasible_start=next_alloc.during.upper
                + timedelta(
                    minutes=math.ceil(
                        strategies.travel_time.travel_minutes(
                            next_vid,
                            target_village_id,
                            speed_machine_type,
                            at=next_alloc.during.upper,
                            db=db,
                        )
                    )
                ),
                reason=(
                    f"Needs {travel_next:.1f} min travel to next job, "
                    f"only {avail_next:.1f} min available"
                ),
            )

    return ResourceTravelCheck(
        resource_id=resource_id,
        resource_type=resource_type,
        resource_label=resource_label,
        speed_machine_type=speed_machine_type,
        feasible=True,
        previous_alloc=prev_alloc,
        previous_village_id=origin_id,
        next_alloc=next_alloc,
        next_village_id=next_alloc.village_id if next_alloc else None,
        travel_minutes_from_previous=round(travel_prev, 2),
        available_minutes_from_previous=round(avail_prev, 2),
        travel_minutes_to_next=round(travel_next, 2) if travel_next is not None else None,
        available_minutes_to_next=round(avail_next, 2) if avail_next is not None else None,
        earliest_feasible_start=earliest_start,
    )


def find_earliest_feasible_start_for_set(
    db: Session,
    *,
    machines: list[Machine],
    operator: Operator | None,
    target_village_id: UUID,
    candidate_start: datetime,
    duration_minutes: int,
    strategies: Strategies,
    exclude_booking_id: UUID | None = None,
) -> datetime | None:
    """Walk forward on the same business day until all resources pass travel + window checks."""
    primary = choose_primary_machine_obj(machines)
    op_speed_type = primary.type if primary else "tractor"
    cur_start = candidate_start
    settings = get_settings()
    local_date = to_business_tz(candidate_start).date()
    day_end_local = datetime.combine(
        local_date, time(settings.business_day_end_hour, 0), tzinfo=get_business_tz()
    ).astimezone(candidate_start.tzinfo)

    for _ in range(30):
        cur_end = cur_start + timedelta(minutes=duration_minutes)
        if cur_end > day_end_local:
            return None
        if not is_within_business_window(cur_start, cur_end):
            return None

        all_ok = True
        max_next_start: datetime | None = None
        for m in machines:
            chk = check_resource_travel(
                db,
                resource_id=m.id,
                resource_type="machine",
                resource_label=m.code,
                speed_machine_type=m.type,
                target_village_id=target_village_id,
                start_utc=cur_start,
                end_utc=cur_end,
                strategies=strategies,
                exclude_booking_id=exclude_booking_id,
            )
            if not chk.feasible:
                all_ok = False
                if chk.earliest_feasible_start and (
                    max_next_start is None or chk.earliest_feasible_start > max_next_start
                ):
                    max_next_start = chk.earliest_feasible_start
        if operator is not None:
            chk = check_resource_travel(
                db,
                resource_id=operator.id,
                resource_type="operator",
                resource_label=str(operator.id),
                speed_machine_type=op_speed_type,
                target_village_id=target_village_id,
                start_utc=cur_start,
                end_utc=cur_end,
                strategies=strategies,
                shift_start=operator.shift_start,
                exclude_booking_id=exclude_booking_id,
            )
            if not chk.feasible:
                all_ok = False
                if chk.earliest_feasible_start and (
                    max_next_start is None or chk.earliest_feasible_start > max_next_start
                ):
                    max_next_start = chk.earliest_feasible_start

        if all_ok:
            return cur_start
        if max_next_start is None or max_next_start <= cur_start:
            cur_start = cur_start + timedelta(minutes=15)
        else:
            cur_start = max_next_start
    return None


def build_travel_infeasible_details(
    db: Session,
    *,
    failed_check: ResourceTravelCheck,
    service: Service,
    machines: list[Machine],
    operator: Operator | None,
    candidate_machines_by_type: dict[str, list[Machine]],
    candidate_operators: list[tuple[Operator, User]],
    target_village_id: UUID,
    start_utc: datetime,
    end_utc: datetime,
    duration_minutes: int,
    strategies: Strategies,
    exclude_booking_id: UUID | None = None,
) -> dict[str, Any]:
    prev_job_info = None
    if failed_check.previous_alloc is not None:
        pj = db.scalar(select(Job).where(Job.booking_id == failed_check.previous_alloc.booking_id))
        prev_job_info = {
            "booking_id": str(failed_check.previous_alloc.booking_id),
            "job_id": str(pj.id) if pj else None,
            "start": failed_check.previous_alloc.during.lower.isoformat(),
            "end": failed_check.previous_alloc.during.upper.isoformat(),
        }

    next_job_info = None
    if failed_check.next_alloc is not None:
        nj = db.scalar(select(Job).where(Job.booking_id == failed_check.next_alloc.booking_id))
        next_job_info = {
            "booking_id": str(failed_check.next_alloc.booking_id),
            "job_id": str(nj.id) if nj else None,
            "start": failed_check.next_alloc.during.lower.isoformat(),
            "end": failed_check.next_alloc.during.upper.isoformat(),
        }

    alternatives: list[dict[str, Any]] = []

    # 1. Try other eligible resource sets that fit at the requested time
    selected_machine_ids = {m.id for m in machines}
    selected_op_id = operator.id if operator else None
    alt_machine_combo: list[Machine] | None = None
    req_list = [(r.machine_type, r.qty) for r in service.requirements]

    if failed_check.resource_type == "machine":
        alt_by_type: dict[str, list[Machine]] = {}
        ok = True
        for mtype, qty in req_list:
            cands = [
                m
                for m in candidate_machines_by_type.get(mtype, [])
                if m.id not in selected_machine_ids or m.id != failed_check.resource_id
            ]
            # Keep feasible ones for this slot
            feasible_cands = [
                m
                for m in cands
                if check_resource_travel(
                    db,
                    resource_id=m.id,
                    resource_type="machine",
                    resource_label=m.code,
                    speed_machine_type=m.type,
                    target_village_id=target_village_id,
                    start_utc=start_utc,
                    end_utc=end_utc,
                    strategies=strategies,
                    exclude_booking_id=exclude_booking_id,
                ).feasible
            ]
            if len(feasible_cands) < qty:
                ok = False
                break
            alt_by_type[mtype] = feasible_cands[:qty]
        if ok:
            alt_machine_combo = [m for ms in alt_by_type.values() for m in ms]
            alt_op = operator
            primary_alt = choose_primary_machine_obj(alt_machine_combo)
            op_speed = primary_alt.type if primary_alt else "tractor"
            if service.needs_operator:
                if (
                    alt_op is None
                    or not check_resource_travel(
                        db,
                        resource_id=alt_op.id,
                        resource_type="operator",
                        resource_label=str(alt_op.id),
                        speed_machine_type=op_speed,
                        target_village_id=target_village_id,
                        start_utc=start_utc,
                        end_utc=end_utc,
                        strategies=strategies,
                        shift_start=alt_op.shift_start,
                        exclude_booking_id=exclude_booking_id,
                    ).feasible
                ):
                    alt_op = None
                    for cand_op, _u in candidate_operators:
                        if check_resource_travel(
                            db,
                            resource_id=cand_op.id,
                            resource_type="operator",
                            resource_label=str(cand_op.id),
                            speed_machine_type=op_speed,
                            target_village_id=target_village_id,
                            start_utc=start_utc,
                            end_utc=end_utc,
                            strategies=strategies,
                            shift_start=cand_op.shift_start,
                            exclude_booking_id=exclude_booking_id,
                        ).feasible:
                            alt_op = cand_op
                            break
            if not service.needs_operator or alt_op is not None:
                alternatives.append(
                    {
                        "kind": "alternate_resources",
                        "start": start_utc.isoformat(),
                        "end": end_utc.isoformat(),
                        "machine_ids": [str(m.id) for m in alt_machine_combo],
                        "operator_id": str(alt_op.id) if alt_op else None,
                    }
                )
    elif failed_check.resource_type == "operator" and service.needs_operator:
        primary = choose_primary_machine_obj(machines)
        op_speed = primary.type if primary else "tractor"
        for cand_op, cand_user in candidate_operators:
            if len(alternatives) >= 3:
                break
            if cand_op.id == selected_op_id:
                continue
            if check_resource_travel(
                db,
                resource_id=cand_op.id,
                resource_type="operator",
                resource_label=cand_user.name,
                speed_machine_type=op_speed,
                target_village_id=target_village_id,
                start_utc=start_utc,
                end_utc=end_utc,
                strategies=strategies,
                shift_start=cand_op.shift_start,
                exclude_booking_id=exclude_booking_id,
            ).feasible:
                alternatives.append(
                    {
                        "kind": "alternate_resources",
                        "start": start_utc.isoformat(),
                        "end": end_utc.isoformat(),
                        "machine_ids": [str(m.id) for m in machines],
                        "operator_id": str(cand_op.id),
                    }
                )

    # 2. Try later start times for the same resource set
    earliest_for_set: datetime | None = failed_check.earliest_feasible_start
    if earliest_for_set is not None and earliest_for_set > start_utc:
        probe = earliest_for_set
    else:
        probe = start_utc + timedelta(minutes=15)

    for _ in range(3):
        if len(alternatives) >= 3:
            break
        found = find_earliest_feasible_start_for_set(
            db,
            machines=machines,
            operator=operator,
            target_village_id=target_village_id,
            candidate_start=probe,
            duration_minutes=duration_minutes,
            strategies=strategies,
            exclude_booking_id=exclude_booking_id,
        )
        if found is None:
            break
        alternatives.append(
            {
                "kind": "later_time",
                "start": found.isoformat(),
                "end": (found + timedelta(minutes=duration_minutes)).isoformat(),
                "machine_ids": [str(m.id) for m in machines],
                "operator_id": str(operator.id) if operator else None,
            }
        )
        probe = found + timedelta(minutes=30)

    needed = (
        failed_check.travel_minutes_to_next
        if failed_check.direction == "to_next" and failed_check.travel_minutes_to_next is not None
        else failed_check.travel_minutes_from_previous
    )
    available = (
        failed_check.available_minutes_to_next
        if failed_check.direction == "to_next"
        and failed_check.available_minutes_to_next is not None
        else failed_check.available_minutes_from_previous
    )
    return {
        "resource": {
            "id": str(failed_check.resource_id),
            "type": failed_check.resource_type,
            "label": failed_check.resource_label,
        },
        "direction": failed_check.direction,
        "previous_job": prev_job_info,
        "previous_village": _node_info(db, failed_check.previous_village_id),
        "next_job": next_job_info,
        "next_village": _node_info(db, failed_check.next_village_id),
        "needed_minutes": round(needed, 2),
        "available_minutes": round(available, 2),
        "earliest_feasible_start": (
            failed_check.earliest_feasible_start.isoformat()
            if failed_check.earliest_feasible_start
            else None
        ),
        "alternatives": alternatives[:3],
    }
