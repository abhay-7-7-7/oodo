from datetime import UTC, datetime, timedelta
from decimal import Decimal

from app.algorithms import FairQueueParams, FairQueueWeights, score_booking
from app.algorithms.fairqueue_scoring import BookingInputs
from app.core.strategies import FIFOQueueStrategy, build_default_strategies
from app.modules.auth.models import User, UserRole
from app.modules.bookings.models import Booking
from app.modules.fairqueue.models import CropWindow, FairQueueConfig, FairQueueDecision
from app.modules.fleet.models import Machine, Operator
from app.modules.master.models import Farmer, Field

from tests.conftest import auth_header


def _setup_20_bookings(db_session, seed_base):
    # Ensure 8 tractors, 8 rotavators, 8 operators exist
    existing_tr = db_session.query(Machine).filter(Machine.type == "tractor").count()
    vid = seed_base["village"].id
    for i in range(existing_tr + 1, 9):
        db_session.add(
            Machine(code=f"TR-{i:02d}", type="tractor", status="available", current_village_id=vid)
        )
    existing_rt = db_session.query(Machine).filter(Machine.type == "rotavator").count()
    for i in range(existing_rt + 1, 9):
        db_session.add(
            Machine(
                code=f"RT-{i:02d}", type="rotavator", status="available", current_village_id=vid
            )
        )
    existing_op = db_session.query(Operator).count()
    for i in range(existing_op + 1, 9):
        u = User(role=UserRole.OPERATOR.value, name=f"Op {i}", phone=f"+9199000002{i:02d}")
        db_session.add(u)
        db_session.flush()
        db_session.add(
            Operator(
                user_id=u.id,
                skills=["tractor", "rotavator", "seed_drill", "combine_harvester", "straw_reaper"],
                is_active=True,
            )
        )

    # Seed crop window + FairQueue config v1
    svc_rot = seed_base["services"]["rotavator"]
    db_session.add(CropWindow(crop="soybean", service_id=svc_rot.id, window_days=6))
    db_session.add(
        FairQueueConfig(
            version=1,
            weights=FairQueueWeights().as_dict(),
            params=FairQueueParams().as_dict(),
            is_active=True,
            note="v1 test",
        )
    )

    now = datetime.now(UTC)
    rdate = seed_base["req_date"]
    bookings = []
    farmers = [seed_base["farmer"]]
    for i in range(1, 4):
        fu = User(role=UserRole.FARMER.value, name=f"Farmer {i}", phone=f"+9199000010{i:02d}")
        db_session.add(fu)
        db_session.flush()
        fr = Farmer(
            user_id=fu.id,
            village_id=seed_base["village"].id,
            group_id=seed_base["group"].id if i <= 2 else None,
        )
        db_session.add(fr)
        db_session.flush()
        farmers.append(fr)

    for i in range(20):
        fr = farmers[i % len(farmers)]
        fld = Field(
            farmer_id=fr.id,
            village_id=seed_base["village"].id,
            name=f"Plot {i}",
            area_acres=Decimal("1.0000"),
            entered_value=Decimal("1.0000"),
            entered_unit="acre",
            crop="soybean",
        )
        db_session.add(fld)
        db_session.flush()
        b = Booking(
            farmer_id=fr.id,
            field_id=fld.id,
            service_id=svc_rot.id,
            group_id=fr.group_id,
            source="phone",
            requested_date=rdate,
            deadline=now + timedelta(hours=(i % 6) * 24 + 4),
            area_acres=Decimal("1.0000"),
            est_duration_minutes=60,
            status="requested",
            created_at=now - timedelta(hours=i * 2),
        )
        db_session.add(b)
        bookings.append(b)
    db_session.commit()
    return bookings, farmers


