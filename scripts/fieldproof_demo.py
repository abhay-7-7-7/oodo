"""End-to-end FieldProof story demo against PostgreSQL.

Story:
  1. Rotavator H_start = 1250.0 -> H_end = 1254.4 (4.4h)
  2. Unbillable stuck downtime = 30 min (0.5h) -> net 3.9h * Rs 1,000 = Rs 3,900.00
  3. Upload evidence, submit completion, inspect flags
  4. Amend record with mandatory reason & show field-level diff
  5. Farmer confirms bound to head record_hash -> GST-free invoice with calc_breakdown
  6. verify-chain -> valid; compute daily Merkle anchor & job inclusion proof
  7. Call dev tamper tool -> verify-chain visibly fails at seq 2

Usage:
    python -m scripts.fieldproof_demo
"""

from __future__ import annotations

import uuid
from datetime import timedelta
from decimal import Decimal

import app.models  # noqa: F401
from app.core.database import SessionLocal
from app.core.strategies import build_default_strategies
from app.core.time_utils import today_business
from app.modules.auth.models import User, UserRole
from app.modules.bookings.schemas import BookingCreate, BookingScheduleRequest
from app.modules.bookings.service import create_booking_internal, schedule_booking
from app.modules.fieldproof.schemas import AmendFieldsIn, JobAmendRequest
from app.modules.fieldproof.service import (
    amend_job_record,
    compute_anchor,
    demo_tamper_throwaway_job,
    get_job_fieldproof_detail,
    get_job_merkle_proof,
    get_record_diff,
    upload_evidence,
    verify_job_chain,
)
from app.modules.fleet.models import Machine, Operator
from app.modules.jobs.schemas import (
    JobCompleteRequest,
    JobConfirmRequest,
    JobDowntimeCreate,
    JobStartRequest,
)
from app.modules.jobs.service import add_downtime, complete_job, confirm_job, start_job
from app.modules.master.models import Farmer, Field, Service
from sqlalchemy import select

from scripts.seed_fieldproof_demo import make_placeholder_jpeg


def main() -> None:
    strategies = build_default_strategies()
    with SessionLocal() as db:
        owner = db.scalar(select(User).where(User.role == UserRole.OWNER.value).limit(1))
        farmer = db.scalar(select(Farmer).limit(1))
        field = (
            db.scalar(select(Field).where(Field.farmer_id == farmer.id).limit(1))
            if farmer
            else None
        )
        svc = db.scalar(select(Service).where(Service.code == "tractor_rotavator"))
        tractor = db.scalar(
            select(Machine).where(Machine.type == "tractor", Machine.status == "available")
        )
        rot = db.scalar(
            select(Machine).where(Machine.type == "rotavator", Machine.status == "available")
        )
        op = db.scalar(select(Operator).where(Operator.is_active.is_(True)))
        if not all([owner, farmer, field, svc, tractor, rot, op]):
            raise RuntimeError("Run `python -m scripts.seed --demo` first.")

        assert owner and farmer and field and svc and tractor and rot and op
        farmer_user = db.get(User, farmer.user_id)
        assert farmer_user is not None

        from datetime import datetime

        req_day = today_business() + timedelta(days=5)
        b = create_booking_internal(
            db,
            BookingCreate(
                farmer_id=farmer.id,
                field_id=field.id,
                service_id=svc.id,
                group_id=None,
                source="fieldproof_demo",
                requested_date=req_day,
            ),
            actor=owner,
            strategies=strategies,
        )
        sched = schedule_booking(
            db,
            b.id,
            BookingScheduleRequest(
                start=datetime.fromisoformat(f"{req_day.isoformat()}T09:00:00+05:30"),
                machine_ids=[tractor.id, rot.id],
                operator_id=op.id,
            ),
            owner,
            strategies,
        )
        job_id = sched.job_id
        print(f"[1] Started job {job_id} with start_meter=1250.0")
        start_job(db, job_id, JobStartRequest(start_meter=Decimal("1250.0")), owner)
        add_downtime(
            db,
            job_id,
            JobDowntimeCreate(
                minutes=30, reason="stuck", note="Wet bund stuck 30 min", billable=False
            ),
            owner,
        )

        ev = upload_evidence(
            db,
            job_id=job_id,
            category="field_after",
            filename="rotavator_after.jpg",
            mime="image/jpeg",
            content=make_placeholder_jpeg(f"Demo {uuid.uuid4().hex[:6]}"),
            actor=owner,
            strategies=strategies,
            gps_lat=Decimal("22.8518"),
            gps_lng=Decimal("75.5424"),
            gps_accuracy_m=Decimal("8.0"),
        )
        done = complete_job(
            db,
            job_id,
            JobCompleteRequest(
                end_meter=Decimal("1254.2"),
                area_done_acres=field.area_acres,
                gps_end={"lat": 22.8518, "lng": 75.5424, "accuracy_m": 8.0},
                evidence_ids=[ev.id],
                client_record_id=f"fp-demo-{uuid.uuid4().hex[:8]}",
            ),
            owner,
            strategies,
        )
        print(f"[2] Completed v1: flags={[f['code'] for f in (done.flags or [])]}")

        v2 = amend_job_record(
            db,
            job_id=job_id,
            payload=JobAmendRequest(
                fields=AmendFieldsIn(end_meter=Decimal("1254.4")),
                reason="Operator misread tenths digit on mechanical hour meter",
            ),
            actor=owner,
            strategies=strategies,
        )
        diff = get_record_diff(db, owner, job_id, 1, 2)
        print(f"[3] Amended to v{v2.version} (hash={v2.hash[:12]}...), diff={diff.changes}")

        ver = confirm_job(
            db,
            job_id,
            JobConfirmRequest(accept=True, farmer_note="Work verified", record_hash=v2.hash),
            farmer_user,
            strategies,
        )
        detail = get_job_fieldproof_detail(db, owner, job_id)
        print(
            f"[4] Confirmed & billed -> Invoice {ver.invoice_number}: "
            f"total=Rs {detail.invoice.total if detail.invoice else 'N/A'}, "
            f"formula={detail.calc.lines[0].formula if detail.calc else 'N/A'}"
        )

        chain = verify_job_chain(db, job_id)
        print(
            f"[5] Chain verification: valid={chain.valid}, length={chain.length}, head={chain.head_hash[:12]}..."
        )

        anc = compute_anchor(db, today_business(), owner, strategies)
        proof = get_job_merkle_proof(db, job_id)
        print(
            f"[6] Merkle anchor {anc.date}: root={anc.merkle_root[:12]}..., proof_valid={proof.valid}"
        )

        try:
            tamper_res = demo_tamper_throwaway_job(db, owner, strategies)
            t_verify = verify_job_chain(db, uuid.UUID(tamper_res["job_id"]))
            print(
                f"[7] Tamper test job {tamper_res['job_id']}: "
                f"valid={t_verify.valid}, broken_at_seq={t_verify.broken_at_seq}"
            )
        except Exception as exc:
            print(f"[7] Tamper demo skipped (set DEMO_TOOLS=true): {exc}")


if __name__ == "__main__":
    main()
