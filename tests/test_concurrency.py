from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime
from uuid import UUID

from app.core.exceptions import ResourceConflictError
from app.core.strategies import build_default_strategies
from app.modules.bookings.models import Booking
from app.modules.bookings.schemas import BookingScheduleRequest
from app.modules.bookings.service import schedule_booking

from tests.conftest import TestingSessionLocal, auth_header


def test_50_concurrent_schedule_requests_exact_one_wins(client, seed_base):
    owner = seed_base["owner"]
    owner_hdr = auth_header(seed_base["tokens"]["owner"])
    req_date = seed_base["req_date"].isoformat()

    # Create 50 distinct requested bookings for the same service/farmer
    booking_ids = []
    for _ in range(50):
        res = client.post(
            "/api/v1/bookings",
            headers=owner_hdr,
            json={
                "farmer_id": str(seed_base["farmer"].id),
                "field_id": str(seed_base["field"].id),
                "service_id": str(seed_base["services"]["rotavator"].id),
                "requested_date": req_date,
            },
        )
        assert res.status_code == 201
        booking_ids.append(res.json()["id"])

    target_start = datetime.fromisoformat(f"{req_date}T09:00:00+05:30").astimezone(UTC)
    tractor_id = seed_base["machines"]["tractor"].id
    rotavator_id = seed_base["machines"]["rotavator"].id
    op_id = seed_base["operator"].id
    strategies = build_default_strategies()

    def attempt(bid: str) -> str:
        db = TestingSessionLocal()
        try:
            schedule_booking(
                db,
                UUID(bid),
                BookingScheduleRequest(
                    start=target_start,
                    machine_ids=[tractor_id, rotavator_id],
                    operator_id=op_id,
                ),
                owner,
                strategies,
            )
            return "ok"
        except ResourceConflictError:
            return "conflict"
        finally:
            db.close()

    with ThreadPoolExecutor(max_workers=25) as pool:
        results = list(pool.map(attempt, booking_ids))

    assert results.count("ok") == 1
    assert results.count("conflict") == 49
    # Double-check DB state: only 1 booking is scheduled
    db = TestingSessionLocal()
    try:
        scheduled_count = db.query(Booking).filter(Booking.status == "scheduled").count()
        assert scheduled_count == 1
    finally:
        db.close()
