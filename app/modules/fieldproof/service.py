"""FieldProof evidence-based completion, hash-chained audit, review, billing, and Merkle anchors."""

from __future__ import annotations

import uuid
from datetime import date, datetime, timedelta
from decimal import Decimal
from typing import Any
from uuid import UUID

from app.algorithms.billing_rules import ZERO, BillingCalculation, compute_billing, q2
from app.algorithms.evidence_flags import (
    DEFAULT_FIELDPROOF_SETTINGS,
    FlagEvalInputs,
    evaluate_evidence_flags,
)
from app.algorithms.geo_math import haversine_km
from app.algorithms.hashchain import (
    GENESIS_HASH,
    canonical_json,
    chain_hash,
    sha256_hex,
    verify_chain,
)
from app.algorithms.merkle import build_tree, verify_proof
from app.algorithms.polygon import polygon_area_acres
from app.core.audit import write_audit
from app.core.config import get_settings
from app.core.exceptions import (
    ConflictError,
    ForbiddenError,
    NotFoundError,
    ValidationAppError,
)
from app.core.strategies import Strategies
from app.core.time_utils import business_day_bounds_utc, ensure_utc, now_utc
from app.modules.auth.models import User, UserRole
from app.modules.billing.models import Invoice, Payment
from app.modules.billing.service import NO_GST_NOTE, create_invoice_record
from app.modules.bookings.models import Booking
from app.modules.fieldproof.models import (
    EvidenceFile,
    FieldProofAnchor,
    FieldProofSetting,
    JobEvent,
    JobRecord,
)
from app.modules.fieldproof.schemas import (
    AdjustBillingRequest,
    AnchorProofResponse,
    AnchorVerifyResponse,
    CalcLinePreview,
    CalcPreview,
    ChainVerifyOut,
    ConfirmationSummary,
    EvidenceUploadOut,
    FieldProofJobDetailResponse,
    FieldProofStatsOut,
    InvoiceBriefOut,
    JobAmendRequest,
    JobRecordOut,
    JobRecordVersionSummary,
    RecordDiffResponse,
    RecordReviewRequest,
    ReviewQueueItem,
    VerificationSummary,
)
from app.modules.fleet.models import Machine
from app.modules.jobs.models import Job, JobDowntime
from app.modules.master.models import Farmer, Field, Service, Village
from app.modules.master.service import get_effective_rate, get_farmer_by_user
from sqlalchemy import func, select, text
from sqlalchemy.orm import Session

TWO_PLACES = Decimal("0.01")


def lock_job(db: Session, job_id: UUID) -> None:
    """Acquire a transaction-scoped Postgres advisory lock for ``job_id``."""
    db.execute(
        text("SELECT pg_advisory_xact_lock(hashtextextended(:key, 0))"),
        {"key": f"job:{job_id}"},
    )


def get_fp_settings(db: Session) -> dict[str, Any]:
    merged = dict(DEFAULT_FIELDPROOF_SETTINGS)
    for row in db.scalars(select(FieldProofSetting)).all():
        merged[row.key] = row.value
    return merged


def update_fp_settings(db: Session, values: dict[str, Any], actor: User) -> dict[str, Any]:
    now = now_utc()
    before = get_fp_settings(db)
    for k, v in values.items():
        if k not in DEFAULT_FIELDPROOF_SETTINGS:
            raise ValidationAppError(f"Unknown FieldProof setting key: {k}")
        existing = db.get(FieldProofSetting, k)
        if existing is not None:
            existing.value = v
            existing.updated_by = actor.id
            existing.updated_at = now
        else:
            db.add(FieldProofSetting(key=k, value=v, updated_by=actor.id, updated_at=now))
    after = {**before, **values}
    write_audit(
        db,
        actor_id=actor.id,
        entity="fieldproof_settings",
        entity_id="global",
        action="updated",
        before=before,
        after=after,
    )
    db.commit()
    return get_fp_settings(db)


def _ensure_job_read_access(db: Session, current_user: User, job: Job) -> None:
    if current_user.role in {UserRole.OWNER.value, UserRole.MANAGER.value, UserRole.MECHANIC.value}:
        return
    if current_user.role == UserRole.OPERATOR.value:
        from app.modules.fleet.service import get_operator_by_user

        op = get_operator_by_user(db, current_user.id)
        if op is not None and job.operator_id == op.id:
            return
        raise ForbiddenError("Operators can only access their own jobs")
    if current_user.role == UserRole.FARMER.value:
        farmer = get_farmer_by_user(db, current_user.id)
        booking = db.get(Booking, job.booking_id)
        if farmer is not None and booking is not None and booking.farmer_id == farmer.id:
            return
        raise ForbiddenError("Farmers can only access their own jobs")
    raise ForbiddenError("Not authorized to view this job")


def _ensure_job_write_access(db: Session, current_user: User, job: Job) -> None:
    if current_user.role in {UserRole.OWNER.value, UserRole.MANAGER.value}:
        return
    if current_user.role == UserRole.OPERATOR.value:
        from app.modules.fleet.service import get_operator_by_user

        op = get_operator_by_user(db, current_user.id)
        if op is not None and job.operator_id == op.id:
            return
    raise ForbiddenError("Not authorized to modify this job")


def _event_hash_payload(
    *,
    job_id: UUID,
    seq: int,
    event_type: str,
    actor_id: UUID | None,
    actor_role: str,
    at: datetime,
    client_at: datetime | None,
    record_id: UUID | None,
    payload: dict[str, Any],
) -> dict[str, Any]:
    return {
        "job_id": str(job_id),
        "seq": seq,
        "event_type": event_type,
        "actor_id": str(actor_id) if actor_id else None,
        "actor_role": actor_role,
        "at": at,
        "client_at": client_at,
        "record_id": str(record_id) if record_id else None,
        "payload": payload,
    }


def append_job_event(
    db: Session,
    *,
    job_id: UUID,
    event_type: str,
    actor_id: UUID | None,
    actor_role: str,
    payload: dict[str, Any],
    record_id: UUID | None = None,
    client_at: datetime | None = None,
    at: datetime | None = None,
) -> JobEvent:
    lock_job(db, job_id)
    last = db.scalar(
        select(JobEvent).where(JobEvent.job_id == job_id).order_by(JobEvent.seq.desc()).limit(1)
    )
    next_seq = (last.seq + 1) if last is not None else 1
    prev_hash = last.hash if last is not None else GENESIS_HASH
    ts = ensure_utc(at) if at else now_utc()
    cli_ts = ensure_utc(client_at) if client_at else None

    hp = _event_hash_payload(
        job_id=job_id,
        seq=next_seq,
        event_type=event_type,
        actor_id=actor_id,
        actor_role=actor_role,
        at=ts,
        client_at=cli_ts,
        record_id=record_id,
        payload=payload,
    )
    ev = JobEvent(
        id=uuid.uuid4(),
        job_id=job_id,
        seq=next_seq,
        event_type=event_type,
        actor_id=actor_id,
        actor_role=actor_role,
        at=ts,
        client_at=cli_ts,
        payload=payload,
        record_id=record_id,
        prev_hash=prev_hash,
        hash=chain_hash(prev_hash, hp),
    )
    db.add(ev)
    db.flush()
    return ev


