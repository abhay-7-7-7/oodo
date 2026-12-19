from datetime import timedelta
from decimal import ROUND_HALF_UP, Decimal
from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.audit import write_audit
from app.core.exceptions import ConflictError, ForbiddenError, NotFoundError, ValidationAppError
from app.core.strategies import Strategies
from app.core.time_utils import now_utc, today_business
from app.modules.auth.models import User, UserRole
from app.modules.bookings.models import Booking
from app.modules.bookings.schemas import BookingCreate
from app.modules.bookings.service import create_booking_internal, transition_booking_status
from app.modules.fleet.models import Machine, Operator
from app.modules.fleet.service import get_operator_by_user
from app.modules.jobs.models import Job, JobDowntime
from app.modules.jobs.schemas import (
    JobCompleteRequest,
    JobConfirmRequest,
    JobDowntimeCreate,
    JobOut,
    JobResolveRequest,
    JobStartRequest,
    JobVerificationResponse,
)
from app.modules.master.models import Farmer, Field, Service
from app.modules.master.service import get_farmer_by_user
from app.modules.notifications.service import render_template

TWO_PLACES = Decimal("0.01")


def _ensure_job_operator_or_admin(db: Session, current_user: User, job: Job) -> None:
    if current_user.role in {UserRole.OWNER.value, UserRole.MANAGER.value}:
        return
    if current_user.role == UserRole.OPERATOR.value:
        op = get_operator_by_user(db, current_user.id)
        if op is not None and job.operator_id == op.id:
            return
    raise ForbiddenError("Not authorized to modify this job")


def list_jobs(
    db: Session,
    current_user: User,
    *,
    status: str | None = None,
    operator_id: UUID | None = None,
    limit: int = 50,
    offset: int = 0,
) -> tuple[list[Job], int]:
    stmt = select(Job)
    if current_user.role == UserRole.OPERATOR.value:
        op = get_operator_by_user(db, current_user.id)
        if op is None:
            return [], 0
        stmt = stmt.where(Job.operator_id == op.id)
    elif current_user.role == UserRole.FARMER.value:
        farmer = get_farmer_by_user(db, current_user.id)
        if farmer is None:
            return [], 0
        stmt = stmt.join(Booking, Job.booking_id == Booking.id).where(
            Booking.farmer_id == farmer.id
        )
    elif operator_id is not None:
        stmt = stmt.where(Job.operator_id == operator_id)

    if status:
        stmt = stmt.where(Job.status == status)

    total = db.scalar(select(func.count()).select_from(stmt.subquery())) or 0
    rows = db.scalars(stmt.order_by(Job.created_at.desc()).limit(limit).offset(offset)).all()
    return list(rows), total


def get_job(db: Session, current_user: User, job_id: UUID) -> Job:
    job = db.get(Job, job_id)
    if job is None:
        raise NotFoundError("Job not found")
    if current_user.role == UserRole.OPERATOR.value:
        op = get_operator_by_user(db, current_user.id)
        if op is None or job.operator_id != op.id:
            raise ForbiddenError("Operators can only view their own jobs")
    elif current_user.role == UserRole.FARMER.value:
        farmer = get_farmer_by_user(db, current_user.id)
        booking = db.get(Booking, job.booking_id)
        if farmer is None or booking is None or booking.farmer_id != farmer.id:
            raise ForbiddenError("Farmers can only view their own jobs")
    return job


def _move_job_machines_to_booking_village(
    db: Session,
    *,
    job: Job,
    booking: Booking,
    actor_id: UUID,
    reason: str,
) -> None:
    from app.modules.bookings.models import BookingAllocation

    field = db.get(Field, booking.field_id)
    if field is None:
        return
    machine_ids: set[UUID] = set()
    if job.primary_machine_id is not None:
        machine_ids.add(job.primary_machine_id)
    alloc_machine_ids = db.scalars(
        select(BookingAllocation.resource_id).where(
            BookingAllocation.booking_id == booking.id,
            BookingAllocation.resource_type == "machine",
            BookingAllocation.status == "active",
        )
    ).all()
    machine_ids.update(alloc_machine_ids)
    now = now_utc()
    for mid in sorted(machine_ids, key=str):
        m = db.get(Machine, mid)
        if m is None:
            continue
        prev_vid = m.current_village_id
        m.current_village_id = field.village_id
        m.location_note = reason
        m.location_updated_at = now
        if prev_vid != field.village_id:
            write_audit(
                db,
                actor_id=actor_id,
                entity="machine",
                entity_id=m.id,
                action="location_moved_by_job",
                before={"current_village_id": prev_vid},
                after={"current_village_id": field.village_id, "job_id": job.id},
                reason=reason,
            )


