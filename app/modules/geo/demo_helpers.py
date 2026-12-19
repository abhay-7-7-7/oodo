"""Owner-only DEMO_TOOLS=true helpers running strictly through real domain services."""

from __future__ import annotations

import io
from datetime import datetime, time, timedelta
from decimal import Decimal
from typing import Any, Literal
from uuid import UUID

from PIL import Image, ImageDraw
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.exceptions import (
    ConflictError,
    ForbiddenError,
    NotFoundError,
    ValidationAppError,
)
from app.core.strategies import Strategies
from app.core.time_utils import get_business_tz, today_business
from app.modules.auth.models import User
from app.modules.bookings.models import Booking
from app.modules.bookings.schemas import BookingScheduleRequest
from app.modules.bookings.service import schedule_booking
from app.modules.fieldproof.models import EvidenceFile
from app.modules.fieldproof.service import upload_evidence
from app.modules.jobs.models import Job
from app.modules.jobs.schemas import JobCompleteRequest, JobConfirmRequest, JobStartRequest
from app.modules.jobs.service import complete_job, confirm_job, start_job
from app.modules.master.models import Farmer, Field, Village


class FastForwardJobRequest(BaseModel):
    booking_id: UUID
    outcome: Literal["clean", "critical_flag", "disputed"] = "clean"


class FastForwardJobResponse(BaseModel):
    booking_id: UUID
    job_id: UUID
    outcome: str
    job_status: str
    invoice_id: UUID | None = None
    invoice_number: str | None = None
    steps_performed: list[str]
    flags: list[dict[str, Any]]


class ResetShowcaseRequest(BaseModel):
    confirm: str


def _make_demo_jpeg(label: str, color: tuple[int, int, int] = (72, 128, 88)) -> bytes:
    img = Image.new("RGB", (320, 200), color=color)
    draw = ImageDraw.Draw(img)
    draw.rectangle([12, 12, 308, 188], outline=(245, 240, 225), width=3)
    draw.text((24, 84), f"Dharti FastForward\n{label}", fill=(250, 248, 240))
    buf = io.BytesIO()
    img.save(buf, format="JPEG", quality=80)
    return buf.getvalue()


def _ensure_demo_enabled() -> None:
    if not get_settings().demo_tools:
        raise ForbiddenError("Demo tools disabled (set DEMO_TOOLS=true)")