def verify_job_chain(db: Session, job_id: UUID) -> ChainVerifyOut:
    if db.get(Job, job_id) is None:
        raise NotFoundError("Job not found")
    events = list(
        db.scalars(
            select(JobEvent).where(JobEvent.job_id == job_id).order_by(JobEvent.seq.asc())
        ).all()
    )
    entries = [
        {
            "prev_hash": ev.prev_hash,
            "hash": ev.hash,
            "payload": _event_hash_payload(
                job_id=ev.job_id,
                seq=ev.seq,
                event_type=ev.event_type,
                actor_id=ev.actor_id,
                actor_role=ev.actor_role,
                at=ev.at,
                client_at=ev.client_at,
                record_id=ev.record_id,
                payload=ev.payload or {},
            ),
        }
        for ev in events
    ]
    valid, broken_idx = verify_chain(entries)
    broken_seq = events[broken_idx].seq if (not valid and broken_idx is not None) else None
    head_hash = events[-1].hash if events else GENESIS_HASH
    return ChainVerifyOut(
        valid=valid,
        length=len(events),
        head_hash=head_hash,
        broken_at_seq=broken_seq,
        checked_at=now_utc(),
    )


def _unbillable_downtime_hours(db: Session, job_id: UUID) -> Decimal:
    mins = (
        db.scalar(
            select(func.coalesce(func.sum(JobDowntime.minutes), 0)).where(
                JobDowntime.job_id == job_id,
                JobDowntime.billable.is_(False),
            )
        )
        or 0
    )
    return q2(Decimal(str(mins)) / Decimal("60"))


def compute_billing_for_record(
    db: Session,
    *,
    job: Job,
    booking: Booking,
    record: JobRecord | None,
) -> BillingCalculation | None:
    service = db.get(Service, booking.service_id)
    if service is None:
        return None
    rate, _ = get_effective_rate(db, service, booking.group_id)
    group_rate = rate if booking.group_id is not None and rate != service.rate else None
    unbillable_h = _unbillable_downtime_hours(db, job.id)

    if record is not None:
        s_meter = record.start_meter
        e_meter = record.end_meter
        acres = record.area_acres
        meter_h = q2(max(ZERO, e_meter - s_meter))
        verified_h = q2(max(ZERO, meter_h - unbillable_h))
    else:
        s_meter = job.start_meter
        e_meter = job.end_meter
        acres = (
            job.verified_area_acres
            if job.verified_area_acres is not None
            else (job.area_done_acres if job.area_done_acres is not None else booking.area_acres)
        )
        if s_meter is not None and e_meter is not None:
            verified_h = q2(max(ZERO, q2(e_meter - s_meter) - unbillable_h))
        else:
            verified_h = job.billable_hours or ZERO

    return compute_billing(
        service_code=service.code,
        service_name=service.name,
        billing_basis=service.billing_basis,
        verified_hours=verified_h,
        verified_acres=acres,
        rate=service.rate,
        group_rate=group_rate,
        unbillable_downtime_hours=unbillable_h,
        start_meter=s_meter,
        end_meter=e_meter,
    )


def _calc_preview_out(calc: BillingCalculation | None, *, is_preview: bool) -> CalcPreview | None:
    if calc is None:
        return None
    return CalcPreview(
        lines=[
            CalcLinePreview(
                description=ln.description,
                formula=ln.formula,
                inputs=ln.inputs,
                amount=ln.amount,
            )
            for ln in calc.lines
        ],
        total=calc.total,
        is_preview=is_preview,
    )


