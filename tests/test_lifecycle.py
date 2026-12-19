from tests.conftest import auth_header


def test_full_lifecycle_rotavator_to_paid(client, seed_base):
    owner_hdr = auth_header(seed_base["tokens"]["owner"])
    farmer_hdr = auth_header(seed_base["tokens"]["farmer"])
    op_hdr = auth_header(seed_base["tokens"]["operator"])

    # 1. Farmer creates via API -> duplicate phone returns existing record
    dup = client.post(
        "/api/v1/farmers",
        headers=owner_hdr,
        json={
            "name": "Duplicate Ramesh",
            "phone": seed_base["farmer_user"].phone,
            "village_id": str(seed_base["village"].id),
        },
    )
    assert dup.status_code == 201
    assert dup.json()["id"] == str(seed_base["farmer"].id)

    # 2. Field with bigha conversion
    field_res = client.post(
        "/api/v1/fields",
        headers=owner_hdr,
        json={
            "farmer_id": str(seed_base["farmer"].id),
            "name": "Bigha Plot",
            "entered_value": "4",
            "entered_unit": "bigha",
            "crop": "soybean",
        },
    )
    assert field_res.status_code == 201
    field_data = field_res.json()
    assert field_data["entered_value"] == "4.0000"
    assert field_data["entered_unit"] == "bigha"
    assert field_data["area_acres"] == "2.5000"  # 4 * 0.6250

    # 3. Create booking
    req_date = seed_base["req_date"].isoformat()
    booking_res = client.post(
        "/api/v1/bookings",
        headers=owner_hdr,
        json={
            "farmer_id": str(seed_base["farmer"].id),
            "field_id": field_data["id"],
            "service_id": str(seed_base["services"]["rotavator"].id),
            "requested_date": req_date,
        },
    )
    assert booking_res.status_code == 201
    booking_id = booking_res.json()["id"]
    assert booking_res.json()["status"] == "requested"

    # 4. Schedule booking
    sched_res = client.post(
        f"/api/v1/bookings/{booking_id}/schedule",
        headers=owner_hdr,
        json={"start": f"{req_date}T08:00:00+05:30"},
    )
    assert sched_res.status_code == 200
    job_id = sched_res.json()["job_id"]
    assert sched_res.json()["booking"]["status"] == "scheduled"
    assert len(sched_res.json()["allocations"]) == 3  # tractor + rotavator + operator

    # Invalid transition: cannot schedule again
    bad_sched = client.post(
        f"/api/v1/bookings/{booking_id}/schedule",
        headers=owner_hdr,
        json={"start": f"{req_date}T12:00:00+05:30"},
    )
    assert bad_sched.status_code == 409
    assert bad_sched.json()["error"]["code"] == "INVALID_STATE_TRANSITION"

    # 5. Operator starts job
    start_res = client.post(
        f"/api/v1/jobs/{job_id}/start",
        headers=op_hdr,
        json={"start_meter": 100.0},
    )
    assert start_res.status_code == 200
    assert start_res.json()["status"] == "started"

    # Cannot complete without photo
    no_photo = client.post(
        f"/api/v1/jobs/{job_id}/complete",
        headers=op_hdr,
        json={"end_meter": 103.5, "area_done_acres": 2.5},
    )
    assert no_photo.status_code == 422

    # Upload photo & complete (3.5 h)
    photo_res = client.post(
        f"/api/v1/jobs/{job_id}/photos",
        headers=op_hdr,
        files={"file": ("job.png", b"\x89PNG\r\n\x1a\nfake", "image/png")},
    )
    assert photo_res.status_code == 200
    assert len(photo_res.json()["photo_urls"]) == 1

    complete_res = client.post(
        f"/api/v1/jobs/{job_id}/complete",
        headers=op_hdr,
        json={"end_meter": 103.5, "area_done_acres": 2.5},
    )
    assert complete_res.status_code == 200
    assert complete_res.json()["status"] == "completed"
    assert complete_res.json()["billable_hours"] == "3.50"

    # Engine hours incremented on primary machine (tractor)
    tr_res = client.get(
        f"/api/v1/machines/{seed_base['machines']['tractor'].id}", headers=owner_hdr
    )
    assert tr_res.json()["engine_hours"] == "103.50"

    # 6. Farmer confirms -> auto-invoice (tax 0, no GST, decimal strings)
    confirm_res = client.post(
        f"/api/v1/jobs/{job_id}/confirm",
        headers=farmer_hdr,
        json={"accept": True, "farmer_note": "Achha kaam"},
    )
    assert confirm_res.status_code == 200
    invoice_id = confirm_res.json()["invoice_id"]
    assert confirm_res.json()["invoice_number"].startswith("DH-")

    inv = client.get(f"/api/v1/invoices/{invoice_id}", headers=farmer_hdr).json()
    assert inv["total"] == "3500.00"
    assert inv["tax"] == "0.00"
    assert inv["balance"] == "3500.00"
    assert inv["status"] == "issued"
    assert "no GST" in inv["note"]

    # 7. Overpayment rejected
    over_res = client.post(
        "/api/v1/payments",
        headers=owner_hdr,
        json={"invoice_id": invoice_id, "amount": "4000.00", "method": "cash"},
    )
    assert over_res.status_code == 422

    # 8. Partial payments -> paid
    p1 = client.post(
        "/api/v1/payments",
        headers=owner_hdr,
        json={"invoice_id": invoice_id, "amount": "1500.00", "method": "upi", "reference": "U1"},
    )
    assert p1.status_code == 201
    inv_mid = client.get(f"/api/v1/invoices/{invoice_id}", headers=owner_hdr).json()
    assert inv_mid["status"] == "partially_paid"
    assert inv_mid["paid"] == "1500.00"
    assert inv_mid["balance"] == "2000.00"

    p2 = client.post(
        "/api/v1/payments",
        headers=owner_hdr,
        json={"invoice_id": invoice_id, "amount": "2000.00", "method": "cash"},
    )
    assert p2.status_code == 201
    inv_paid = client.get(f"/api/v1/invoices/{invoice_id}", headers=owner_hdr).json()
    assert inv_paid["status"] == "paid"
    assert inv_paid["balance"] == "0.00"

    # Notifications were stored in Hindi
    notifs = client.get("/api/v1/notifications", headers=farmer_hdr).json()
    assert notifs["total"] >= 3
    assert all(n["language"] == "hi" for n in notifs["items"])