def start_job(db: Session, job_id: UUID, payload: JobStartRequest, actor: User) -> Job:
    job = db.get(Job, job_id)
    if job is None:
        raise NotFoundError("Job not found")
    _ensure_job_operator_or_admin(db, actor, job)
    if job.status != "assigned":
        raise ConflictError(
            f"Cannot start job in status '{job.status}'",
            code="INVALID_STATE_TRANSITION",
        )
    booking = db.get(Booking, job.booking_id)
    if booking is None:
        raise NotFoundError("Booking not found")

    job.started_at = now_utc()
    job.start_meter = payload.start_meter.quantize(TWO_PLACES, rounding=ROUND_HALF_UP)
    job.status = "started"
    _move_job_machines_to_booking_village(
        db,
        job=job,
        booking=booking,
        actor_id=actor.id,
        reason=f"Job {job.id} started",
    )
    transition_booking_status(db, booking, "in_progress", actor.id, reason="Job started")
    write_audit(
        db,
        actor_id=actor.id,
        entity="job",
        entity_id=job.id,
        action="started",
        before={"status": "assigned"},
        after={"status": "started", "start_meter": str(job.start_meter)},
    )
    db.commit()
    db.refresh(job)
    return job


def add_downtime(db: Session, job_id: UUID, payload: JobDowntimeCreate, actor: User) -> JobDowntime:
    job = db.get(Job, job_id)
    if job is None:
        raise NotFoundError("Job not found")
    _ensure_job_operator_or_admin(db, actor, job)
    if job.status not in {"started", "completed"}:
        raise ConflictError(
            f"Cannot record downtime when job status is '{job.status}'",
            code="INVALID_STATE_TRANSITION",
        )
    dt = JobDowntime(
        job_id=job.id,
        minutes=payload.minutes,
        reason=payload.reason,
        note=payload.note,
        billable=payload.billable,
    )
    db.add(dt)
    db.flush()
    write_audit(
        db,
        actor_id=actor.id,
        entity="job_downtime",
        entity_id=dt.id,
        action="created",
        after=payload.model_dump(),
    )
    db.commit()
    db.refresh(dt)
    return dt


def add_job_photo(
    db: Session,
    job_id: UUID,
    filename: str,
    content: bytes,
    actor: User,
    strategies: Strategies,
) -> Job:
    job = db.get(Job, job_id)
    if job is None:
        raise NotFoundError("Job not found")
    _ensure_job_operator_or_admin(db, actor, job)
    if not content:
        raise ValidationAppError("Uploaded file is empty")
    url = strategies.storage.save(filename, content, subdir="jobs")
    job.photo_urls = [*(job.photo_urls or []), url]
    write_audit(
        db,
        actor_id=actor.id,
        entity="job",
        entity_id=job.id,
        action="photo_uploaded",
        after={"url": url},
    )
    db.commit()
    db.refresh(job)
    return job


def _compute_billable_hours(db: Session, job: Job) -> Decimal:
    if job.start_meter is None or job.end_meter is None:
        return Decimal("0.00")
    meter_hours = job.end_meter - job.start_meter
    non_billable_minutes = (
        db.scalar(
            select(func.coalesce(func.sum(JobDowntime.minutes), 0)).where(
                JobDowntime.job_id == job.id,
                JobDowntime.billable.is_(False),
            )
        )
        or 0
    )
    deducted = Decimal(str(non_billable_minutes)) / Decimal("60")
    net = max(Decimal("0.00"), meter_hours - deducted)
    return net.quantize(TWO_PLACES, rounding=ROUND_HALF_UP)