def _build_derived_and_flags(
    db: Session,
    *,
    job: Job,
    booking: Booking,
    start_meter: Decimal,
    end_meter: Decimal,
    area_acres: Decimal,
    boundary_points: list[dict[str, Any]] | None,
    gps_end: dict[str, Any] | None,
    evidence_rows: list[EvidenceFile],
    recorded_at: datetime,
    client_recorded_at: datetime | None,
    settings: dict[str, Any],
) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    field = db.get(Field, booking.field_id)
    village = db.get(Village, field.village_id) if field else None
    service = db.get(Service, booking.service_id)

    gps_area_acres: float | None = None
    if boundary_points is not None:
        try:
            gps_area_acres = round(polygon_area_acres(boundary_points), 4)
        except ValueError as exc:
            raise ValidationAppError(f"Invalid boundary polygon: {exc}") from exc

    distance_to_field_km: float | None = None
    gps_present = False
    max_acc: float | None = None
    lat_val: float | None = None
    lng_val: float | None = None
    if gps_end and gps_end.get("lat") is not None and gps_end.get("lng") is not None:
        lat_val = float(gps_end["lat"])
        lng_val = float(gps_end["lng"])
        gps_present = True
        if gps_end.get("accuracy_m") is not None:
            max_acc = float(gps_end["accuracy_m"])
    elif any(ev.gps_lat is not None and ev.gps_lng is not None for ev in evidence_rows):
        with_gps = [ev for ev in evidence_rows if ev.gps_lat is not None and ev.gps_lng is not None]
        lat_val = float(with_gps[-1].gps_lat)
        lng_val = float(with_gps[-1].gps_lng)
        gps_present = True

    accs = [float(ev.gps_accuracy_m) for ev in evidence_rows if ev.gps_accuracy_m is not None]
    if max_acc is not None:
        accs.append(max_acc)
    effective_max_acc = max(accs) if accs else None

    if lat_val is not None and lng_val is not None:
        ref_lat = (
            float(field.lat)
            if (field and field.lat is not None)
            else (float(village.lat) if village else None)
        )
        ref_lng = (
            float(field.lng)
            if (field and field.lng is not None)
            else (float(village.lng) if village else None)
        )
        if ref_lat is not None and ref_lng is not None:
            distance_to_field_km = round(haversine_km(lat_val, lng_val, ref_lat, ref_lng), 3)

    # Last verified end meter on same primary machine (excluding current job)
    last_verified_end: Decimal | None = None
    if job.primary_machine_id is not None:
        last_verified_end = db.scalar(
            select(Job.end_meter)
            .where(
                Job.primary_machine_id == job.primary_machine_id,
                Job.id != job.id,
                Job.status == "verified",
                Job.end_meter.is_not(None),
            )
            .order_by(Job.ended_at.desc())
            .limit(1)
        )

    unbillable_h = float(_unbillable_downtime_hours(db, job.id))
    elapsed_h: float | None = None
    if job.started_at is not None:
        elapsed_h = max(0.0, (recorded_at - ensure_utc(job.started_at)).total_seconds() / 3600.0)

    skew_s: float | None = None
    if client_recorded_at is not None:
        skew_s = (recorded_at - ensure_utc(client_recorded_at)).total_seconds()

    meter_h = q2(max(ZERO, end_meter - start_meter))
    billable_h = q2(max(ZERO, meter_h - Decimal(str(unbillable_h))))
    throughput = float(area_acres) / float(meter_h) if meter_h > 0 else None
    dup_count = sum(1 for ev in evidence_rows if ev.duplicate_of_evidence_id is not None)

    flags = evaluate_evidence_flags(
        FlagEvalInputs(
            billing_basis=service.billing_basis if service else "hour",
            start_meter=start_meter,
            end_meter=end_meter,
            reported_area_acres=area_acres,
            field_area_acres=field.area_acres if field else booking.area_acres,
            service_throughput_acres_per_hour=service.throughput_acres_per_hour
            if service
            else Decimal("1.0"),
            machine_last_verified_end_meter=last_verified_end,
            elapsed_clock_hours=elapsed_h,
            unbillable_downtime_hours=unbillable_h,
            gps_area_acres=gps_area_acres,
            distance_to_field_km=distance_to_field_km,
            gps_present=gps_present,
            max_gps_accuracy_m=effective_max_acc,
            clock_skew_seconds=skew_s,
            evidence_categories=tuple(ev.category for ev in evidence_rows),
            duplicate_photo_count=dup_count,
        ),
        settings=settings,
    )

    derived = {
        "meter_hours": str(meter_h),
        "unbillable_downtime_hours": f"{unbillable_h:.2f}",
        "billable_hours": str(billable_h),
        "throughput_acres_per_hour": round(throughput, 3) if throughput is not None else None,
        "gps_area_acres": gps_area_acres,
        "distance_to_field_km": distance_to_field_km,
        "machine_last_verified_end_meter": str(last_verified_end)
        if last_verified_end is not None
        else None,
    }
    return derived, [f.as_dict() for f in flags]


def create_job_record(
    db: Session,
    *,
    job: Job,
    booking: Booking,
    kind: str,
    actor: User,
    start_meter: Decimal,
    end_meter: Decimal,
    area_acres: Decimal,
    boundary_points: list[dict[str, Any]] | None,
    gps_start: dict[str, Any] | None,
    gps_end: dict[str, Any] | None,
    evidence_ids: list[int],
    notes: str | None,
    reason: str | None,
    client_record_id: str | None,
    client_recorded_at: datetime | None,
    require_photos: bool = True,
) -> JobRecord:
    lock_job(db, job.id)

    if client_record_id:
        existing = db.scalar(
            select(JobRecord).where(
                JobRecord.job_id == job.id,
                JobRecord.client_record_id == client_record_id,
            )
        )
        if existing is not None:
            return existing

    evidence_rows = (
        list(
            db.scalars(
                select(EvidenceFile).where(
                    EvidenceFile.id.in_(evidence_ids),
                    EvidenceFile.job_id == job.id,
                )
            ).all()
        )
        if evidence_ids
        else []
    )
    if len(evidence_ids) != len(evidence_rows):
        raise ValidationAppError("One or more evidence_ids do not belong to this job")

    settings = get_fp_settings(db)
    recorded_at = now_utc()
    derived, flags = _build_derived_and_flags(
        db,
        job=job,
        booking=booking,
        start_meter=start_meter,
        end_meter=end_meter,
        area_acres=area_acres,
        boundary_points=boundary_points,
        gps_end=gps_end,
        evidence_rows=evidence_rows,
        recorded_at=recorded_at,
        client_recorded_at=client_recorded_at,
        settings=settings,
    )

    if require_photos:
        missing_photo = next((f for f in flags if f["code"] == "MISSING_REQUIRED_PHOTO"), None)
        if missing_photo is not None:
            raise ValidationAppError(
                missing_photo["message"],
                code="MISSING_REQUIRED_PHOTO",
                details=missing_photo["details"],
            )

    prev_rec = db.scalar(
        select(JobRecord)
        .where(JobRecord.job_id == job.id)
        .order_by(JobRecord.version.desc())
        .limit(1)
    )
    version = (prev_rec.version + 1) if prev_rec is not None else 1
    prev_hash = prev_rec.hash if prev_rec is not None else GENESIS_HASH

    content_payload = {
        "job_id": str(job.id),
        "version": version,
        "kind": kind,
        "start_meter": str(start_meter),
        "end_meter": str(end_meter),
        "area_acres": str(area_acres),
        "boundary_points": boundary_points,
        "gps_start": gps_start,
        "gps_end": gps_end,
        "evidence_ids": sorted(evidence_ids),
        "notes": notes,
        "reason": reason,
        "flags": flags,
        "derived": derived,
    }
    content_hash = sha256_hex(canonical_json(content_payload))
    rec_hash = chain_hash(
        prev_hash,
        {
            "job_id": str(job.id),
            "version": version,
            "kind": kind,
            "recorded_at": recorded_at,
            "content_hash": content_hash,
        },
    )

    rec = JobRecord(
        id=uuid.uuid4(),
        job_id=job.id,
        version=version,
        kind=kind,
        recorded_by=actor.id,
        recorded_by_role=actor.role,
        recorded_at=recorded_at,
        client_recorded_at=ensure_utc(client_recorded_at) if client_recorded_at else None,
        client_record_id=client_record_id,
        start_meter=start_meter,
        end_meter=end_meter,
        area_acres=area_acres,
        boundary_points=boundary_points,
        gps_start=gps_start,
        gps_end=gps_end,
        evidence_ids=sorted(evidence_ids),
        notes=notes,
        reason=reason,
        supersedes_id=prev_rec.id if prev_rec else None,
        flags=flags,
        derived=derived,
        content_hash=content_hash,
        prev_hash=prev_hash,
        hash=rec_hash,
    )
    db.add(rec)
    db.flush()

    # Maintain denormalised projection on jobs
    job.current_record_id = rec.id
    job.start_meter = start_meter
    job.end_meter = end_meter
    job.area_done_acres = area_acres
    job.billable_hours = Decimal(derived["billable_hours"])

    return rec


