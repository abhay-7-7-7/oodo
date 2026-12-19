"""Seed ~10 realistic FieldProof completed/verified/flagged jobs with Pillow placeholder photos.

Usage:
    python -m scripts.seed_fieldproof_demo
"""

from __future__ import annotations

import io
from datetime import timedelta
from decimal import Decimal

import app.models  # noqa: F401
from app.core.database import SessionLocal
from app.core.strategies import build_default_strategies
from app.core.time_utils import today_business
from app.modules.auth.models import User, UserRole
from app.modules.bookings.schemas import BookingCreate, BookingScheduleRequest
from app.modules.bookings.service import create_booking_internal, schedule_booking
from app.modules.fieldproof.schemas import (
    AmendFieldsIn,
    JobAmendRequest,
)
from app.modules.fieldproof.service import (
    amend_job_record,
    compute_anchor,
    upload_evidence,
)
from app.modules.fleet.models import Machine, Operator
from app.modules.jobs.models import Job
from app.modules.jobs.schemas import (
    JobCompleteRequest,
    JobConfirmRequest,
    JobDowntimeCreate,
    JobStartRequest,
)
from app.modules.jobs.service import add_downtime, complete_job, confirm_job, start_job
from app.modules.master.models import Farmer, Field, Service
from PIL import Image, ImageDraw
from sqlalchemy import select
from sqlalchemy.orm import Session


def make_placeholder_jpeg(label: str, *, color: tuple[int, int, int] = (72, 128, 88)) -> bytes:
    """Generate a lightweight labelled JPEG placeholder using Pillow."""
    img = Image.new("RGB", (320, 200), color=color)
    draw = ImageDraw.Draw(img)
    draw.rectangle([12, 12, 308, 188], outline=(245, 240, 225), width=3)
    draw.text((24, 84), f"Dharti FieldProof\n{label}", fill=(250, 248, 240))
    buf = io.BytesIO()
    img.save(buf, format="JPEG", quality=80)
    return buf.getvalue()