def complete_job(
    db: Session,
    job_id: UUID,
    payload: JobCompleteRequest,
    actor: User,
    strategies: Strategies,
) -> Job:
    job = db.get(Job, job_id)
    if job is None:
        raise NotFoundError("Job not found")
    _ensure_job_operator_or_admin(db, actor, job)
    if job.status != "started":
        raise ConflictError(
            f"Cannot complete job in status '{job.status}'",
            code="INVALID_STATE_TRANSITION",
        )
    if job.start_meter is None:
        raise ValidationAppError("start_meter must be recorded before completing a job")
    if payload.end_meter < job.start_meter:
        raise ValidationAppError("end_meter must be greater than or equal to start_meter")
    if not (job.photo_urls and len(job.photo_urls) >= 1):
        raise ValidationAppError("At least one job photo is required before completing a job")

    booking = db.get(Booking, job.booking_id)
    if booking is None:
        raise NotFoundError("Booking not found")

    job.ended_at = now_utc()
    job.end_meter = payload.end_meter.quantize(TWO_PLACES, rounding=ROUND_HALF_UP)
    job.area_done_acres = payload.area_done_acres.quantize(
        Decimal("0.0001"), rounding=ROUND_HALF_UP
    )
    job.billable_hours = _compute_billable_hours(db, job)
    job.status = "completed"

    # Add engine hours to primary machine
    meter_delta = job.end_meter - job.start_meter
    if job.primary_machine_id is not None and meter_delta > 0:
        machine = db.get(Machine, job.primary_machine_id)
        if machine is not None:
            machine.engine_hours = (machine.engine_hours + meter_delta).quantize(
                TWO_PLACES, rounding=ROUND_HALF_UP
            )

    _move_job_machines_to_booking_village(
        db,
        job=job,
        booking=booking,
        actor_id=actor.id,
        reason=f"Job {job.id} completed",
    )
    transition_booking_status(db, booking, "completed", actor.id, reason="Job completed")

    # Notify farmer in Hindi to confirm
    farmer = db.get(Farmer, booking.farmer_id)
    farmer_user = db.get(User, farmer.user_id) if farmer else None
    service = db.get(Service, booking.service_id)
    if farmer and farmer_user:
        body = render_template(
            "job_completed_confirm",
            farmer_name=farmer_user.name,
            service_name=service.name if service else "सेवा",
        )
        strategies.notifications.send(
            db,
            channel="whatsapp",
            template_key="job_completed_confirm",
            body=body,
            language="hi",
            farmer_id=farmer.id,
            user_id=farmer_user.id,
            related_type="job",
            related_id=job.id,
        )

    write_audit(
        db,
        actor_id=actor.id,
        entity="job",
        entity_id=job.id,
        action="completed",
        before={"status": "started"},
        after={
            "status": "completed",
            "end_meter": str(job.end_meter),
            "area_done_acres": str(job.area_done_acres),
            "billable_hours": str(job.billable_hours),
        },
    )
    db.commit()
    db.refresh(job)

    strategies.events.publish(
        "job_completed",
        {
            "job_id": str(job.id),
            "booking_id": str(booking.id),
            "meter_delta": str(meter_delta),
            "area_done_acres": str(job.area_done_acres),
        },
    )
    return job


def _finalize_verification(
    db: Session,
    *,
    job: Job,
    booking: Booking,
    actor: User,
    strategies: Strategies,
    verified_area_acres: Decimal,
    billable_hours: Decimal,
    confirm_method: str,
    reason: str | None = None,
) -> JobVerificationResponse:
    from app.modules.billing.service import issue_job_invoice

    now = now_utc()
    before_status = job.status
    job.verified_area_acres = verified_area_acres.quantize(
        Decimal("0.0001"), rounding=ROUND_HALF_UP
    )
    job.billable_hours = billable_hours.quantize(TWO_PLACES, rounding=ROUND_HALF_UP)
    job.status = "verified"
    job.farmer_confirmed_at = now
    job.confirm_method = confirm_method

    transition_booking_status(db, booking, "verified", actor.id, reason=reason or "Job verified")

    invoice = issue_job_invoice(
        db,
        job=job,
        booking=booking,
        actor=actor,
        strategies=strategies,
    )

    # Stubble-burning rule: auto-create pending Straw Reaper booking after combine verification
    followup_booking_id: UUID | None = None
    service = db.get(Service, booking.service_id)
    if service is not None and service.code == "combine_harvester":
        straw_reaper = db.scalar(select(Service).where(Service.code == "straw_reaper"))
        existing_followup = db.scalar(
            select(Booking).where(Booking.parent_booking_id == booking.id)
        )
        if straw_reaper is not None and existing_followup is None:
            followup = create_booking_internal(
                db,
                BookingCreate(
                    farmer_id=booking.farmer_id,
                    field_id=booking.field_id,
                    service_id=straw_reaper.id,
                    group_id=booking.group_id,
                    source="auto_followup",
                    requested_date=today_business() + timedelta(days=1),
                    notes="Auto-created after combine harvester verification (stubble-burning rule)",
                ),
                actor=actor,
                strategies=strategies,
                parent_booking_id=booking.id,
                commit=False,
            )
            followup_booking_id = followup.id
            farmer = db.get(Farmer, booking.farmer_id)
            farmer_user = db.get(User, farmer.user_id) if farmer else None
            field = db.get(Field, booking.field_id)
            if farmer and farmer_user:
                body = render_template(
                    "straw_reaper_followup",
                    farmer_name=farmer_user.name,
                    field_name=field.name if field else "",
                )
                strategies.notifications.send(
                    db,
                    channel="whatsapp",
                    template_key="straw_reaper_followup",
                    body=body,
                    language="hi",
                    farmer_id=farmer.id,
                    user_id=farmer_user.id,
                    related_type="booking",
                    related_id=followup.id,
                )

    write_audit(
        db,
        actor_id=actor.id,
        entity="job",
        entity_id=job.id,
        action="verified",
        before={"status": before_status},
        after={
            "status": "verified",
            "verified_area_acres": str(job.verified_area_acres),
            "billable_hours": str(job.billable_hours),
            "invoice_id": invoice.id,
            "followup_booking_id": followup_booking_id,
        },
        reason=reason,
    )
    db.commit()
    db.refresh(job)

    strategies.events.publish(
        "job_verified",
        {
            "job_id": str(job.id),
            "booking_id": str(booking.id),
            "invoice_id": str(invoice.id),
            "invoice_number": invoice.number,
            "followup_booking_id": str(followup_booking_id) if followup_booking_id else None,
        },
    )
    return JobVerificationResponse(
        job=JobOut.model_validate(job),
        invoice_id=invoice.id,
        invoice_number=invoice.number,
        followup_booking_id=followup_booking_id,
    )