def upload_evidence(
    db: Session,
    *,
    job_id: UUID,
    category: str,
    filename: str,
    mime: str,
    content: bytes,
    actor: User,
    strategies: Strategies,
    client_sha256: str | None = None,
    gps_lat: Decimal | None = None,
    gps_lng: Decimal | None = None,
    gps_accuracy_m: Decimal | None = None,
    captured_at: datetime | None = None,
    commit: bool = True,
) -> EvidenceUploadOut:
    job = db.get(Job, job_id)
    if job is None:
        raise NotFoundError("Job not found")
    _ensure_job_write_access(db, actor, job)
    if not content:
        raise ValidationAppError("Uploaded file is empty")

    server_sha = sha256_hex(content)
    if client_sha256 and client_sha256.strip().lower() != server_sha:
        raise ValidationAppError(
            "Client sha256 does not match uploaded file bytes",
            code="HASH_MISMATCH",
        )

    dup = db.scalar(
        select(EvidenceFile)
        .where(EvidenceFile.sha256 == server_sha, EvidenceFile.job_id != job_id)
        .order_by(EvidenceFile.id.asc())
        .limit(1)
    )
    storage_url = strategies.storage.save(filename, content, subdir="jobs")
    now = now_utc()
    ev_file = EvidenceFile(
        job_id=job.id,
        category=category,
        sha256=server_sha,
        size_bytes=len(content),
        mime=mime or "application/octet-stream",
        storage_key=storage_url,
        gps_lat=gps_lat,
        gps_lng=gps_lng,
        gps_accuracy_m=gps_accuracy_m,
        captured_at_client=ensure_utc(captured_at) if captured_at else None,
        uploaded_by=actor.id,
        uploaded_at=now,
        duplicate_of_evidence_id=dup.id if dup else None,
    )
    db.add(ev_file)
    db.flush()

    job.photo_urls = [*(job.photo_urls or []), storage_url]
    append_job_event(
        db,
        job_id=job.id,
        event_type="evidence_added",
        actor_id=actor.id,
        actor_role=actor.role,
        client_at=captured_at,
        payload={
            "evidence_id": ev_file.id,
            "category": category,
            "sha256": server_sha,
            "size_bytes": len(content),
            "duplicate_of_evidence_id": dup.id if dup else None,
        },
        at=now,
    )
    if commit:
        db.commit()
        db.refresh(ev_file)

    return EvidenceUploadOut(
        id=ev_file.id,
        job_id=ev_file.job_id,
        category=ev_file.category,
        sha256=ev_file.sha256,
        size_bytes=ev_file.size_bytes,
        mime=ev_file.mime,
        url=ev_file.storage_key,
        gps_lat=ev_file.gps_lat,
        gps_lng=ev_file.gps_lng,
        gps_accuracy_m=ev_file.gps_accuracy_m,
        captured_at_client=ev_file.captured_at_client,
        uploaded_at=ev_file.uploaded_at,
        duplicate_of_evidence_id=ev_file.duplicate_of_evidence_id,
        duplicate_of_job_id=dup.job_id if dup else None,
    )


def get_job_fieldproof_detail(
    db: Session, current_user: User, job_id: UUID
) -> FieldProofJobDetailResponse:
    job = db.get(Job, job_id)
    if job is None:
        raise NotFoundError("Job not found")
    _ensure_job_read_access(db, current_user, job)
    booking = db.get(Booking, job.booking_id)
    if booking is None:
        raise NotFoundError("Booking not found")

    records = list(
        db.scalars(
            select(JobRecord).where(JobRecord.job_id == job_id).order_by(JobRecord.version.asc())
        ).all()
    )
    current_rec = records[-1] if records else None
    chain = verify_job_chain(db, job_id)

    # Confirmation state relative to current head record
    last_confirm = db.scalar(
        select(JobEvent)
        .where(
            JobEvent.job_id == job_id,
            JobEvent.event_type.in_(["farmer_confirmed", "farmer_disputed"]),
        )
        .order_by(JobEvent.seq.desc())
        .limit(1)
    )
    if last_confirm is None:
        conf_state = "none"
        conf_at = None
        bound_hash = None
    else:
        conf_at = last_confirm.at
        bound_hash = (last_confirm.payload or {}).get("record_hash")
        if current_rec is not None and bound_hash == current_rec.hash:
            conf_state = "current"
        else:
            conf_state = "stale"

    if job.status == "verified":
        ver_status = "verified"
    elif job.status == "needs_review":
        ver_status = "needs_review"
    elif job.status == "disputed":
        ver_status = "disputed"
    elif job.status == "completed":
        ver_status = "awaiting_farmer"
    else:
        ver_status = "pending"

    svc = db.get(Service, booking.service_id)
    ver_summary = VerificationSummary(
        status=ver_status,  # type: ignore[arg-type]
        verified_hours=job.billable_hours,
        verified_acres=job.verified_area_acres,
        verified_at=job.farmer_confirmed_at if job.status == "verified" else None,
        basis=svc.billing_basis if svc else "hour",
    )

    inv = db.scalar(
        select(Invoice)
        .where(Invoice.source_type == "job", Invoice.source_id == job.id, Invoice.status != "void")
        .order_by(Invoice.created_at.desc())
        .limit(1)
    )
    inv_brief = (
        InvoiceBriefOut(id=inv.id, number=inv.number, total=inv.total) if inv is not None else None
    )

    calc = compute_billing_for_record(db, job=job, booking=booking, record=current_rec)
    calc_out = _calc_preview_out(calc, is_preview=inv is None)

    return FieldProofJobDetailResponse(
        job={
            "id": str(job.id),
            "booking_id": str(job.booking_id),
            "status": job.status,
            "started_at": job.started_at.isoformat() if job.started_at else None,
            "ended_at": job.ended_at.isoformat() if job.ended_at else None,
            "start_meter": str(job.start_meter) if job.start_meter is not None else None,
            "end_meter": str(job.end_meter) if job.end_meter is not None else None,
            "area_done_acres": str(job.area_done_acres)
            if job.area_done_acres is not None
            else None,
            "verified_area_acres": (
                str(job.verified_area_acres) if job.verified_area_acres is not None else None
            ),
            "billable_hours": str(job.billable_hours) if job.billable_hours is not None else None,
            "current_record_id": str(job.current_record_id) if job.current_record_id else None,
        },
        current_record=JobRecordOut.model_validate(current_rec) if current_rec else None,
        versions=[
            JobRecordVersionSummary(
                id=r.id,
                version=r.version,
                kind=r.kind,
                recorded_by_role=r.recorded_by_role,
                recorded_at=r.recorded_at,
                hash=r.hash,
                flag_count=len(r.flags or []),
                has_critical_flag=any(f.get("severity") == "critical" for f in (r.flags or [])),
            )
            for r in records
        ],
        verification=ver_summary,
        confirmation=ConfirmationSummary(
            state=conf_state,  # type: ignore[arg-type]
            at=conf_at,
            bound_hash=bound_hash,
        ),
        chain=chain,
        invoice=inv_brief,
        calc=calc_out,
    )


