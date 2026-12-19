"""PostgreSQL integration tests for FieldProof evidence, chains, review, billing, and anchors."""

from __future__ import annotations

import hashlib
from datetime import timedelta
from unittest.mock import patch
from uuid import UUID

import pytest
from app.core.security import create_access_token
from app.core.time_utils import today_business
from app.modules.auth.models import User, UserRole
from app.modules.fieldproof.models import JobRecord
from app.modules.master.models import Farmer
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError

from tests.conftest import auth_header


def _book_and_start_job(
    client, env, *, service_key="rotavator", day_offset=1, start_meter="1250.00"
):
    owner_hdr = auth_header(env["tokens"]["owner"])
    op_hdr = auth_header(env["tokens"]["operator"])
    svc = env["services"][service_key]
    req_date = env["req_date"] + timedelta(days=day_offset)

    b = client.post(
        "/api/v1/bookings",
        headers=owner_hdr,
        json={
            "farmer_id": str(env["farmer"].id),
            "field_id": str(env["field"].id),
            "service_id": str(svc.id),
            "requested_date": req_date.isoformat(),
        },
    )
    assert b.status_code == 201
    bid = b.json()["id"]

    s = client.post(
        f"/api/v1/bookings/{bid}/schedule",
        headers=owner_hdr,
        json={"start": f"{req_date.isoformat()}T09:00:00+05:30"},
    )
    assert s.status_code == 200
    job_id = s.json()["job_id"]

    st = client.post(
        f"/api/v1/jobs/{job_id}/start",
        headers=op_hdr,
        json={"start_meter": start_meter, "gps": {"lat": 22.9776, "lng": 75.8292, "accuracy_m": 8}},
    )
    assert st.status_code == 200
    return job_id


def test_immutability_triggers_forbid_update_and_delete(client, db_session, seed_base):
    op_hdr = auth_header(seed_base["tokens"]["operator"])
    job_id = _book_and_start_job(client, seed_base, day_offset=2)

    ev = client.post(
        "/api/v1/fieldproof/evidence",
        headers=op_hdr,
        data={"job_id": job_id, "category": "field_after"},
        files={"file": ("after.jpg", b"immutable-photo-bytes-1", "image/jpeg")},
    )
    assert ev.status_code == 201
    ev_id = ev.json()["id"]

    comp = client.post(
        f"/api/v1/jobs/{job_id}/complete",
        headers=op_hdr,
        json={"end_meter": "1253.00", "area_done_acres": "4.0", "evidence_ids": [ev_id]},
    )
    assert comp.status_code == 200

    for stmt in [
        f"UPDATE evidence_files SET mime = 'image/png' WHERE id = {ev_id}",
        f"DELETE FROM evidence_files WHERE id = {ev_id}",
        f"UPDATE job_records SET notes = 'hacked' WHERE job_id = '{job_id}'",
        f"DELETE FROM job_records WHERE job_id = '{job_id}'",
        f"UPDATE job_events SET actor_role = 'owner' WHERE job_id = '{job_id}'",
        f"DELETE FROM job_events WHERE job_id = '{job_id}'",
    ]:
        with pytest.raises(DBAPIError, match="append-only"):
            db_session.execute(text(stmt))
        db_session.rollback()