def test_fairqueue_determinism_explain_compare_simulate_and_config(client, db_session, seed_base):
    bookings, _farmers = _setup_20_bookings(db_session, seed_base)
    owner_hdr = auth_header(seed_base["tokens"]["owner"])
    mgr_hdr = auth_header(seed_base["tokens"]["manager"])

    q1 = client.get("/api/v1/fairqueue/queue", headers=owner_hdr)
    q2 = client.get("/api/v1/fairqueue/queue", headers=mgr_hdr)
    assert q1.status_code == 200 and q2.status_code == 200
    assert [i["booking_id"] for i in q1.json()["items"]] == [
        i["booking_id"] for i in q2.json()["items"]
    ]
    assert q1.json()["queue_size"] == 20

    # Independent recomputation check on top item's factor formula
    top = q1.json()["items"][0]
    recomputed_total = sum(v["contribution"] for v in top["factors"].values())
    assert abs(top["score"] - recomputed_total) < 1e-4

    # /bookings/queue also includes additive FairQueue fields
    bq = client.get("/api/v1/bookings/queue", headers=owner_hdr)
    assert bq.status_code == 200
    assert bq.json()["items"][0]["rank"] == 1
    assert bq.json()["items"][0]["score"] is not None

    # Explain & compare
    second = q1.json()["items"][1]
    exp = client.get(
        f"/api/v1/fairqueue/bookings/{second['booking_id']}/explain", headers=owner_hdr
    )
    assert exp.status_code == 200
    assert exp.json()["why_not_higher"]["above_booking_id"] == top["booking_id"]

    cmp_res = client.get(
        "/api/v1/fairqueue/compare",
        headers=owner_hdr,
        params={"a": top["booking_id"], "b": second["booking_id"]},
    )
    assert cmp_res.status_code == 200
    assert cmp_res.json()["winner_booking_id"] == top["booking_id"]

    # Simulate performs NO writes
    cfg_count_before = db_session.query(FairQueueConfig).count()
    sim = client.post(
        "/api/v1/fairqueue/simulate",
        headers=owner_hdr,
        json={"weights": {"U": 0.6, "W": 0.1, "F": 0.1, "G": 0.1, "D": 0.1}},
    )
    assert sim.status_code == 200
    assert len(sim.json()["items"]) == 20
    assert db_session.query(FairQueueConfig).count() == cfg_count_before

    # Config update: manager forbidden, invalid weights rejected 422, valid creates v2 + audit
    bad_role = client.put(
        "/api/v1/fairqueue/config",
        headers=mgr_hdr,
        json={"weights": {"U": 0.5, "W": 0.2, "F": 0.1, "G": 0.1, "D": 0.1}},
    )
    assert bad_role.status_code == 403

    bad_sum = client.put(
        "/api/v1/fairqueue/config",
        headers=owner_hdr,
        json={"weights": {"U": 0.9, "W": 0.2, "F": 0.1, "G": 0.1, "D": 0.1}},
    )
    assert bad_sum.status_code == 422

    upd = client.put(
        "/api/v1/fairqueue/config",
        headers=owner_hdr,
        json={
            "weights": {"U": 0.4, "W": 0.2, "F": 0.2, "G": 0.1, "D": 0.1},
            "note": "Harvest peak tuning",
        },
    )
    assert upd.status_code == 200
    assert upd.json()["version"] == 2
    assert upd.json()["is_active"] is True

    aud = client.get("/api/v1/audit-log?entity=fairqueue_config", headers=owner_hdr).json()
    assert aud["total"] >= 1