def get_record(db: Session, current_user: User, record_id: UUID) -> JobRecord:
    rec = db.get(JobRecord, record_id)
    if rec is None:
        raise NotFoundError("Job record not found")
    job = db.get(Job, rec.job_id)
    if job is None:
        raise NotFoundError("Job not found")
    _ensure_job_read_access(db, current_user, job)
    return rec


def get_job_timeline(db: Session, current_user: User, job_id: UUID) -> list[JobEvent]:
    job = db.get(Job, job_id)
    if job is None:
        raise NotFoundError("Job not found")
    _ensure_job_read_access(db, current_user, job)
    return list(
        db.scalars(
            select(JobEvent).where(JobEvent.job_id == job_id).order_by(JobEvent.seq.asc())
        ).all()
    )


def get_record_diff(
    db: Session,
    current_user: User,
    job_id: UUID,
    from_version: int,
    to_version: int,
) -> RecordDiffResponse:
    job = db.get(Job, job_id)
    if job is None:
        raise NotFoundError("Job not found")
    _ensure_job_read_access(db, current_user, job)

    r_from = db.scalar(
        select(JobRecord).where(JobRecord.job_id == job_id, JobRecord.version == from_version)
    )
    r_to = db.scalar(
        select(JobRecord).where(JobRecord.job_id == job_id, JobRecord.version == to_version)
    )
    if r_from is None or r_to is None:
        raise NotFoundError("Requested record version not found")

    fields = [
        "start_meter",
        "end_meter",
        "area_acres",
        "boundary_points",
        "gps_end",
        "evidence_ids",
        "notes",
        "flags",
        "derived",
    ]
    changes: dict[str, dict[str, Any]] = {}
    for fname in fields:
        v1 = getattr(r_from, fname)
        v2 = getattr(r_to, fname)
        s1 = str(v1) if isinstance(v1, Decimal) else v1
        s2 = str(v2) if isinstance(v2, Decimal) else v2
        if s1 != s2:
            changes[fname] = {"old": s1, "new": s2}
    return RecordDiffResponse(
        job_id=job_id,
        from_version=from_version,
        to_version=to_version,
        changes=changes,
    )


def get_evidence_pack(db: Session, current_user: User, job_id: UUID) -> dict[str, Any]:
    detail = get_job_fieldproof_detail(db, current_user, job_id)
    records = list(
        db.scalars(
            select(JobRecord).where(JobRecord.job_id == job_id).order_by(JobRecord.version.asc())
        ).all()
    )
    evidences = list(
        db.scalars(
            select(EvidenceFile)
            .where(EvidenceFile.job_id == job_id)
            .order_by(EvidenceFile.id.asc())
        ).all()
    )
    timeline = get_job_timeline(db, current_user, job_id)
    return {
        "job": detail.job,
        "records": [JobRecordOut.model_validate(r).model_dump(mode="json") for r in records],
        "evidence_files": [
            {
                "id": e.id,
                "category": e.category,
                "sha256": e.sha256,
                "size_bytes": e.size_bytes,
                "mime": e.mime,
                "url": e.storage_key,
                "duplicate_of_evidence_id": e.duplicate_of_evidence_id,
                "uploaded_at": e.uploaded_at.isoformat(),
            }
            for e in evidences
        ],
        "timeline": [
            {
                "seq": ev.seq,
                "event_type": ev.event_type,
                "actor_role": ev.actor_role,
                "at": ev.at.isoformat(),
                "client_at": ev.client_at.isoformat() if ev.client_at else None,
                "prev_hash": ev.prev_hash,
                "hash": ev.hash,
                "payload": ev.payload,
            }
            for ev in timeline
        ],
        "chain": detail.chain.model_dump(mode="json"),
        "calculation": detail.calc.model_dump(mode="json") if detail.calc else None,
        "invoice": detail.invoice.model_dump(mode="json") if detail.invoice else None,
    }


def _reissue_unpaid_invoice(
    db: Session,
    *,
    job: Job,
    booking: Booking,
    record: JobRecord,
    old_invoice: Invoice,
    actor: User,
    strategies: Strategies,
    reason: str,
) -> Invoice:
    calc = compute_billing_for_record(db, job=job, booking=booking, record=record)
    if calc is None:
        raise NotFoundError("Service not found for booking")

    old_invoice.status = "void"
    old_invoice.balance = Decimal("0.00")
    old_invoice.note = (old_invoice.note or "") + f" | Voided & replaced due to amendment: {reason}"

    new_inv = create_invoice_record(
        db,
        farmer_id=booking.farmer_id,
        source_type="job",
        source_id=job.id,
        lines=[(ln.description, ln.qty, ln.unit, ln.rate, ln.amount) for ln in calc.lines],
        note=NO_GST_NOTE,
        actor_id=actor.id,
        strategies=strategies,
    )
    new_inv.fieldproof_record_id = record.id
    new_inv.calc_breakdown = calc.calc_breakdown
    db.flush()
    old_invoice.replaced_by_invoice_id = new_inv.id

    append_job_event(
        db,
        job_id=job.id,
        event_type="invoice_replaced",
        actor_id=actor.id,
        actor_role=actor.role,
        record_id=record.id,
        payload={
            "old_invoice_id": str(old_invoice.id),
            "new_invoice_id": str(new_inv.id),
            "new_total": str(new_inv.total),
            "reason": reason,
        },
    )
    return new_inv