def test_idempotent_complete_amend_stale_hash_and_billing(client, db_session, seed_base):
    op_hdr = auth_header(seed_base["tokens"]["operator"])
    farmer_hdr = auth_header(seed_base["tokens"]["farmer"])
    owner_hdr = auth_header(seed_base["tokens"]["owner"])
    job_id = _book_and_start_job(client, seed_base, day_offset=3, start_meter="1250.00")

    # Add 30 min non-billable stuck downtime
    dt_res = client.post(
        f"/api/v1/jobs/{job_id}/downtime",
        headers=op_hdr,
        json={"minutes": 30, "reason": "stuck", "note": "Wet patch", "billable": False},
    )
    assert dt_res.status_code == 201

    img = b"rotavator-evidence-bytes"
    ev = client.post(
        "/api/v1/fieldproof/evidence",
        headers=op_hdr,
        data={"job_id": job_id, "category": "field_after"},
        files={"file": ("after.jpg", img, "image/jpeg")},
    )
    assert ev.status_code == 201
    ev_id = ev.json()["id"]

    # Idempotent complete with client_record_id
    comp_payload = {
        "end_meter": "1254.20",
        "area_done_acres": "4.0",
        "evidence_ids": [ev_id],
        "client_record_id": "cli-idem-1",
    }
    r1 = client.post(f"/api/v1/jobs/{job_id}/complete", headers=op_hdr, json=comp_payload)
    r2 = client.post(f"/api/v1/jobs/{job_id}/complete", headers=op_hdr, json=comp_payload)
    assert r1.status_code == 200 and r2.status_code == 200
    assert r1.json()["current_record_id"] == r2.json()["current_record_id"]
    v1_hash = r1.json()["record_hash"]
    assert db_session.query(JobRecord).filter(JobRecord.job_id == UUID(job_id)).count() == 1

    # Amend to v2 (end_meter 1254.40 -> 4.4 - 0.5 = 3.9 h * 1000 = Rs 3,900)
    am = client.post(
        f"/api/v1/fieldproof/jobs/{job_id}/amend",
        headers=op_hdr,
        json={
            "fields": {"end_meter": "1254.40"},
            "reason": "Corrected meter tenths digit after checking photo",
        },
    )
    assert am.status_code == 200
    assert am.json()["version"] == 2
    v2_hash = am.json()["hash"]

    # Confirming with stale v1_hash -> 409 STALE_RECORD
    stale = client.post(
        f"/api/v1/jobs/{job_id}/confirm",
        headers=farmer_hdr,
        json={"accept": True, "record_hash": v1_hash},
    )
    assert stale.status_code == 409
    assert stale.json()["error"]["code"] == "STALE_RECORD"

    # Confirm with current v2_hash -> verified & billed 3900.00
    ok = client.post(
        f"/api/v1/jobs/{job_id}/confirm",
        headers=farmer_hdr,
        json={"accept": True, "record_hash": v2_hash},
    )
    assert ok.status_code == 200
    assert ok.json()["job"]["status"] == "verified"
    inv_id = ok.json()["invoice_id"]

    inv = client.get(f"/api/v1/invoices/{inv_id}", headers=owner_hdr).json()
    assert inv["total"] == "3900.00"
    assert inv["tax"] == "0.00"
    assert inv["fieldproof_record_id"] == am.json()["id"]
    assert inv["calc_breakdown"]["inputs"]["billable_hours"] == "3.90"

    # Amend after unpaid invoice voids old and reissues new linked via replaced_by_invoice_id
    am2 = client.post(
        f"/api/v1/fieldproof/jobs/{job_id}/amend",
        headers=owner_hdr,
        json={
            "fields": {"end_meter": "1254.90"},
            "reason": "Manager verified final meter sheet was 1254.9",
        },
    )
    assert am2.status_code == 200
    old_inv = client.get(f"/api/v1/invoices/{inv_id}", headers=owner_hdr).json()
    assert old_inv["status"] == "void"
    assert old_inv["replaced_by_invoice_id"] is not None

    # Record payment on new invoice, then amend must be rejected (requires adjust-billing)
    new_inv_id = old_inv["replaced_by_invoice_id"]
    pay = client.post(
        "/api/v1/payments",
        headers=owner_hdr,
        json={"invoice_id": new_inv_id, "amount": "500.00", "method": "cash"},
    )
    assert pay.status_code == 201

    am_paid = client.post(
        f"/api/v1/fieldproof/jobs/{job_id}/amend",
        headers=owner_hdr,
        json={"fields": {"end_meter": "1255.10"}, "reason": "Try amend after partial payment"},
    )
    assert am_paid.status_code == 409
    assert am_paid.json()["error"]["code"] == "INVOICE_HAS_PAYMENTS"


def test_hash_mismatch_duplicate_photo_needs_review_and_staff_approve(client, seed_base):
    op_hdr = auth_header(seed_base["tokens"]["operator"])
    farmer_hdr = auth_header(seed_base["tokens"]["farmer"])
    owner_hdr = auth_header(seed_base["tokens"]["owner"])

    job1 = _book_and_start_job(client, seed_base, day_offset=4, start_meter="100.00")
    job2 = _book_and_start_job(client, seed_base, day_offset=5, start_meter="103.00")

    shared = b"identical-image-payload"
    wrong_sha = "0" * 64
    bad_ev = client.post(
        "/api/v1/fieldproof/evidence",
        headers=op_hdr,
        data={"job_id": job1, "category": "field_after", "client_sha256": wrong_sha},
        files={"file": ("a.jpg", shared, "image/jpeg")},
    )
    assert bad_ev.status_code == 422
    assert bad_ev.json()["error"]["code"] == "HASH_MISMATCH"

    good_sha = hashlib.sha256(shared).hexdigest()
    ev1 = client.post(
        "/api/v1/fieldproof/evidence",
        headers=op_hdr,
        data={"job_id": job1, "category": "field_after", "client_sha256": good_sha},
        files={"file": ("a.jpg", shared, "image/jpeg")},
    )
    assert ev1.status_code == 201
    assert ev1.json()["duplicate_of_evidence_id"] is None

    ev2 = client.post(
        "/api/v1/fieldproof/evidence",
        headers=op_hdr,
        data={"job_id": job2, "category": "field_after"},
        files={"file": ("b.jpg", shared, "image/jpeg")},
    )
    assert ev2.status_code == 201
    assert ev2.json()["duplicate_of_job_id"] == job1

    comp2 = client.post(
        f"/api/v1/jobs/{job2}/complete",
        headers=op_hdr,
        json={"end_meter": "106.00", "area_done_acres": "4.0", "evidence_ids": [ev2.json()["id"]]},
    )
    assert comp2.status_code == 200
    assert any(
        f["code"] == "PHOTO_DUPLICATE" and f["severity"] == "critical"
        for f in comp2.json()["flags"]
    )

    # Farmer accepts -> goes to needs_review instead of auto-verifying
    conf = client.post(
        f"/api/v1/jobs/{job2}/confirm",
        headers=farmer_hdr,
        json={"accept": True, "record_hash": comp2.json()["record_hash"]},
    )
    assert conf.status_code == 200
    assert conf.json()["job"]["status"] == "needs_review"
    assert conf.json()["invoice_id"] is None

    rq = client.get("/api/v1/fieldproof/review-queue", headers=owner_hdr)
    assert rq.status_code == 200
    assert any(item["job_id"] == job2 for item in rq.json()["items"])

    # Staff approve creates staff_review version and issues invoice
    rec_id = comp2.json()["current_record_id"]
    rev = client.post(
        f"/api/v1/fieldproof/records/{rec_id}/review",
        headers=owner_hdr,
        json={"decision": "approve", "reason": "Verified duplicate was genuine re-upload"},
    )
    assert rev.status_code == 200
    assert rev.json()["job"]["status"] == "verified"
    assert rev.json()["invoice_id"] is not None