def fast_forward_job(
    db: Session,
    payload: FastForwardJobRequest,
    actor: User,
    strategies: Strategies,
) -> FastForwardJobResponse:
    """Drive a booking through real schedule -> start -> evidence -> complete -> confirm services."""
    _ensure_demo_enabled()
    booking = db.get(Booking, payload.booking_id)
    if booking is None:
        raise NotFoundError("Booking not found")

    field = db.get(Field, booking.field_id)
    village = db.get(Village, field.village_id) if field else None
    farmer = db.get(Farmer, booking.farmer_id)
    farmer_user = db.get(User, farmer.user_id) if farmer else None
    if field is None or village is None or farmer is None or farmer_user is None:
        raise NotFoundError("Booking entities incomplete")

    steps: list[str] = []

    if booking.status == "requested":
        # Find earliest feasible slot on or after requested_date
        base_date = max(booking.requested_date, today_business())
        scheduled_ok = False
        last_err: Exception | None = None
        for d_off in range(0, 4):
            cand_day = base_date + timedelta(days=d_off)
            for hr in (8, 10, 12, 14, 16):
                slot = datetime.combine(cand_day, time(hr, 0), tzinfo=get_business_tz())
                try:
                    schedule_booking(
                        db,
                        booking.id,
                        BookingScheduleRequest(start=slot),
                        actor,
                        strategies,
                    )
                    steps.append(f"scheduled:{slot.isoformat()}")
                    scheduled_ok = True
                    break
                except ConflictError as exc:
                    last_err = exc
                    continue
            if scheduled_ok:
                break
        if not scheduled_ok:
            raise last_err or ConflictError("No feasible slot found to fast-forward booking")

    db.refresh(booking)
    job = db.scalar(select(Job).where(Job.booking_id == booking.id))
    if job is None:
        raise ConflictError("Booking has no job to fast-forward", code="INVALID_STATE_TRANSITION")

    lat = float(field.lat if field.lat is not None else village.lat)
    lng = float(field.lng if field.lng is not None else village.lng)
    gps = {"lat": lat, "lng": lng, "accuracy_m": 10.0}

    if job.status == "assigned":
        start_job(
            db,
            job.id,
            JobStartRequest(start_meter=Decimal("500.00"), gps=gps),
            actor,
            strategies=strategies,
        )
        steps.append("started")
        db.refresh(job)

    if job.status == "started":
        photo_bytes: bytes | None = None
        if payload.outcome == "critical_flag":
            existing_ev = db.scalar(
                select(EvidenceFile).where(EvidenceFile.job_id != job.id).limit(1)
            )
            if existing_ev is not None:
                from pathlib import Path

                p = Path(get_settings().media_root) / existing_ev.storage_key
                if p.exists():
                    photo_bytes = p.read_bytes()
        if photo_bytes is None:
            photo_bytes = _make_demo_jpeg(f"{payload.outcome}-{str(job.id)[:6]}")
            used_duplicate_photo = False
        else:
            used_duplicate_photo = True

        ev = upload_evidence(
            db,
            job_id=job.id,
            category="field_after",
            filename=f"ff-{payload.outcome}.jpg",
            mime="image/jpeg",
            content=photo_bytes,
            actor=actor,
            strategies=strategies,
            gps_lat=Decimal(str(lat)),
            gps_lng=Decimal(str(lng)),
            gps_accuracy_m=Decimal("10.0"),
        )
        steps.append(f"evidence_uploaded:{ev.id}")

        boundary = (
            [
                {"lat": lat, "lng": lng},
                {"lat": lat, "lng": lng + 0.0014},
                {"lat": lat + 0.0011, "lng": lng + 0.0014},
                {"lat": lat + 0.0011, "lng": lng},
            ]
            if payload.outcome == "clean"
            else (
                [
                    {"lat": lat, "lng": lng},
                    {"lat": lat, "lng": lng + 0.00015},
                    {"lat": lat + 0.00015, "lng": lng + 0.00015},
                    {"lat": lat + 0.00015, "lng": lng},
                ]
                if payload.outcome == "critical_flag" and not used_duplicate_photo
                else None
            )
        )
        start_m = job.start_meter or Decimal("500.00")
        end_m = start_m + Decimal("2.40")
        complete_job(
            db,
            job.id,
            JobCompleteRequest(
                end_meter=end_m,
                area_done_acres=booking.area_acres,
                gps_end=gps,
                boundary_points=boundary,
                evidence_ids=[ev.id],
                client_record_id=f"ff-{job.id}-{payload.outcome}",
                notes=f"Fast-forward demo ({payload.outcome})",
            ),
            actor,
            strategies,
        )
        steps.append("completed")
        db.refresh(job)

    invoice_id: UUID | None = None
    invoice_number: str | None = None
    if job.status == "completed":
        if payload.outcome == "disputed":
            ver = confirm_job(
                db,
                job.id,
                JobConfirmRequest(
                    accept=False, farmer_note="Fast-forward demo dispute: edge strip missed"
                ),
                farmer_user,
                strategies,
            )
            steps.append("farmer_disputed")
        else:
            # Ensure critical_flag actually produces a critical flag if no duplicate photo existed
            ver = confirm_job(
                db,
                job.id,
                JobConfirmRequest(accept=True, farmer_note="Confirmed via fast-forward demo"),
                farmer_user,
                strategies,
            )
            steps.append("farmer_confirmed")
        invoice_id = ver.invoice_id
        invoice_number = ver.invoice_number
        if ver.invoice_id is not None:
            steps.append(f"invoice_issued:{ver.invoice_number}")

    db.refresh(job)
    from app.modules.fieldproof.models import JobRecord

    rec = db.get(JobRecord, job.current_record_id) if job.current_record_id else None
    flags = list(rec.flags or []) if rec is not None else []

    return FastForwardJobResponse(
        booking_id=booking.id,
        job_id=job.id,
        outcome=payload.outcome,
        job_status=job.status,
        invoice_id=invoice_id,
        invoice_number=invoice_number,
        steps_performed=steps,
        flags=flags,
    )


def reset_showcase(db: Session, payload: ResetShowcaseRequest) -> dict[str, Any]:
    _ensure_demo_enabled()
    if payload.confirm != "RESET":
        raise ValidationAppError("Confirmation phrase must be exact 'RESET'")

    from scripts.demo_facts import collect_demo_facts
    from scripts.seed_showcase import seed_showcase_db
    from sqlalchemy import text

    from app.core.database import Base

    bind = db.get_bind()
    db.close()

    settings = get_settings()
    if settings.environment.strip().lower() not in {"development", "dev", "test", "local"}:
        raise ForbiddenError("Showcase reset is disabled outside development/test environments")

    tables = [t.name for t in reversed(Base.metadata.sorted_tables) if t.name != "alembic_version"]
    with bind.begin() as conn:
        quoted = ", ".join(f'"{t}"' for t in tables)
        conn.execute(text(f"TRUNCATE TABLE {quoted} RESTART IDENTITY CASCADE"))
        conn.execute(text("ALTER SEQUENCE invoice_number_seq RESTART WITH 1"))

    with db.__class__(bind=bind) as fresh:
        seed_showcase_db(fresh)
        return collect_demo_facts(fresh)