def amend_job_record(
    db: Session,
    *,
    job_id: UUID,
    payload: JobAmendRequest,
    actor: User,
    strategies: Strategies,
) -> JobRecord:
    job = db.get(Job, job_id)
    if job is None:
        raise NotFoundError("Job not found")
    _ensure_job_write_access(db, actor, job)
    booking = db.get(Booking, job.booking_id)
    if booking is None:
        raise NotFoundError("Booking not found")

    lock_job(db, job.id)

    if payload.client_record_id:
        existing = db.scalar(
            select(JobRecord).where(
                JobRecord.job_id == job.id,
                JobRecord.client_record_id == payload.client_record_id,
            )
        )
        if existing is not None:
            return existing

    prev_rec = db.scalar(
        select(JobRecord)
        .where(JobRecord.job_id == job.id)
        .order_by(JobRecord.version.desc())
        .limit(1)
    )
    if prev_rec is None:
        raise ValidationAppError("Job has no completion record yet to amend")

    if actor.role == UserRole.OPERATOR.value:
        settings = get_fp_settings(db)
        win_mins = int(settings.get("amend_window_minutes", 30))
        first_rec = db.scalar(
            select(JobRecord).where(JobRecord.job_id == job.id, JobRecord.version == 1)
        )
        ref_time = first_rec.recorded_at if first_rec else prev_rec.recorded_at
        if now_utc() - ensure_utc(ref_time) > timedelta(minutes=win_mins):
            raise ForbiddenError(
                f"Operators can only amend within {win_mins} minutes of initial completion"
            )

    # Check if an existing invoice has payments BEFORE creating new version
    active_inv = db.scalar(
        select(Invoice)
        .where(Invoice.source_type == "job", Invoice.source_id == job.id, Invoice.status != "void")
        .order_by(Invoice.created_at.desc())
        .limit(1)
    )
    if active_inv is not None:
        has_paid = (
            active_inv.paid > Decimal("0.00")
            or (
                db.scalar(
                    select(func.count(Payment.id)).where(
                        Payment.invoice_id == active_inv.id,
                        Payment.is_reversed.is_(False),
                    )
                )
                or 0
            )
            > 0
        )
        if has_paid:
            raise ConflictError(
                "Invoice already has payments; owner-only adjust-billing is required",
                code="INVOICE_HAS_PAYMENTS",
            )

    new_start = (
        payload.fields.start_meter
        if payload.fields.start_meter is not None
        else prev_rec.start_meter
    )
    new_end = (
        payload.fields.end_meter if payload.fields.end_meter is not None else prev_rec.end_meter
    )
    new_area = (
        payload.fields.area_acres if payload.fields.area_acres is not None else prev_rec.area_acres
    )
    if new_end < new_start:
        raise ValidationAppError("end_meter must be >= start_meter")

    new_ev_ids = (
        payload.fields.evidence_ids
        if payload.fields.evidence_ids is not None
        else list(prev_rec.evidence_ids or [])
    )
    new_rec = create_job_record(
        db,
        job=job,
        booking=booking,
        kind="amendment",
        actor=actor,
        start_meter=q2(new_start),
        end_meter=q2(new_end),
        area_acres=new_area.quantize(Decimal("0.0001")),
        boundary_points=(
            payload.fields.boundary_points
            if payload.fields.boundary_points is not None
            else prev_rec.boundary_points
        ),
        gps_start=prev_rec.gps_start,
        gps_end=(
            payload.fields.gps_end if payload.fields.gps_end is not None else prev_rec.gps_end
        ),
        evidence_ids=new_ev_ids,
        notes=payload.fields.notes if payload.fields.notes is not None else prev_rec.notes,
        reason=payload.reason,
        client_record_id=payload.client_record_id,
        client_recorded_at=payload.client_at,
        require_photos=False,
    )

    append_job_event(
        db,
        job_id=job.id,
        event_type="record_amended",
        actor_id=actor.id,
        actor_role=actor.role,
        record_id=new_rec.id,
        client_at=payload.client_at,
        payload={
            "version": new_rec.version,
            "supersedes_id": str(prev_rec.id),
            "reason": payload.reason,
            "record_hash": new_rec.hash,
        },
    )

    if active_inv is not None:
        # Verified job with unpaid invoice -> void & reissue linked to new record
        job.verified_area_acres = new_rec.area_acres
        _reissue_unpaid_invoice(
            db,
            job=job,
            booking=booking,
            record=new_rec,
            old_invoice=active_inv,
            actor=actor,
            strategies=strategies,
            reason=payload.reason,
        )
    elif job.status in {"needs_review", "disputed"}:
        job.status = "completed"

    write_audit(
        db,
        actor_id=actor.id,
        entity="job_record",
        entity_id=new_rec.id,
        action="amended",
        before={"record_id": prev_rec.id, "version": prev_rec.version},
        after={"record_id": new_rec.id, "version": new_rec.version},
        reason=payload.reason,
    )
    db.commit()
    db.refresh(new_rec)
    return new_rec


def review_record(
    db: Session,
    *,
    record_id: UUID,
    payload: RecordReviewRequest,
    actor: User,
    strategies: Strategies,
):
    from app.modules.jobs.service import _finalize_verification

    rec = db.get(JobRecord, record_id)
    if rec is None:
        raise NotFoundError("Job record not found")
    job = db.get(Job, rec.job_id)
    if job is None:
        raise NotFoundError("Job not found")
    booking = db.get(Booking, job.booking_id)
    if booking is None:
        raise NotFoundError("Booking not found")

    lock_job(db, job.id)
    head = db.scalar(
        select(JobRecord)
        .where(JobRecord.job_id == job.id)
        .order_by(JobRecord.version.desc())
        .limit(1)
    )
    base_rec = head or rec

    adj_area = (
        payload.adjusted.area_acres
        if payload.adjusted and payload.adjusted.area_acres is not None
        else base_rec.area_acres
    )
    adj_end = (
        payload.adjusted.end_meter
        if payload.adjusted and payload.adjusted.end_meter is not None
        else base_rec.end_meter
    )
    if adj_end < base_rec.start_meter:
        raise ValidationAppError("end_meter must be >= start_meter")

    review_rec = create_job_record(
        db,
        job=job,
        booking=booking,
        kind="staff_review",
        actor=actor,
        start_meter=base_rec.start_meter,
        end_meter=q2(adj_end),
        area_acres=adj_area.quantize(Decimal("0.0001")),
        boundary_points=base_rec.boundary_points,
        gps_start=base_rec.gps_start,
        gps_end=base_rec.gps_end,
        evidence_ids=list(base_rec.evidence_ids or []),
        notes=base_rec.notes,
        reason=f"staff_review:{payload.decision}: {payload.reason}",
        client_record_id=None,
        client_recorded_at=None,
        require_photos=False,
    )

    append_job_event(
        db,
        job_id=job.id,
        event_type="staff_reviewed",
        actor_id=actor.id,
        actor_role=actor.role,
        record_id=review_rec.id,
        payload={
            "decision": payload.decision,
            "reason": payload.reason,
            "reviewed_record_id": str(rec.id),
            "new_record_id": str(review_rec.id),
        },
    )

    if payload.decision == "reject":
        job.status = "completed"
        write_audit(
            db,
            actor_id=actor.id,
            entity="job",
            entity_id=job.id,
            action="review_rejected",
            after={"record_id": review_rec.id, "decision": "reject"},
            reason=payload.reason,
        )
        db.commit()
        db.refresh(job)
        from app.modules.jobs.schemas import JobOut, JobVerificationResponse

        return JobVerificationResponse(job=JobOut.model_validate(job))

    billable_h = Decimal(review_rec.derived.get("billable_hours", "0.00"))
    return _finalize_verification(
        db,
        job=job,
        booking=booking,
        actor=actor,
        strategies=strategies,
        verified_area_acres=review_rec.area_acres,
        billable_hours=billable_h,
        confirm_method="staff_on_behalf",
        reason=payload.reason,
        verified_record=review_rec,
    )


