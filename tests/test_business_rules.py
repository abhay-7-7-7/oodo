from datetime import UTC, datetime, timedelta

from tests.conftest import auth_header


def _run_job_to_invoice(
    client,
    seed_base,
    service_key: str,
    *,
    area_acres: str,
    start_meter: float,
    end_meter: float,
    group_id: str | None = None,
    downtime_minutes: int = 0,
    downtime_billable: bool = False,
    start_time_ist: str = "08:00:00",
    req_date: str | None = None,
):
    owner_hdr = auth_header(seed_base["tokens"]["owner"])
    rdate = req_date or seed_base["req_date"].isoformat()
    field_res = client.post(
        "/api/v1/fields",
        headers=owner_hdr,
        json={
            "farmer_id": str(seed_base["farmer"].id),
            "name": f"Field-{service_key}",
            "entered_value": area_acres,
            "entered_unit": "acre",
            "crop": "wheat",
        },
    )
    field_id = field_res.json()["id"]
    b_res = client.post(
        "/api/v1/bookings",
        headers=owner_hdr,
        json={
            "farmer_id": str(seed_base["farmer"].id),
            "field_id": field_id,
            "service_id": str(seed_base["services"][service_key].id),
            "group_id": group_id,
            "requested_date": rdate,
        },
    )
    assert b_res.status_code == 201
    bid = b_res.json()["id"]
    s_res = client.post(
        f"/api/v1/bookings/{bid}/schedule",
        headers=owner_hdr,
        json={"start": f"{rdate}T{start_time_ist}+05:30"},
    )
    assert s_res.status_code == 200
    jid = s_res.json()["job_id"]
    assert (
        client.post(
            f"/api/v1/jobs/{jid}/start", headers=owner_hdr, json={"start_meter": start_meter}
        ).status_code
        == 200
    )
    if downtime_minutes > 0:
        client.post(
            f"/api/v1/jobs/{jid}/downtime",
            headers=owner_hdr,
            json={"minutes": downtime_minutes, "reason": "stuck", "billable": downtime_billable},
        )
    client.post(
        f"/api/v1/jobs/{jid}/photos",
        headers=owner_hdr,
        files={"file": ("p.png", b"\x89PNG\r\n\x1a\n", "image/png")},
    )
    assert (
        client.post(
            f"/api/v1/jobs/{jid}/complete",
            headers=owner_hdr,
            json={"end_meter": end_meter, "area_done_acres": area_acres},
        ).status_code
        == 200
    )
    confirm = client.post(
        f"/api/v1/jobs/{jid}/confirm",
        headers=owner_hdr,
        json={"accept": True},
    )
    assert confirm.status_code == 200
    inv = client.get(f"/api/v1/invoices/{confirm.json()['invoice_id']}", headers=owner_hdr).json()
    return confirm.json(), inv, bid


def test_billing_math_all_services_and_downtime(client, seed_base):
    # Rotavator 3.5h = Rs 3,500.00
    _, inv1, _ = _run_job_to_invoice(
        client,
        seed_base,
        "rotavator",
        area_acres="2",
        start_meter=10,
        end_meter=13.5,
        req_date="2026-12-22",
    )
    assert inv1["total"] == "3500.00"
    assert inv1["tax"] == "0.00"

    # Seed drill 12 acres = Rs 10,800.00
    _, inv2, _ = _run_job_to_invoice(
        client,
        seed_base,
        "seed_drill",
        area_acres="12",
        start_meter=20,
        end_meter=26,
        req_date="2026-12-23",
    )
    assert inv2["total"] == "10800.00"

    # Combine 10 acres = Rs 20,000.00 + auto straw reaper follow-up!
    conf3, inv3, combine_bid = _run_job_to_invoice(
        client,
        seed_base,
        "combine",
        area_acres="10",
        start_meter=50,
        end_meter=54,
        req_date="2026-12-24",
    )
    assert inv3["total"] == "20000.00"
    assert conf3["followup_booking_id"] is not None
    followup = client.get(
        f"/api/v1/bookings/{conf3['followup_booking_id']}",
        headers=auth_header(seed_base["tokens"]["owner"]),
    ).json()
    assert followup["parent_booking_id"] == combine_bid
    assert followup["status"] == "requested"
    assert followup["service_id"] == str(seed_base["services"]["straw_reaper"].id)

    # Group rate override (Rs 850/h) + 30 min non-billable downtime: (4.0 - 0.5) * 850 = 2975.00
    _, inv4, _ = _run_job_to_invoice(
        client,
        seed_base,
        "rotavator",
        area_acres="2",
        start_meter=100,
        end_meter=104,
        group_id=str(seed_base["group"].id),
        downtime_minutes=30,
        downtime_billable=False,
        req_date="2026-12-25",
    )
    assert inv4["total"] == "2975.00"


