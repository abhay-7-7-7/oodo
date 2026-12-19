from datetime import timedelta

from tests.conftest import auth_header


def test_intake_convert_and_dismiss(client, seed_base):
    owner_hdr = auth_header(seed_base["tokens"]["owner"])
    rdate = seed_base["req_date"].isoformat()

    # Log missed call from a new phone
    req_res = client.post(
        "/api/v1/inbound-requests",
        headers=owner_hdr,
        json={"channel": "missed_call", "phone": "9826555111", "note": "Needs rotavator"},
    )
    assert req_res.status_code == 201
    req_id = req_res.json()["id"]

    # Convert creates farmer, field, and booking
    conv = client.post(
        f"/api/v1/inbound-requests/{req_id}/convert",
        headers=owner_hdr,
        json={
            "farmer_name": "Kalu Yadav",
            "village_id": str(seed_base["village"].id),
            "field_name": "East Field",
            "entered_value": 2,
            "entered_unit": "bigha",
            "service_id": str(seed_base["services"]["rotavator"].id),
            "requested_date": rdate,
        },
    )
    assert conv.status_code == 200
    assert conv.json()["inbound_request"]["status"] == "converted"
    assert conv.json()["booking_id"] is not None

    # Dismiss another request
    req2 = client.post(
        "/api/v1/inbound-requests",
        headers=owner_hdr,
        json={"channel": "whatsapp_voice", "phone": "9826555222", "media_url": "/media/v.ogg"},
    ).json()["id"]
    dis = client.post(f"/api/v1/inbound-requests/{req2}/dismiss", headers=owner_hdr)
    assert dis.status_code == 200
    assert dis.json()["status"] == "dismissed"


def test_bulk_bookings_and_reports_and_daily_tasks(client, seed_base):
    owner_hdr = auth_header(seed_base["tokens"]["owner"])
    rdate = seed_base["req_date"].isoformat()

    bulk = client.post(
        "/api/v1/bookings/bulk",
        headers=owner_hdr,
        json={
            "group_id": str(seed_base["group"].id),
            "service_id": str(seed_base["services"]["seed_drill"].id),
            "requested_date": rdate,
            "items": [
                {"farmer_id": str(seed_base["farmer"].id), "field_id": str(seed_base["field"].id)},
                {"farmer_id": str(seed_base["farmer"].id), "field_id": str(seed_base["field"].id)},
            ],
        },
    )
    assert bulk.status_code == 201
    assert len(bulk.json()) == 2

    # Queue returns FIFO
    q = client.get("/api/v1/bookings/queue", headers=owner_hdr).json()
    assert q["total"] == 2

    # Dashboard & CSV export
    assert (
        client.get("/api/v1/dashboard/summary?period=season", headers=owner_hdr).status_code == 200
    )
    assert client.get("/api/v1/dashboard/machines", headers=owner_hdr).status_code == 200
    assert client.get("/api/v1/dashboard/dues-by-village", headers=owner_hdr).status_code == 200

    csv_res = client.get("/api/v1/exports/villages.csv", headers=owner_hdr)
    assert csv_res.status_code == 200
    assert "bigha_to_acre" in csv_res.text

    # Public report share (no auth)
    share = client.post(
        "/api/v1/reports/share", headers=owner_hdr, json={"scope": "summary"}
    ).json()
    pub = client.get(f"/api/v1/public/reports/{share['token']}")
    assert pub.status_code == 200
    assert pub.json()["scope"] == "summary"

    # Daily tasks
    dt = client.post("/api/v1/admin/run-daily-tasks", headers=owner_hdr)
    assert dt.status_code == 200
    assert "service_due_alerts" in dt.json()


def test_farmer_oldest_first_payment_and_reversal(client, seed_base):
    owner_hdr = auth_header(seed_base["tokens"]["owner"])
    farmer_id = str(seed_base["farmer"].id)

    # Create two invoices by completing two seed-drill jobs on different days
    invs = []
    for day_offset in (0, 1):
        rdate = (seed_base["req_date"] + timedelta(days=day_offset)).isoformat()
        bid = client.post(
            "/api/v1/bookings",
            headers=owner_hdr,
            json={
                "farmer_id": farmer_id,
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
            files={"file": ("x.png", b"\x89PNG\r\n\x1a\n", "image/png")},
        )
        client.post(
            f"/api/v1/jobs/{jid}/complete",
            headers=owner_hdr,
            json={"end_meter": 12, "area_done_acres": 2},
        )
        c = client.post(
            f"/api/v1/jobs/{jid}/confirm", headers=owner_hdr, json={"accept": True}
        ).json()
        invs.append(c["invoice_id"])  # each Rs 1,800.00

    # Allocate Rs 2,500.00 -> pays invs[0] fully (1800) and invs[1] partially (700)
    alloc = client.post(
        f"/api/v1/farmers/{farmer_id}/payments",
        headers=owner_hdr,
        json={"amount": "2500.00", "method": "upi", "reference": "BULK-1"},
    )
    assert alloc.status_code == 200
    assert alloc.json()["allocated_total"] == "2500.00"
    assert alloc.json()["unallocated_amount"] == "0.00"

    inv0 = client.get(f"/api/v1/invoices/{invs[0]}", headers=owner_hdr).json()
    inv1 = client.get(f"/api/v1/invoices/{invs[1]}", headers=owner_hdr).json()
    assert inv0["status"] == "paid"
    assert inv1["status"] == "partially_paid"
    assert inv1["paid"] == "700.00"

    # Reverse second payment -> inv1 returns to issued
    pay_id = alloc.json()["payments"][1]["id"]
    rev = client.post(
        f"/api/v1/payments/{pay_id}/reverse",
        headers=owner_hdr,
        json={"reason": "UPI bounced"},
    )
    assert rev.status_code == 200
    assert rev.json()["is_reversed"] is True
    inv1_after = client.get(f"/api/v1/invoices/{invs[1]}", headers=owner_hdr).json()
    assert inv1_after["status"] == "issued"
    assert inv1_after["balance"] == "1800.00"

    # Check operator payroll
    p_res = client.get(
        f"/api/v1/operators/{seed_base['operator'].id}/payroll",
        params={"from": "2020-01-01", "to": "2030-01-01"},
        headers=owner_hdr,
    )
    assert p_res.status_code == 200
    assert p_res.json()["total_hours"] == "4.00"
    assert p_res.json()["total_pay"] == "600.00"


def test_error_envelope_format(client, seed_base):
    res = client.get("/api/v1/villages")
    assert res.status_code == 401
    body = res.json()
    assert "error" in body
    assert set(body["error"].keys()) == {"code", "message", "details"}