def adjust_billing(
    db: Session,
    *,
    job_id: UUID,
    payload: AdjustBillingRequest,
    actor: User,
    strategies: Strategies,
) -> Invoice:
    job = db.get(Job, job_id)
    if job is None:
        raise NotFoundError("Job not found")
    booking = db.get(Booking, job.booking_id)
    if booking is None:
        raise NotFoundError("Booking not found")

    lock_job(db, job.id)
    head_rec = db.get(JobRecord, job.current_record_id) if job.current_record_id else None
    if head_rec is None:
        raise ValidationAppError("Job has no FieldProof record")

    prev_inv = db.scalar(
        select(Invoice)
        .where(Invoice.source_type == "job", Invoice.source_id == job.id, Invoice.status != "void")
        .order_by(Invoice.created_at.desc())
        .limit(1)
    )
    if prev_inv is None:
        raise ValidationAppError("No active job invoice exists to adjust")

    calc = compute_billing_for_record(db, job=job, booking=booking, record=head_rec)
    if calc is None:
        raise NotFoundError("Service not found")

    diff = q2(calc.total - prev_inv.total)
    if diff == ZERO:
        raise ValidationAppError("Calculated amount matches current invoice; no adjustment needed")

    kind_label = "Debit adjustment" if diff > ZERO else "Credit adjustment"
    adj_inv = create_invoice_record(
        db,
        farmer_id=booking.farmer_id,
        source_type="adjustment",
        source_id=job.id,
        lines=[
            (
                f"{kind_label} vs {prev_inv.number}: {payload.reason}",
                Decimal("1.00"),
                "adjustment",
                diff,
                diff,
            )
        ],
        note=f"{NO_GST_NOTE} | {kind_label} for job {job.id}",
        actor_id=actor.id,
        strategies=strategies,
    )
    adj_inv.fieldproof_record_id = head_rec.id
    adj_inv.calc_breakdown = {
        **calc.calc_breakdown,
        "previous_invoice": prev_inv.number,
        "delta": str(diff),
    }

    append_job_event(
        db,
        job_id=job.id,
        event_type="invoice_replaced",
        actor_id=actor.id,
        actor_role=actor.role,
        record_id=head_rec.id,
        payload={
            "kind": "adjustment_invoice",
            "previous_invoice_id": str(prev_inv.id),
            "adjustment_invoice_id": str(adj_inv.id),
            "delta": str(diff),
            "reason": payload.reason,
        },
    )
    db.commit()
    db.refresh(adj_inv)
    return adj_inv


def list_review_queue(
    db: Session, *, limit: int = 50, offset: int = 0
) -> tuple[list[ReviewQueueItem], int]:
    stmt = (
        select(Job, Booking, Farmer, User, Service, Village)
        .join(Booking, Job.booking_id == Booking.id)
        .join(Farmer, Booking.farmer_id == Farmer.id)
        .join(User, Farmer.user_id == User.id)
        .join(Service, Booking.service_id == Service.id)
        .join(Field, Booking.field_id == Field.id)
        .join(Village, Field.village_id == Village.id)
        .where(Job.status.in_(["needs_review", "disputed"]))
    )
    total = db.scalar(select(func.count()).select_from(stmt.subquery())) or 0
    rows = db.execute(stmt.order_by(Job.updated_at.desc()).limit(limit).offset(offset)).all()

    items: list[ReviewQueueItem] = []
    for job, booking, _fr, fuser, svc, vil in rows:
        rec = db.get(JobRecord, job.current_record_id) if job.current_record_id else None
        items.append(
            ReviewQueueItem(
                job_id=job.id,
                booking_id=booking.id,
                status=job.status,
                record_id=rec.id if rec else None,
                record_version=rec.version if rec else None,
                farmer_name=fuser.name,
                service_name=svc.name,
                village_name=vil.name,
                flags=list(rec.flags or []) if rec else [],
                updated_at=job.updated_at,
            )
        )
    return items, total


def get_stats(db: Session) -> FieldProofStatsOut:
    job_ids = list(db.scalars(select(JobEvent.job_id).distinct()).all())
    valid_count = 0
    for jid in job_ids:
        if verify_job_chain(db, jid).valid:
            valid_count += 1

    flagged_by_code: dict[str, int] = {}
    for rec in db.scalars(select(JobRecord)).all():
        for fl in rec.flags or []:
            code = str(fl.get("code", "UNKNOWN"))
            flagged_by_code[code] = flagged_by_code.get(code, 0) + 1

    review_size = (
        db.scalar(select(func.count(Job.id)).where(Job.status.in_(["needs_review", "disputed"])))
        or 0
    )
    seven_days_ago = now_utc() - timedelta(days=7)
    verified_7d = (
        db.scalar(
            select(func.count(Job.id)).where(
                Job.status == "verified",
                Job.farmer_confirmed_at >= seven_days_ago,
            )
        )
        or 0
    )
    return FieldProofStatsOut(
        chains_checked=len(job_ids),
        chains_valid=valid_count,
        flagged_by_code=flagged_by_code,
        review_queue_size=int(review_size),
        jobs_verified_7d=int(verified_7d),
    )


def get_anchor(db: Session, target_date: date) -> FieldProofAnchor:
    anchor = db.get(FieldProofAnchor, target_date)
    if anchor is None:
        raise NotFoundError(f"No anchor computed for {target_date}")
    return anchor