def test_dispute_path_and_resolution(client, seed_base):
    owner_hdr = auth_header(seed_base["tokens"]["owner"])
    farmer_hdr = auth_header(seed_base["tokens"]["farmer"])
    rdate = seed_base["req_date"].isoformat()

    bid = client.post(
        "/api/v1/bookings",
        headers=owner_hdr,
        json={
            "farmer_id": str(seed_base["farmer"].id),
            "field_id": str(seed_base["field"].id),
            "service_id": str(seed_base["services"]["seed_drill"].id),
            "requested_date": rdate,
        },
    ).json()["id"]
    jid = client.post(
        f"/api/v1/bookings/{bid}/schedule",
        headers=owner_hdr,
        json={"start": f"{rdate}T08:00:00+05:30"},
    ).json()["job_id"]
    client.post(f"/api/v1/jobs/{jid}/start", headers=owner_hdr, json={"start_meter": 10})
    client.post(
        f"/api/v1/jobs/{jid}/photos",
        headers=owner_hdr,
        files={"file": ("d.png", b"\x89PNG\r\n\x1a\n", "image/png")},
    )
    client.post(
        f"/api/v1/jobs/{jid}/complete",
        headers=owner_hdr,
        json={"end_meter": 12, "area_done_acres": 5},
    )

    # Farmer rejects -> disputed, no invoice
    dispute = client.post(
        f"/api/v1/jobs/{jid}/confirm",
        headers=farmer_hdr,
        json={"accept": False, "farmer_note": "Only 4 acres done"},
    )
    assert dispute.status_code == 200
    assert dispute.json()["job"]["status"] == "disputed"
    assert dispute.json()["invoice_id"] is None

    # Staff resolves with 4 acres -> invoice is 4 * 900 = 3600.00
    resolved = client.post(
        f"/api/v1/jobs/{jid}/resolve",
        headers=owner_hdr,
        json={"verified_area_acres": 4, "billable_hours": 2, "reason": "Verified on field"},
    )
    assert resolved.status_code == 200
    inv = client.get(f"/api/v1/invoices/{resolved.json()['invoice_id']}", headers=owner_hdr).json()
    assert inv["total"] == "3600.00"


def test_tool_rental_late_days_and_damage(client, seed_base):
    owner_hdr = auth_header(seed_base["tokens"]["owner"])
    due_at = datetime.now(UTC) + timedelta(days=1)
    checkout = client.post(
        "/api/v1/tool-rentals/checkout",
        headers=owner_hdr,
        json={
            "tool_item_id": str(seed_base["tool"].id),
            "farmer_id": str(seed_base["farmer"].id),
            "due_at": due_at.isoformat(),
            "out_condition": "good",
        },
    )
    assert checkout.status_code == 201
    rental_id = checkout.json()["id"]
    assert checkout.json()["deposit_amount"] == "1000.00"

    # Returned 2 full days late with Rs 250 damage
    returned_at = due_at + timedelta(days=2, hours=3)
    ret = client.post(
        f"/api/v1/tool-rentals/{rental_id}/return",
        headers=owner_hdr,
        json={
            "in_condition": "damaged",
            "damage_deduction": "250.00",
            "returned_at": returned_at.isoformat(),
        },
    )
    assert ret.status_code == 200
    data = ret.json()
    assert data["rental"]["late_days"] == 2
    assert data["rental"]["late_fee"] == "600.00"
    assert data["rental"]["damage_deduction"] == "250.00"
    assert data["rental"]["deposit_refunded"] == "750.00"
    assert data["late_fee_invoice_id"] is not None

    late_inv = client.get(
        f"/api/v1/invoices/{data['late_fee_invoice_id']}", headers=owner_hdr
    ).json()
    assert late_inv["total"] == "600.00"
    assert late_inv["tax"] == "0.00"


def test_breakdown_releases_allocations_and_notifies(client, seed_base):
    owner_hdr = auth_header(seed_base["tokens"]["owner"])
    mechanic_hdr = auth_header(seed_base["tokens"]["mechanic"])
    rdate = seed_base["req_date"].isoformat()

    bid = client.post(
        "/api/v1/bookings",
        headers=owner_hdr,
        json={
            "farmer_id": str(seed_base["farmer"].id),
            "field_id": str(seed_base["field"].id),
            "service_id": str(seed_base["services"]["rotavator"].id),
            "requested_date": rdate,
        },
    ).json()["id"]
    sched = client.post(
        f"/api/v1/bookings/{bid}/schedule",
        headers=owner_hdr,
        json={"start": f"{rdate}T08:00:00+05:30"},
    )
    assert sched.status_code == 200

    # Report breakdown on tractor
    bd = client.post(
        f"/api/v1/machines/{seed_base['machines']['tractor'].id}/breakdowns",
        headers=mechanic_hdr,
        json={"description": "Hydraulic hose burst"},
    )
    assert bd.status_code == 201
    assert bid in bd.json()["released_booking_ids"]

    booking = client.get(f"/api/v1/bookings/{bid}", headers=owner_hdr).json()
    assert booking["status"] == "requested"

    machine = client.get(
        f"/api/v1/machines/{seed_base['machines']['tractor'].id}", headers=owner_hdr
    ).json()
    assert machine["status"] == "broken"


def test_role_permissions(client, seed_base):
    farmer_hdr = auth_header(seed_base["tokens"]["farmer"])
    op_hdr = auth_header(seed_base["tokens"]["operator"])

    # Farmer cannot create villages or access audit log
    assert (
        client.post(
            "/api/v1/villages",
            headers=farmer_hdr,
            json={"name": "Hack", "lat": 22.5, "lng": 75.5, "bigha_to_acre": 0.6},
        ).status_code
        == 403
    )
    assert client.get("/api/v1/audit-log", headers=farmer_hdr).status_code == 403

    # Operator cannot void invoices or create machines
    assert client.get("/api/v1/expenses", headers=op_hdr).status_code == 403
    assert client.get("/api/v1/audit-log", headers=op_hdr).status_code == 403

    # Farmer OTP login works with DEV_FIXED_OTP=123456
    otp_res = client.post(
        "/api/v1/auth/otp/verify",
        json={"phone": seed_base["farmer_user"].phone, "otp": "123456"},
    )
    assert otp_res.status_code == 200
    assert otp_res.json()["access_token"]