def seed_fieldproof_demo(db: Session) -> dict[str, int]:
    """Create ~10 FieldProof scenarios idempotently if no FieldProof records exist yet."""
    from app.modules.fieldproof.models import JobRecord

    existing = db.query(JobRecord).count()
    if existing > 0:
        return {"created_jobs": 0, "skipped_existing": existing}

    strategies = build_default_strategies()
    owner = db.scalar(select(User).where(User.role == UserRole.OWNER.value).limit(1))
    farmers = list(db.scalars(select(Farmer).order_by(Farmer.created_at.asc()).limit(10)).all())
    services = {s.code: s for s in db.scalars(select(Service)).all()}
    machines_by_type: dict[str, list[Machine]] = {}
    for m in db.scalars(
        select(Machine).where(Machine.status == "available").order_by(Machine.code.asc())
    ).all():
        machines_by_type.setdefault(m.type, []).append(m)
    operators = list(
        db.scalars(select(Operator).where(Operator.is_active.is_(True)).limit(8)).all()
    )

    if owner is None or not farmers or not operators:
        return {"created_jobs": 0, "skipped_existing": 0}

    fields_by_farmer = {}
    for f in db.scalars(select(Field)).all():
        fields_by_farmer.setdefault(f.farmer_id, f)

    base_day = today_business() - timedelta(days=2)
    dup_photo_bytes = make_placeholder_jpeg("SHARED_DUPLICATE_PHOTO", color=(180, 90, 60))
    created = 0

    def _create_and_start(
        idx: int,
        svc_code: str,
        start_meter: Decimal,
        day_offset: int,
        hour: int,
        gps_start: dict | None = None,
    ) -> tuple[Job, Farmer, Field, User]:
        fr = farmers[idx % len(farmers)]
        fl = fields_by_farmer[fr.id]
        svc = services[svc_code]
        op = operators[idx % len(operators)]
        b = create_booking_internal(
            db,
            BookingCreate(
                farmer_id=fr.id,
                field_id=fl.id,
                service_id=svc.id,
                group_id=fr.group_id,
                source="fieldproof_seed",
                requested_date=base_day + timedelta(days=day_offset),
                notes=f"FieldProof demo scenario #{idx + 1}",
            ),
            actor=owner,
            strategies=strategies,
            commit=False,
        )
        m_ids = [
            machines_by_type[req.machine_type][idx % len(machines_by_type[req.machine_type])].id
            for req in svc.requirements
        ]
        slot_start = f"{(base_day + timedelta(days=day_offset)).isoformat()}T{hour:02d}:00:00+05:30"
        from datetime import datetime

        sched = schedule_booking(
            db,
            b.id,
            BookingScheduleRequest(
                start=datetime.fromisoformat(slot_start),
                machine_ids=m_ids,
                operator_id=op.id if svc.needs_operator else None,
            ),
            owner,
            strategies,
        )
        job = db.get(Job, sched.job_id)
        assert job is not None
        start_job(db, job.id, JobStartRequest(start_meter=start_meter, gps=gps_start), owner)
        fuser = db.get(User, fr.user_id)
        assert fuser is not None
        return job, fr, fl, fuser

    scenarios = [
        ("clean_verified", "tractor_rotavator", Decimal("100.00"), 0, 8),
        ("stuck_downtime", "tractor_rotavator", Decimal("102.00"), 0, 13),
        ("seed_drill_acres", "seed_drill", Decimal("200.00"), 1, 8),
        ("gps_boundary", "tractor_rotavator", Decimal("300.00"), 1, 12),
        ("meter_gap", "tractor_rotavator", Decimal("115.00"), 2, 8),
        ("photo_duplicate_orig", "seed_drill", Decimal("210.00"), 2, 11),
        ("photo_duplicate_review", "seed_drill", Decimal("215.00"), 2, 15),
        ("amended_stale", "tractor_rotavator", Decimal("400.00"), 3, 8),
        ("disputed_job", "combine_harvester", Decimal("500.00"), 3, 12),
    ]

    for idx, (tag, svc_code, sm, doff, hr) in enumerate(scenarios):
        try:
            job, _fr, fl, fuser = _create_and_start(
                idx,
                svc_code,
                sm,
                doff,
                hr,
                gps_start={"lat": 22.85, "lng": 75.55, "accuracy_m": 8.0},
            )
        except Exception:
            db.rollback()
            continue

        if tag == "stuck_downtime":
            add_downtime(
                db,
                job.id,
                JobDowntimeCreate(minutes=30, reason="stuck", note="Wet mud patch", billable=False),
                owner,
            )

        photo_bytes = (
            dup_photo_bytes
            if "photo_duplicate" in tag
            else make_placeholder_jpeg(f"{tag} #{idx + 1}")
        )
        ev_field = upload_evidence(
            db,
            job_id=job.id,
            category="field_after",
            filename=f"{tag}.jpg",
            mime="image/jpeg",
            content=photo_bytes,
            actor=owner,
            strategies=strategies,
            gps_lat=Decimal("22.8518"),
            gps_lng=Decimal("75.5424"),
            gps_accuracy_m=Decimal("10.0"),
        )
        ev_ids = [ev_field.id]
        if tag == "clean_verified":
            ev_ms = upload_evidence(
                db,
                job_id=job.id,
                category="meter_start",
                filename=f"{tag}_ms.jpg",
                mime="image/jpeg",
                content=make_placeholder_jpeg(f"{tag} meter"),
                actor=owner,
                strategies=strategies,
            )
            ev_ids.append(ev_ms.id)

        boundary = (
            [
                {"lat": 22.8500, "lng": 75.5400},
                {"lat": 22.8500, "lng": 75.5415},
                {"lat": 22.8512, "lng": 75.5415},
                {"lat": 22.8512, "lng": 75.5400},
            ]
            if tag == "gps_boundary"
            else None
        )

        complete_job(
            db,
            job.id,
            JobCompleteRequest(
                end_meter=sm + Decimal("2.50"),
                area_done_acres=fl.area_acres,
                gps_end={"lat": 22.8518, "lng": 75.5424, "accuracy_m": 10.0},
                boundary_points=boundary,
                evidence_ids=ev_ids,
                client_record_id=f"seed-{tag}-{idx}",
            ),
            owner,
            strategies,
        )

        if tag in {"clean_verified", "stuck_downtime", "seed_drill_acres"}:
            confirm_job(
                db,
                job.id,
                JobConfirmRequest(accept=True, farmer_note="Confirmed"),
                owner,
                strategies,
            )
        elif tag == "photo_duplicate_review":
            # Farmer accepts, critical duplicate flag sends to needs_review queue
            confirm_job(db, job.id, JobConfirmRequest(accept=True), owner, strategies)
        elif tag == "amended_stale":
            confirm_job(db, job.id, JobConfirmRequest(accept=True), fuser, strategies)
            # Operator/staff amends -> v2 (if unpaid invoice exists, reissued; confirmation marks stale on v2 vs v1 event)
            # Wait: create an amend on an unverified job or test both — let's amend before final verify if needed:
            # Since amended_stale had no critical flags it verified & issued unpaid invoice, amend reissues invoice!
            amend_job_record(
                db,
                job_id=job.id,
                payload=JobAmendRequest(
                    fields=AmendFieldsIn(end_meter=sm + Decimal("2.80")),
                    reason="Corrected end meter reading from operator logbook",
                ),
                actor=owner,
                strategies=strategies,
            )
        elif tag == "disputed_job":
            confirm_job(
                db,
                job.id,
                JobConfirmRequest(accept=False, farmer_note="Edge strip missed"),
                fuser,
                strategies,
            )

        created += 1

    compute_anchor(db, today_business(), owner, strategies)
    db.commit()
    return {"created_jobs": created, "skipped_existing": 0}


def main() -> None:
    with SessionLocal() as db:
        summary = seed_fieldproof_demo(db)
    print(f"FieldProof demo seed complete: {summary}")


if __name__ == "__main__":
    main()