def compute_anchor(
    db: Session, target_date: date, actor: User, strategies: Strategies
) -> FieldProofAnchor:
    existing = db.get(FieldProofAnchor, target_date)
    if existing is not None:
        return existing

    day_start, day_end = business_day_bounds_utc(target_date)
    changed_job_ids = sorted(
        {
            str(jid)
            for jid in db.scalars(
                select(JobEvent.job_id)
                .where(JobEvent.at >= day_start, JobEvent.at < day_end)
                .distinct()
            ).all()
        }
    )

    leaves: list[dict[str, Any]] = []
    leaf_hashes: list[str] = []
    for jid_str in changed_job_ids:
        jid = UUID(jid_str)
        last_ev = db.scalar(
            select(JobEvent)
            .where(JobEvent.job_id == jid, JobEvent.at < day_end)
            .order_by(JobEvent.seq.desc())
            .limit(1)
        )
        if last_ev is None:
            continue
        leaves.append({"job_id": jid_str, "seq": last_ev.seq, "head_hash": last_ev.hash})
        leaf_hashes.append(last_ev.hash)

    tree = build_tree(leaf_hashes)
    now = now_utc()
    anchor = FieldProofAnchor(
        date=target_date,
        merkle_root=tree.root,
        leaf_count=len(leaves),
        leaves=leaves,
        computed_at=now,
        notified_at=now,
    )
    db.add(anchor)
    db.flush()

    owners = list(
        db.scalars(
            select(User).where(User.role == UserRole.OWNER.value, User.is_active.is_(True))
        ).all()
    )
    for owner in owners:
        strategies.notifications.send(
            db,
            channel="in_app",
            template_key="fieldproof_daily_anchor",
            body=f"FieldProof Merkle root for {target_date}: {tree.root} ({len(leaves)} jobs)",
            language="en",
            user_id=owner.id,
            related_type="fieldproof_anchor",
        )

    write_audit(
        db,
        actor_id=actor.id,
        entity="fieldproof_anchor",
        entity_id=target_date.isoformat(),
        action="computed",
        after={"merkle_root": tree.root, "leaf_count": len(leaves)},
    )
    db.commit()
    db.refresh(anchor)
    return anchor


def get_job_merkle_proof(db: Session, job_id: UUID) -> AnchorProofResponse:
    if db.get(Job, job_id) is None:
        raise NotFoundError("Job not found")
    anchors = list(
        db.scalars(select(FieldProofAnchor).order_by(FieldProofAnchor.date.desc())).all()
    )
    jid_str = str(job_id)
    for anc in anchors:
        leaves = anc.leaves or []
        idx = next((i for i, lf in enumerate(leaves) if lf.get("job_id") == jid_str), None)
        if idx is not None:
            hashes = [str(lf["head_hash"]) for lf in leaves]
            tree = build_tree(hashes)
            proof_steps = tree.proof(idx)
            valid = verify_proof(hashes[idx], proof_steps, anc.merkle_root)
            return AnchorProofResponse(
                date=anc.date,
                job_id=job_id,
                leaf_hash=hashes[idx],
                merkle_root=anc.merkle_root,
                proof=[[h, side] for h, side in proof_steps],
                valid=valid,
            )
    raise NotFoundError("Job does not appear in any computed FieldProof anchor")


def verify_anchor(db: Session, target_date: date) -> AnchorVerifyResponse:
    anc = get_anchor(db, target_date)
    leaves = anc.leaves or []
    _, day_end = business_day_bounds_utc(target_date)
    recomputed_hashes: list[str] = []
    for lf in leaves:
        jid = UUID(str(lf["job_id"]))
        ev = db.scalar(
            select(JobEvent)
            .where(JobEvent.job_id == jid, JobEvent.at < day_end)
            .order_by(JobEvent.seq.desc())
            .limit(1)
        )
        recomputed_hashes.append(ev.hash if ev is not None else GENESIS_HASH)

    recomputed_root = build_tree(recomputed_hashes).root
    return AnchorVerifyResponse(
        date=anc.date,
        stored_root=anc.merkle_root,
        recomputed_root=recomputed_root,
        valid=recomputed_root == anc.merkle_root,
        leaf_count=len(leaves),
    )


def demo_tamper_throwaway_job(db: Session, actor: User, strategies: Strategies) -> dict[str, Any]:
    """Dev-only endpoint (DEMO_TOOLS=true): create throwaway job with 4 events & tamper seq 2."""
    if not get_settings().demo_tools:
        raise ForbiddenError("Demo tools are disabled", code="DEMO_TOOLS_DISABLED")

    farmer = db.scalar(select(Farmer).limit(1))
    field = (
        db.scalar(select(Field).where(Field.farmer_id == farmer.id).limit(1)) if farmer else None
    )
    svc = db.scalar(
        select(Service).where(Service.active.is_(True), Service.code != "small_tools").limit(1)
    )
    machine = db.scalar(select(Machine).limit(1))
    if farmer is None or field is None or svc is None:
        raise ValidationAppError("Seed data required before running demo tamper")

    from app.core.time_utils import today_business

    booking = Booking(
        farmer_id=farmer.id,
        field_id=field.id,
        service_id=svc.id,
        group_id=farmer.group_id,
        source="demo_tamper",
        requested_date=today_business(),
        area_acres=field.area_acres,
        est_duration_minutes=60,
        status="in_progress",
        notes="Throwaway FieldProof tamper demo booking",
        created_by=actor.id,
    )
    db.add(booking)
    db.flush()

    job = Job(
        booking_id=booking.id,
        primary_machine_id=machine.id if machine else None,
        status="started",
        start_meter=Decimal("500.00"),
        started_at=now_utc(),
    )
    db.add(job)
    db.flush()

    append_job_event(
        db,
        job_id=job.id,
        event_type="job_started",
        actor_id=actor.id,
        actor_role=actor.role,
        payload={"start_meter": "500.00", "demo": True},
    )
    ev2 = append_job_event(
        db,
        job_id=job.id,
        event_type="evidence_added",
        actor_id=actor.id,
        actor_role=actor.role,
        payload={"category": "field_after", "sha256": "deadbeef" * 8},
    )
    append_job_event(
        db,
        job_id=job.id,
        event_type="record_submitted",
        actor_id=actor.id,
        actor_role=actor.role,
        payload={"end_meter": "503.00", "area_acres": "3.0"},
    )
    append_job_event(
        db,
        job_id=job.id,
        event_type="farmer_confirmed",
        actor_id=actor.id,
        actor_role=actor.role,
        payload={"accept": True},
    )

    # Temporarily bypass immutability trigger inside this single transaction on this throwaway row
    db.execute(text("ALTER TABLE job_events DISABLE TRIGGER trg_job_events_immutable"))
    try:
        db.execute(
            text("UPDATE job_events SET payload = :p WHERE id = :id"),
            {"p": '{"category":"field_after","tampered":true}', "id": ev2.id},
        )
    finally:
        db.execute(text("ALTER TABLE job_events ENABLE TRIGGER trg_job_events_immutable"))

    db.commit()
    return {"job_id": str(job.id), "tampered_seq": 2, "broken_at_seq": 2}