def confirm_job(
    db: Session,
    job_id: UUID,
    payload: JobConfirmRequest,
    actor: User,
    strategies: Strategies,
) -> JobVerificationResponse:
    job = db.get(Job, job_id)
    if job is None:
        raise NotFoundError("Job not found")
    booking = db.get(Booking, job.booking_id)
    if booking is None:
        raise NotFoundError("Booking not found")

    if actor.role == UserRole.FARMER.value:
        farmer = get_farmer_by_user(db, actor.id)
        if farmer is None or booking.farmer_id != farmer.id:
            raise ForbiddenError("Farmers can only confirm their own jobs")
        confirm_method = "farmer_app"
    elif actor.role in {UserRole.OWNER.value, UserRole.MANAGER.value}:
        confirm_method = "staff_on_behalf"
    else:
        raise ForbiddenError("Only farmers or admin staff can confirm jobs")

    if job.status != "completed":
        raise ConflictError(
            f"Cannot confirm job in status '{job.status}'",
            code="INVALID_STATE_TRANSITION",
        )

    job.farmer_note = payload.farmer_note
    if not payload.accept:
        job.status = "disputed"
        job.farmer_confirmed_at = now_utc()
        job.confirm_method = confirm_method
        write_audit(
            db,
            actor_id=actor.id,
            entity="job",
            entity_id=job.id,
            action="disputed",
            before={"status": "completed"},
            after={"status": "disputed", "farmer_note": payload.farmer_note},
        )
        db.commit()
        db.refresh(job)
        return JobVerificationResponse(job=JobOut.model_validate(job))

    billable_hours = _compute_billable_hours(db, job)
    verified_area = job.area_done_acres if job.area_done_acres is not None else booking.area_acres
    return _finalize_verification(
        db,
        job=job,
        booking=booking,
        actor=actor,
        strategies=strategies,
        verified_area_acres=verified_area,
        billable_hours=billable_hours,
        confirm_method=confirm_method,
        reason=payload.farmer_note or "Confirmed accepted",
    )


def resolve_job_dispute(
    db: Session,
    job_id: UUID,
    payload: JobResolveRequest,
    actor: User,
    strategies: Strategies,
) -> JobVerificationResponse:
    job = db.get(Job, job_id)
    if job is None:
        raise NotFoundError("Job not found")
    if job.status not in {"disputed", "completed"}:
        raise ConflictError(
            f"Cannot resolve job in status '{job.status}'",
            code="INVALID_STATE_TRANSITION",
        )
    booking = db.get(Booking, job.booking_id)
    if booking is None:
        raise NotFoundError("Booking not found")

    return _finalize_verification(
        db,
        job=job,
        booking=booking,
        actor=actor,
        strategies=strategies,
        verified_area_acres=payload.verified_area_acres,
        billable_hours=payload.billable_hours,
        confirm_method="staff_on_behalf",
        reason=payload.reason,
    )


def get_operator_for_user(db: Session, user_id: UUID) -> Operator | None:
    return get_operator_by_user(db, user_id)