def test_overrides_rbac_daily_limit_revoke_and_public_privacy(client, db_session, seed_base):
    bookings, _farmers = _setup_20_bookings(db_session, seed_base)
    owner_hdr = auth_header(seed_base["tokens"]["owner"])
    mgr_hdr = auth_header(seed_base["tokens"]["manager"])
    farmer_hdr = auth_header(seed_base["tokens"]["farmer"])

    # Manager cannot override
    assert (
        client.post(
            "/api/v1/fairqueue/overrides",
            headers=mgr_hdr,
            json={
                "booking_id": str(bookings[0].id),
                "action": "pin_top",
                "reason": "Long enough reason",
            },
        ).status_code
        == 403
    )

    # Short reason rejected 422
    assert (
        client.post(
            "/api/v1/fairqueue/overrides",
            headers=owner_hdr,
            json={"booking_id": str(bookings[0].id), "action": "pin_top", "reason": "short"},
        ).status_code
        == 422
    )

    # Create 3 overrides (default limit), 4th rejected
    ov_ids = []
    for i in range(3):
        r = client.post(
            "/api/v1/fairqueue/overrides",
            headers=owner_hdr,
            json={
                "booking_id": str(bookings[i].id),
                "action": "pin_top" if i == 0 else "demote",
                "reason": f"Owner justified override #{i}",
            },
        )
        assert r.status_code == 201
        ov_ids.append(r.json()["id"])

    r4 = client.post(
        "/api/v1/fairqueue/overrides",
        headers=owner_hdr,
        json={
            "booking_id": str(bookings[3].id),
            "action": "pin_top",
            "reason": "Over daily limit check",
        },
    )
    assert r4.status_code == 409
    assert r4.json()["error"]["code"] == "OVERRIDE_LIMIT_EXCEEDED"

    # Revoke first override
    rev = client.request(
        "DELETE",
        f"/api/v1/fairqueue/overrides/{ov_ids[0]}",
        headers=owner_hdr,
        json={"reason": "No longer needed"},
    )
    assert rev.status_code == 200
    assert rev.json()["revoked_at"] is not None

    # Public queue requires NO auth and exposes ZERO PII
    pub = client.get("/api/v1/public/queue")
    assert pub.status_code == 200
    pub_text = pub.text
    assert seed_base["farmer_user"].phone not in pub_text
    assert seed_base["farmer_user"].name not in pub_text
    for item in pub.json()["items"]:
        assert set(item.keys()) == {
            "short_code",
            "village_name",
            "service_name",
            "requested_date",
            "rank",
            "approx_wait_hours",
            "reason",
            "starvation_guard",
            "override",
        }

    # Farmer my-position shows ONLY caller's own bookings
    mp = client.get("/api/v1/fairqueue/my-position", headers=farmer_hdr)
    assert mp.status_code == 200
    caller_booking_ids = {str(b.id) for b in bookings if b.farmer_id == seed_base["farmer"].id}
    assert {i["booking_id"] for i in mp.json()} == caller_booking_ids


def test_allocate_next_dry_run_and_real_decisions(client, db_session, seed_base):
    _bookings, _farmers = _setup_20_bookings(db_session, seed_base)
    owner_hdr = auth_header(seed_base["tokens"]["owner"])

    # Dry run writes zero decisions and schedules nothing
    dry = client.post(
        "/api/v1/fairqueue/allocate-next",
        headers=owner_hdr,
        json={
            "service_id": str(seed_base["services"]["rotavator"].id),
            "max_bookings": 20,
            "dry_run": True,
        },
    )
    assert dry.status_code == 200
    assert dry.json()["dry_run"] is True
    assert db_session.query(FairQueueDecision).count() == 0

    # Real run schedules bookings through existing scheduler and logs decisions
    real = client.post(
        "/api/v1/fairqueue/allocate-next",
        headers=owner_hdr,
        json={
            "service_id": str(seed_base["services"]["rotavator"].id),
            "max_bookings": 20,
            "dry_run": False,
        },
    )
    assert real.status_code == 200
    assert real.json()["scheduled_count"] >= 1
    assert db_session.query(FairQueueDecision).count() == 20

    decs = client.get("/api/v1/fairqueue/decisions", headers=owner_hdr)
    assert decs.status_code == 200
    assert decs.json()["total"] == 20


def test_fifo_strategy_fallback_check():
    strat = FIFOQueueStrategy()
    assert strat.name == "fifo"
    default_s = build_default_strategies()
    assert default_s.queue.name in {"fairqueue", "fifo"}

    # Sanity-check pure score helper import
    now = datetime.now(UTC)
    inp = BookingInputs("x", now, 60, None, 0, False, 0, 0.0)
    total, *_ = score_booking(inp, FairQueueParams(), FairQueueWeights(), now)
    assert 0.0 <= total <= 1.0