def test_farmer_isolation_operator_window_anchors_and_tamper(client, db_session, seed_base):
    op_hdr = auth_header(seed_base["tokens"]["operator"])
    owner_hdr = auth_header(seed_base["tokens"]["owner"])
    job_id = _book_and_start_job(client, seed_base, day_offset=6)

    ev = client.post(
        "/api/v1/fieldproof/evidence",
        headers=op_hdr,
        data={"job_id": job_id, "category": "field_after"},
        files={"file": ("c.jpg", b"unique-bytes-for-anchor", "image/jpeg")},
    )
    assert ev.status_code == 201
    comp = client.post(
        f"/api/v1/jobs/{job_id}/complete",
        headers=op_hdr,
        json={"end_meter": "1252.00", "area_done_acres": "4.0", "evidence_ids": [ev.json()["id"]]},
    )
    assert comp.status_code == 200

    # Another farmer cannot read this job's FieldProof detail
    other_user = User(
        role=UserRole.FARMER.value, name="Other", phone="+919900009999", language="hi"
    )
    db_session.add(other_user)
    db_session.flush()
    db_session.add(
        Farmer(user_id=other_user.id, village_id=seed_base["village"].id, created_via="app")
    )
    db_session.commit()
    other_hdr = auth_header(create_access_token(other_user.id, other_user.role))
    assert client.get(f"/api/v1/fieldproof/jobs/{job_id}", headers=other_hdr).status_code == 403

    # Operator amend outside window (set amend_window_minutes=0) -> 403
    client.put(
        "/api/v1/fieldproof/settings",
        headers=owner_hdr,
        json={"values": {"amend_window_minutes": 0}},
    )
    late_am = client.post(
        f"/api/v1/fieldproof/jobs/{job_id}/amend",
        headers=op_hdr,
        json={"fields": {"end_meter": "1252.50"}, "reason": "Late edit outside operator window"},
    )
    assert late_am.status_code == 403

    # Anchor compute, job proof, verify-anchor
    today_str = today_business().isoformat()
    anc = client.post(f"/api/v1/fieldproof/anchors/{today_str}/compute", headers=owner_hdr)
    assert anc.status_code == 200
    assert anc.json()["leaf_count"] >= 1

    proof = client.get(f"/api/v1/fieldproof/jobs/{job_id}/proof", headers=owner_hdr)
    assert proof.status_code == 200
    assert proof.json()["valid"] is True

    ver_anc = client.get(f"/api/v1/fieldproof/verify-anchor?date={today_str}", headers=owner_hdr)
    assert ver_anc.status_code == 200
    assert ver_anc.json()["valid"] is True

    # Tamper gating & detection
    with patch("app.modules.fieldproof.service.get_settings") as mock_s:
        mock_s.return_value.demo_tools = False
        assert client.post("/api/v1/dev/demo/tamper", headers=owner_hdr).status_code == 403

    with patch("app.modules.fieldproof.service.get_settings") as mock_s:
        mock_s.return_value.demo_tools = True
        tam = client.post("/api/v1/dev/demo/tamper", headers=owner_hdr)
        assert tam.status_code == 200
        t_job = tam.json()["job_id"]
        chk = client.get(f"/api/v1/fieldproof/jobs/{t_job}/verify-chain", headers=owner_hdr)
        assert chk.status_code == 200
        assert chk.json()["valid"] is False
        assert chk.json()["broken_at_seq"] == 2
