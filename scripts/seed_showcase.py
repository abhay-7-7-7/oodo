"""Deterministic showcase dataset for live hiring-judge demos (seed 7).

Usage:
    python -m scripts.seed_showcase
    make showcase
"""

from __future__ import annotations

import argparse
import io
import random
from datetime import date, datetime, time, timedelta
from decimal import Decimal
from typing import Any
from uuid import UUID

import app.models  # noqa: F401
from app.core.database import SessionLocal
from app.core.security import hash_password
from app.core.strategies import build_default_strategies
from app.core.time_utils import get_business_tz, now_utc, today_business
from app.modules.activity.models import ActivityEvent
from app.modules.agripulse.models import (
    AgriPulseRule,
    AgriPulseSetting,
    RainfallScenario,
)
from app.modules.agripulse.schemas import SimulationStartRequest
from app.modules.agripulse.service import advance_simulation, start_simulation
from app.modules.auth.models import User, UserRole
from app.modules.billing.models import Invoice, InvoiceLine, Payment
from app.modules.billing.service import NO_GST_NOTE, next_invoice_number
from app.modules.bookings.models import Booking
from app.modules.bookings.schemas import BookingCreate, BookingScheduleRequest
from app.modules.bookings.service import create_booking_internal, schedule_booking
from app.modules.fieldproof.schemas import AmendFieldsIn, JobAmendRequest
from app.modules.fieldproof.service import amend_job_record, compute_anchor, upload_evidence
from app.modules.fleet.models import (
    Breakdown,
    Machine,
    Operator,
    OperatorLeave,
    ServiceLog,
    ServiceLogPart,
    SparePart,
    ToolItem,
)
from app.modules.jobs.models import Job
from app.modules.jobs.schemas import (
    JobCompleteRequest,
    JobConfirmRequest,
    JobDowntimeCreate,
    JobStartRequest,
)
from app.modules.jobs.service import add_downtime, complete_job, confirm_job, start_job
from app.modules.master.models import (
    Farmer,
    FarmerGroup,
    Field,
    GroupRate,
    Village,
)
from app.modules.money.models import Expense, Loan, LoanPayment, Subsidy
from app.modules.notifications.models import AuditLog, Notification
from app.modules.tools.models import ToolRental
from PIL import Image, ImageDraw
from sqlalchemy import select
from sqlalchemy.orm import Session

from scripts.seed_agripulse import BUILT_IN_SCENARIOS, DEFAULT_AGRIPULSE_SETTINGS
from scripts.seed_fleet_positions import compute_fleet_assignment
from scripts.seed_geo import seed_geo_static

SHOWCASE_VERSION = "2026.12.showcase.1"
SHOWCASE_SEED = 7
MONSOON_SHOWCASE_SCENARIO_SEED = 1  # Depalpur, Gautampura & Betma cross 100mm strictly on Day 5

EXTRA_FIRST_NAMES = [
    "रामेश्वर",
    "सुरेश",
    "महेश",
    "दिनेश",
    "राजेश",
    "गणेश",
    "कमलेश",
    "अशोक",
    "विजय",
    "अनिल",
    "सुनील",
    "मनोज",
    "संतोष",
    "प्रदीप",
    "दीपक",
    "मुकेश",
    "गोपाल",
    "श्याम",
    "हरि",
    "नारायण",
    "लक्ष्मण",
    "बबलू",
    "सीता",
    "गीता",
    "रेखा",
    "कविता",
    "लता",
    "आशा",
    "कमला",
    "पुष्पा",
]

EXTRA_LAST_NAMES = [
    "पटेल",
    "पाटीदार",
    "शर्मा",
    "वर्मा",
    "चौहान",
    "यादव",
    "परमार",
    "सोलंकी",
    "मालवीय",
    "जाट",
    "गुर्जर",
    "राव",
    "ठाकुर",
    "मिश्रा",
]

OPERATOR_SPECS = [
    ("मोहन सिंह (Mohan Singh)", "+919826000001", "depalpur", time(6, 0), time(18, 0)),
    ("दिनेश चौहान (Dinesh Chouhan)", "+919826000002", "sanwer", time(6, 0), time(18, 0)),
    ("रवि पाटीदार", "+919826000003", "rau", time(6, 0), time(18, 0)),
    ("संदीप पटेल", "+919826000004", "hatod", time(6, 0), time(18, 0)),
    ("बंटी मालवीय", "+919826000005", "betma", time(6, 0), time(18, 0)),
    ("राहुल सोलंकी", "+919826000006", "gautampura", time(6, 0), time(18, 0)),
    ("अजय वर्मा", "+919826000007", "mhow", time(6, 0), time(18, 0)),
    ("दीपू जाट", "+919826000008", "sanwer", time(8, 0), time(20, 0)),
    ("पवन यादव", "+919826000009", "depalpur", time(8, 0), time(20, 0)),
    ("नरेश गुर्जर", "+919826000019", "hatod", time(8, 0), time(20, 0)),
]


def _make_jpeg(label: str, *, color: tuple[int, int, int] = (72, 128, 88)) -> bytes:
    img = Image.new("RGB", (320, 200), color=color)
    draw = ImageDraw.Draw(img)
    draw.rectangle([12, 12, 308, 188], outline=(245, 240, 225), width=3)
    draw.text((24, 84), f"Dharti Showcase\n{label}", fill=(250, 248, 240))
    buf = io.BytesIO()
    img.save(buf, format="JPEG", quality=80)
    return buf.getvalue()


def _ist_dt(day: date, hour: int, minute: int = 0) -> datetime:
    return datetime.combine(day, time(hour, minute), tzinfo=get_business_tz()).astimezone(
        now_utc().tzinfo
    )


def seed_showcase_db(db: Session) -> dict[str, Any]:
    """Populate the complete relative-dated showcase dataset into an empty/clean DB."""
    if db.scalar(select(User).where(User.email == "owner@dharti.test")) is not None:
        return {"skipped": True, "reason": "already_seeded"}

    rng = random.Random(SHOWCASE_SEED)
    strategies = build_default_strategies()
    today = today_business()
    now = now_utc()
    pw_hash = hash_password("Passw0rd!")

    # 1. Geography (7 villages + 1 depot)
    seed_geo_static(db, rebuild=False)
    all_villages = list(db.scalars(select(Village)).all())
    depot = next(v for v in all_villages if v.is_depot)
    villages_by_code = {v.name.lower(): v for v in all_villages if not v.is_depot}
    village_id_by_name = {v.name: v.id for v in all_villages if not v.is_depot}

    # 2. Staff personas
    owner = User(
        role=UserRole.OWNER.value,
        name="Vikram Joshi",
        phone="+919826000000",
        email="owner@dharti.test",
        password_hash=pw_hash,
        language="en",
        is_active=True,
    )
    manager = User(
        role=UserRole.MANAGER.value,
        name="Anita Sharma",
        phone="+919826000010",
        email="manager@dharti.test",
        password_hash=pw_hash,
        language="en",
        is_active=True,
    )
    mechanic = User(
        role=UserRole.MECHANIC.value,
        name="Rakesh Yadav",
        phone="+919826000020",
        email="mechanic@dharti.test",
        password_hash=pw_hash,
        language="hi",
        is_active=True,
    )
    db.add_all([owner, manager, mechanic])
    db.flush()

    # 3. Services
    from scripts.seed import _seed_fairqueue_defaults, _seed_services

    services = _seed_services(db)
    _seed_fairqueue_defaults(db, services)

    # 4. Fleet (25 machines, 30 sprayers, 10 pumps, 8 spare parts with 2 below reorder)
    fleet_specs = [
        ("TR", "tractor", 8, Decimal("250.00")),
        ("RT", "rotavator", 8, Decimal("200.00")),
        ("SD", "seed_drill", 5, Decimal("150.00")),
        ("CH", "combine_harvester", 2, Decimal("200.00")),
        ("SR", "straw_reaper", 2, Decimal("150.00")),
    ]
    machines: list[Machine] = []
    for prefix, mtype, count, interval in fleet_specs:
        for i in range(1, count + 1):
            code = f"{prefix}-{i:02d}"
            eng = Decimal(str(rng.randint(120, 880)))
            last = max(Decimal("0.00"), eng - Decimal(str(rng.randint(25, 160))))
            m = Machine(
                code=code,
                type=mtype,
                status="available",
                engine_hours=eng,
                service_interval_hours=interval,
                last_service_at_hours=last,
                purchase_date=today - timedelta(days=rng.randint(220, 900)),
                current_village_id=depot.id,
            )
            machines.append(m)
            db.add(m)
    db.flush()

    assignments = compute_fleet_assignment(
        machines,
        depot_id=depot.id,
        village_id_by_name=village_id_by_name,
        seed=SHOWCASE_SEED,
    )
    for machine, vid, st, note in assignments:
        machine.current_village_id = vid
        machine.status = st
        machine.location_note = note
        machine.location_updated_at = now - timedelta(hours=rng.randint(2, 24))

    machines_by_code = {m.code: m for m in machines}
    # Ensure TR-01 is available & positioned at Rau for tomorrow's infeasible-travel demo; 1 broken (RT-08)
    machines_by_code["TR-01"].status = "available"
    machines_by_code["TR-01"].current_village_id = villages_by_code["rau"].id
    machines_by_code["TR-01"].location_note = "Deployed at Rau"
    machines_by_code["RT-08"].status = "broken"
    machines_by_code["RT-08"].location_note = "Gearbox bearing damage (reported)"
    # Ensure SD-02 is ~12 hours away from service due (crosses inside rain window)
    sd2 = machines_by_code["SD-02"]
    sd2.last_service_at_hours = Decimal("300.00")
    sd2.service_interval_hours = Decimal("150.00")
    sd2.engine_hours = Decimal("438.00")

    tools: list[ToolItem] = []
    for i in range(1, 31):
        tools.append(
            ToolItem(code=f"SP-{i:02d}", type="sprayer", condition="good", status="in_store")
        )
    for i in range(1, 11):
        tools.append(ToolItem(code=f"WP-{i:02d}", type="pump", condition="good", status="in_store"))
    db.add_all(tools)

    parts_data = [
        ("Engine Oil Filter", "SP-OIL-01", 20, 5),
        ("Rotavator Blade Set", "RT-BLD-01", 16, 4),
        ("Fuel Filter", "FL-FLT-01", 18, 5),
        ("Hydraulic Seal Kit", "HY-SLK-01", 1, 3),  # below reorder
        ("Seed Drill Furrow Opener", "SD-FRW-01", 12, 4),
        ("Combine Harvester Knife", "CH-KNF-01", 2, 5),  # below reorder
        ("Clutch Plate Assembly", "CL-PLT-01", 6, 2),
        ("Air Filter Element", "AR-FLT-01", 14, 4),
    ]
    spare_parts = [
        SparePart(name=nm, sku=sku, qty_on_hand=qty, reorder_level=rl)
        for nm, sku, qty, rl in parts_data
    ]
    db.add_all(spare_parts)
    db.flush()

    # 5. Operators (10, with home villages and 1 on leave tomorrow)
    skill_sets = [
        ["tractor", "rotavator", "seed_drill", "straw_reaper", "combine_harvester"],
        ["tractor", "rotavator", "seed_drill", "straw_reaper"],
        ["tractor", "rotavator", "seed_drill"],
        ["tractor", "rotavator", "straw_reaper"],
        ["tractor", "rotavator", "combine_harvester"],
    ]
    operators: list[Operator] = []
    op_users: list[User] = []
    for op_name, phone, _home_slug, _s_start, _s_end in OPERATOR_SPECS:
        u = User(
            role=UserRole.OPERATOR.value,
            name=op_name,
            phone=phone,
            language="hi",
            is_active=True,
        )
        op_users.append(u)
        db.add(u)
    db.flush()
    for idx, (u, (_nm, _ph, home_slug, s_start, s_end)) in enumerate(
        zip(op_users, OPERATOR_SPECS, strict=True)
    ):
        op = Operator(
            user_id=u.id,
            skills=skill_sets[idx % len(skill_sets)],
            hourly_rate=Decimal("160.00") if idx % 2 == 0 else Decimal("180.00"),
            shift_start=s_start,
            shift_end=s_end,
            works_days=[0, 1, 2, 3, 4, 5, 6],
            is_active=True,
            home_village_id=villages_by_code[home_slug].id,
        )
        operators.append(op)
        db.add(op)
    db.flush()

    # Operator #10 on leave tomorrow
    tomorrow = today + timedelta(days=1)
    db.add(
        OperatorLeave(
            operator_id=operators[-1].id,
            leave_from=_ist_dt(tomorrow, 0, 0),
            leave_to=_ist_dt(tomorrow, 23, 59),
            reason="Family ceremony",
        )
    )

    # 6. Farmer groups & 70 farmers (weighted towards Sanwer & Depalpur)
    g_sanwer = FarmerGroup(
        name="Sanwer Kisan Samuh",
        village_id=villages_by_code["sanwer"].id,
    )
    g_depalpur = FarmerGroup(
        name="Depalpur Krishak Mandal",
        village_id=villages_by_code["depalpur"].id,
    )
    db.add_all([g_sanwer, g_depalpur])
    db.flush()
    db.add_all(
        [
            GroupRate(
                group_id=g_sanwer.id,
                service_id=services["tractor_rotavator"].id,
                rate=Decimal("900.00"),
            ),
            GroupRate(
                group_id=g_sanwer.id,
                service_id=services["combine_harvester"].id,
                rate=Decimal("1850.00"),
            ),
            GroupRate(
                group_id=g_depalpur.id,
                service_id=services["seed_drill"].id,
                rate=Decimal("820.00"),
            ),
        ]
    )

    # Named showcase farmer personas first
    persona_specs = [
        # (key, name, phone, village_slug, group_obj, crop, entered_val, unit)
        (
            "ramesh",
            "रमेश पटेल (Ramesh Patel)",
            "+919826100001",
            "depalpur",
            None,
            "soybean",
            Decimal("5.0000"),
            "bigha",
        ),
        (
            "kailash",
            "कैलाश वर्मा (Kailash Verma)",
            "+919826100002",
            "sanwer",
            g_sanwer,
            "soybean",
            Decimal("8.0000"),
            "bigha",
        ),
        (
            "sunita",
            "सुनीता बाई (Sunita Bai)",
            "+919826100003",
            "gautampura",
            None,
            "soybean",
            Decimal("6.0000"),
            "bigha",
        ),
        (
            "bhanwar",
            "भंवर सिंह (Bhanwar Singh)",
            "+919826100004",
            "mhow",
            None,
            "wheat",
            Decimal("4.5000"),
            "acre",
        ),
        (
            "meena",
            "मीना देवी (Meena Devi)",
            "+919826100005",
            "hatod",
            None,
            "soybean",
            Decimal("7.0000"),
            "bigha",
        ),
    ]

    farmers_by_key: dict[str, Farmer] = {}
    fields_by_farmer: dict[UUID, list[Field]] = {}
    farmer_users: list[User] = []
    farmers_list: list[Farmer] = []

    # Build 65 additional farmers weighted to Sanwer (17) and Depalpur (15)
    village_quota = [
        ("sanwer", 17),
        ("depalpur", 15),
        ("hatod", 9),
        ("gautampura", 7),
        ("betma", 7),
        ("rau", 5),
        ("mhow", 5),
    ]
    all_specs: list[tuple[str | None, str, str, str, FarmerGroup | None, str, Decimal, str]] = list(
        persona_specs
    )
    seq = 6
    sanwer_group_members = 1  # Kailash already counted
    depalpur_group_members = 0
    for vslug, cnt in village_quota:
        for _ in range(cnt):
            phone = f"+9198261{seq:05d}"
            nm = f"{rng.choice(EXTRA_FIRST_NAMES)} {rng.choice(EXTRA_LAST_NAMES)}"
            grp: FarmerGroup | None = None
            if vslug == "sanwer" and sanwer_group_members < 8:
                grp = g_sanwer
                sanwer_group_members += 1
            elif vslug == "depalpur" and depalpur_group_members < 6:
                grp = g_depalpur
                depalpur_group_members += 1
            crop = "soybean" if seq % 3 != 0 else "wheat"
            use_bigha = seq % 2 == 0
            val = Decimal(str(rng.randint(3, 12)))
            unit = "bigha" if use_bigha else "acre"
            all_specs.append((None, nm, phone, vslug, grp, crop, val, unit))
            seq += 1

    for _key, nm, phone, _vslug, _grp, _crop, _val, _unit in all_specs:
        fu = User(
            role=UserRole.FARMER.value,
            name=nm,
            phone=phone,
            language="hi",
            is_active=True,
        )
        farmer_users.append(fu)
        db.add(fu)
    db.flush()

    for idx, (fu, (_key, _nm, _phone, vslug, grp, _crop, _val, _unit)) in enumerate(
        zip(farmer_users, all_specs, strict=True)
    ):
        v = villages_by_code[vslug]
        fr = Farmer(
            user_id=fu.id,
            village_id=v.id,
            group_id=grp.id if grp else None,
            created_via="app" if idx % 3 == 0 else ("phone" if idx % 3 == 1 else "walk_in"),
        )
        farmers_list.append(fr)
        db.add(fr)
    db.flush()

    for idx, (fr, (key, _nm, _phone, vslug, _grp, crop, val, unit)) in enumerate(
        zip(farmers_list, all_specs, strict=True)
    ):
        v = villages_by_code[vslug]
        if key:
            farmers_by_key[key] = fr
        area_ac = (val * v.bigha_to_acre if unit == "bigha" else val).quantize(Decimal("0.0001"))
        fl = Field(
            farmer_id=fr.id,
            village_id=v.id,
            name="मुख्य खेत (Main Plot)" if key else f"खेत {idx + 1}",
            area_acres=area_ac,
            entered_value=val.quantize(Decimal("0.0001")),
            entered_unit=unit,
            crop=crop,
            lat=v.lat + Decimal(str(round(rng.uniform(-0.005, 0.005), 6))),
            lng=v.lng + Decimal(str(round(rng.uniform(-0.005, 0.005), 6))),
        )
        db.add(fl)
        fields_by_farmer.setdefault(fr.id, []).append(fl)
    db.flush()

    g_sanwer.sarpanch_farmer_id = farmers_by_key["kailash"].id
    g_depalpur.sarpanch_farmer_id = next(
        fr.id for fr in farmers_list if fr.group_id == g_depalpur.id
    )
    db.flush()

    # 7. 12 FieldProof completed/verified jobs (relative days -6 to -1) using real services
    ramesh = farmers_by_key["ramesh"]
    kailash = farmers_by_key["kailash"]
    sunita = farmers_by_key["sunita"]
    bhanwar = farmers_by_key["bhanwar"]
    meena = farmers_by_key["meena"]
    sanwer_group_farmers = [fr for fr in farmers_list if fr.group_id == g_sanwer.id]
    other_farmers = [
        fr
        for fr in farmers_list
        if fr.id not in {ramesh.id, kailash.id, sunita.id, bhanwar.id, meena.id}
    ]

    fp_machine_pools = {
        "tractor": [
            m
            for m in machines
            if m.type == "tractor" and m.code not in {"TR-01", "TR-02"} and m.status == "available"
        ],
        "rotavator": [m for m in machines if m.type == "rotavator" and m.status == "available"],
        "seed_drill": [m for m in machines if m.type == "seed_drill" and m.status == "available"],
        "combine_harvester": [
            m for m in machines if m.type == "combine_harvester" and m.status == "available"
        ],
        "straw_reaper": [
            m for m in machines if m.type == "straw_reaper" and m.status == "available"
        ],
    }

    dup_bytes = _make_jpeg("DUPLICATE_FIELD_EVIDENCE", color=(180, 90, 60))
    fp_specs = [
        # (tag, farmer, svc_code, day_off, hour, start_meter, confirm_mode)
        ("sunita_v1", sunita, "tractor_rotavator", -6, 8, Decimal("100.00"), "confirm"),
        ("sunita_v2", sunita, "seed_drill", -5, 10, Decimal("200.00"), "confirm"),
        (
            "clean_verified",
            other_farmers[0],
            "tractor_rotavator",
            -4,
            8,
            Decimal("110.00"),
            "confirm",
        ),
        (
            "stuck_downtime",
            other_farmers[1],
            "tractor_rotavator",
            -4,
            13,
            Decimal("120.00"),
            "confirm",
        ),
        ("seed_drill_acres", other_farmers[2], "seed_drill", -3, 8, Decimal("210.00"), "confirm"),
        (
            "gps_boundary",
            other_farmers[3],
            "tractor_rotavator",
            -3,
            12,
            Decimal("310.00"),
            "confirm",
        ),
        ("photo_dup_orig", other_farmers[4], "seed_drill", -2, 8, Decimal("220.00"), "confirm"),
        ("photo_dup_review", other_farmers[5], "seed_drill", -2, 12, Decimal("225.00"), "confirm"),
        ("meter_gap", other_farmers[6], "tractor_rotavator", -2, 15, Decimal("450.00"), "none"),
        ("amended_stale", other_farmers[7], "tractor_rotavator", -1, 8, Decimal("510.00"), "amend"),
        (
            "disputed_job",
            other_farmers[8],
            "combine_harvester",
            -1,
            12,
            Decimal("610.00"),
            "dispute",
        ),
        ("sunita_unconfirmed", sunita, "tractor_rotavator", -1, 15, Decimal("140.00"), "none"),
    ]

    fp_jobs: list[Job] = []
    for idx, (tag, fr, svc_code, doff, hr, sm, mode) in enumerate(fp_specs):
        fl = fields_by_farmer[fr.id][0]
        svc = services[svc_code]
        op = operators[2 + (idx % 6)]
        b = create_booking_internal(
            db,
            BookingCreate(
                farmer_id=fr.id,
                field_id=fl.id,
                service_id=svc.id,
                group_id=fr.group_id,
                source="showcase_seed",
                requested_date=today + timedelta(days=doff),
                notes=f"Showcase FieldProof #{idx + 1} ({tag})",
            ),
            actor=owner,
            strategies=strategies,
            commit=False,
        )
        m_ids = [
            fp_machine_pools[req.machine_type][idx % len(fp_machine_pools[req.machine_type])].id
            for req in svc.requirements
        ]
        sched = schedule_booking(
            db,
            b.id,
            BookingScheduleRequest(
                start=_ist_dt(today + timedelta(days=doff), hr, 0),
                machine_ids=m_ids,
                operator_id=op.id,
            ),
            owner,
            strategies,
        )
        job = db.get(Job, sched.job_id)
        assert job is not None
        start_job(
            db,
            job.id,
            JobStartRequest(
                start_meter=sm,
                gps={
                    "lat": float(fl.lat or 22.85),
                    "lng": float(fl.lng or 75.54),
                    "accuracy_m": 9.0,
                },
            ),
            owner,
            strategies=strategies,
        )
        if tag == "stuck_downtime":
            add_downtime(
                db,
                job.id,
                JobDowntimeCreate(
                    minutes=30, reason="stuck", note="Wet black soil patch", billable=False
                ),
                owner,
            )
        p_bytes = dup_bytes if "photo_dup" in tag else _make_jpeg(tag)
        ev = upload_evidence(
            db,
            job_id=job.id,
            category="field_after",
            filename=f"{tag}.jpg",
            mime="image/jpeg",
            content=p_bytes,
            actor=owner,
            strategies=strategies,
            gps_lat=fl.lat or Decimal("22.8518"),
            gps_lng=fl.lng or Decimal("75.5424"),
            gps_accuracy_m=Decimal("10.0"),
        )
        boundary = (
            [
                {"lat": float(fl.lat or 22.85), "lng": float(fl.lng or 75.54)},
                {
                    "lat": float(fl.lat or 22.85),
                    "lng": float((fl.lng or Decimal("75.54")) + Decimal("0.0015")),
                },
                {
                    "lat": float((fl.lat or Decimal("22.85")) + Decimal("0.0012")),
                    "lng": float((fl.lng or Decimal("75.54")) + Decimal("0.0015")),
                },
                {
                    "lat": float((fl.lat or Decimal("22.85")) + Decimal("0.0012")),
                    "lng": float(fl.lng or 75.54),
                },
            ]
            if tag == "gps_boundary"
            else None
        )
        complete_job(
            db,
            job.id,
            JobCompleteRequest(
                end_meter=sm + Decimal("2.40"),
                area_done_acres=fl.area_acres,
                gps_end={
                    "lat": float(fl.lat or 22.85),
                    "lng": float(fl.lng or 75.54),
                    "accuracy_m": 10.0,
                },
                boundary_points=boundary,
                evidence_ids=[ev.id],
                client_record_id=f"showcase-{tag}",
            ),
            owner,
            strategies,
        )
        f_user = db.get(User, fr.user_id)
        assert f_user is not None
        if mode == "confirm":
            confirm_job(
                db,
                job.id,
                JobConfirmRequest(accept=True, farmer_note="Work verified"),
                owner,
                strategies,
            )
        elif mode == "amend":
            confirm_job(db, job.id, JobConfirmRequest(accept=True), f_user, strategies)
            amend_job_record(
                db,
                job_id=job.id,
                payload=JobAmendRequest(
                    fields=AmendFieldsIn(end_meter=sm + Decimal("2.75")),
                    reason="Corrected reading from hour-meter photograph",
                ),
                actor=owner,
                strategies=strategies,
            )
        elif mode == "dispute":
            confirm_job(
                db,
                job.id,
                JobConfirmRequest(accept=False, farmer_note="Corner edge strip missed"),
                f_user,
                strategies,
            )
        fp_jobs.append(job)

    compute_anchor(db, today, owner, strategies)

    # 8. 1 IN_PROGRESS job (Mohan Singh, +919826000001, Depalpur)
    mohan_op = operators[0]
    in_prog_fr = other_farmers[9]
    in_prog_fl = fields_by_farmer[in_prog_fr.id][0]
    b_prog = create_booking_internal(
        db,
        BookingCreate(
            farmer_id=in_prog_fr.id,
            field_id=in_prog_fl.id,
            service_id=services["tractor_rotavator"].id,
            source="app",
            requested_date=today,
            notes="Showcase live in-progress job (Mohan Singh)",
        ),
        actor=owner,
        strategies=strategies,
        commit=False,
    )
    sched_prog = schedule_booking(
        db,
        b_prog.id,
        BookingScheduleRequest(
            start=_ist_dt(today, 8, 30),
            machine_ids=[machines_by_code["TR-02"].id, machines_by_code["RT-02"].id],
            operator_id=mohan_op.id,
        ),
        owner,
        strategies,
    )
    start_job(
        db,
        sched_prog.job_id,
        JobStartRequest(
            start_meter=Decimal("410.00"),
            gps={
                "lat": float(in_prog_fl.lat or 22.85),
                "lng": float(in_prog_fl.lng or 75.54),
                "accuracy_m": 11.0,
            },
        ),
        op_users[0],
        strategies=strategies,
    )

    # 9. 14 SCHEDULED bookings across today and tomorrow (including TR-01 Rau job ending 10:00 tomorrow)
    rau_farmers = [fr for fr in other_farmers if fr.village_id == villages_by_code["rau"].id]
    rau_fr = rau_farmers[0] if rau_farmers else other_farmers[10]
    rau_fl = fields_by_farmer[rau_fr.id][0]
    # Make sure rau_fl duration is 120 min (2.0 ac on tractor_rotavator = 120 min -> 08:00 to 10:00 tomorrow!)
    rau_fl.area_acres = Decimal("2.0000")
    rau_fl.entered_value = Decimal("2.0000")
    rau_fl.entered_unit = "acre"
    db.flush()

    b_rau_tr1 = create_booking_internal(
        db,
        BookingCreate(
            farmer_id=rau_fr.id,
            field_id=rau_fl.id,
            service_id=services["tractor_rotavator"].id,
            source="phone",
            requested_date=tomorrow,
            notes="TR-01 Rau morning job ending 10:00 tomorrow (GeoRoute conflict setup)",
        ),
        actor=owner,
        strategies=strategies,
        commit=False,
    )
    schedule_booking(
        db,
        b_rau_tr1.id,
        BookingScheduleRequest(
            start=_ist_dt(tomorrow, 8, 0),
            machine_ids=[machines_by_code["TR-01"].id, machines_by_code["RT-01"].id],
            operator_id=operators[1].id,  # Dinesh Chouhan
        ),
        owner,
        strategies,
    )

    # Re-pin TR-01 location back to Rau (schedule_booking keeps location; make sure current_village_id is Rau)
    machines_by_code["TR-01"].current_village_id = villages_by_code["rau"].id

    # 13 more scheduled bookings staggered across today and tomorrow
    sched_slots = [
        (today, 12, "TR-03", "RT-03", operators[2], "tractor_rotavator"),
        (today, 15, "TR-04", "RT-04", operators[3], "tractor_rotavator"),
        (today, 12, "TR-05", "SD-01", operators[4], "seed_drill"),
        (today, 15, "TR-06", "SD-03", operators[5], "seed_drill"),
        (today, 13, "CH-01", None, operators[6], "combine_harvester"),
        (tomorrow, 7, "TR-03", "RT-03", operators[2], "tractor_rotavator"),
        (tomorrow, 11, "TR-04", "RT-04", operators[3], "tractor_rotavator"),
        (tomorrow, 15, "TR-05", "RT-05", operators[4], "tractor_rotavator"),
        (tomorrow, 8, "TR-06", "SD-01", operators[5], "seed_drill"),
        (tomorrow, 13, "TR-07", "SD-03", operators[6], "seed_drill"),
        (tomorrow, 9, "CH-01", None, operators[7], "combine_harvester"),
        (tomorrow, 14, "TR-07", "SR-01", operators[8], "straw_reaper"),
        (tomorrow, 16, "TR-02", "SD-04", operators[0], "seed_drill"),
    ]
    for s_idx, (s_day, s_hr, tr_code, imp_code, op_obj, svc_code) in enumerate(sched_slots):
        fr = other_farmers[11 + s_idx]
        fl = fields_by_farmer[fr.id][0]
        # Keep slot under ~90 min so afternoon slots never overlap
        fl.area_acres = Decimal("1.5000")
        db.flush()
        b_s = create_booking_internal(
            db,
            BookingCreate(
                farmer_id=fr.id,
                field_id=fl.id,
                service_id=services[svc_code].id,
                source="phone",
                requested_date=s_day,
                notes=f"Scheduled demo slot #{s_idx + 2}",
            ),
            actor=owner,
            strategies=strategies,
            commit=False,
        )
        m_ids = [machines_by_code[tr_code].id] + (
            [machines_by_code[imp_code].id] if imp_code else []
        )
        schedule_booking(
            db,
            b_s.id,
            BookingScheduleRequest(
                start=_ist_dt(s_day, s_hr, 0),
                machine_ids=m_ids,
                operator_id=op_obj.id,
            ),
            owner,
            strategies,
        )

    # 10. 9 historical completed/cancelled bookings (total -> 12+1+14+9+19 = 55)
    for h_idx in range(9):
        fr = other_farmers[24 + h_idx]
        fl = fields_by_farmer[fr.id][0]
        st = "cancelled" if h_idx < 3 else "verified"
        db.add(
            Booking(
                farmer_id=fr.id,
                field_id=fl.id,
                service_id=services["tractor_rotavator"].id,
                group_id=fr.group_id,
                source="walk_in",
                requested_date=today - timedelta(days=7 + h_idx),
                area_acres=fl.area_acres,
                est_duration_minutes=90,
                status=st,
                notes=f"Historical {st} showcase booking #{h_idx + 1}",
                created_by=owner.id,
                created_at=now - timedelta(days=8 + h_idx),
            )
        )
    db.flush()

    # 11. 19 PENDING (requested) bookings with deliberate FairQueue spread
    pending_bookings: list[Booking] = []
    # 11a. 8 Sanwer Kisan Samuh group batch (seed_drill -> activates G >= 5!)
    for idx_g, fr_g in enumerate(sanwer_group_farmers[:8]):
        fl_g = fields_by_farmer[fr_g.id][0]
        b_g = Booking(
            farmer_id=fr_g.id,
            field_id=fl_g.id,
            service_id=services["seed_drill"].id,
            group_id=g_sanwer.id,
            source="phone",
            requested_date=today + timedelta(days=1),
            deadline=now + timedelta(days=4),
            area_acres=fl_g.area_acres,
            est_duration_minutes=strategies.duration.estimate_minutes(
                fl_g.area_acres, services["seed_drill"].throughput_acres_per_hour
            ),
            status="requested",
            notes=f"Sanwer Kisan Samuh group batch #{idx_g + 1}",
            created_by=manager.id,
            created_at=now - timedelta(hours=12 + idx_g),
        )
        pending_bookings.append(b_g)

    # 11b. 1 at-risk deadline booking (deadline in 2 hours -> U=1.0, at_risk=True)
    at_risk_fr = other_farmers[34]
    at_risk_fl = fields_by_farmer[at_risk_fr.id][0]
    pending_bookings.append(
        Booking(
            farmer_id=at_risk_fr.id,
            field_id=at_risk_fl.id,
            service_id=services["seed_drill"].id,
            group_id=at_risk_fr.group_id,
            source="app",
            requested_date=today,
            deadline=now + timedelta(hours=2),
            area_acres=at_risk_fl.area_acres,
            est_duration_minutes=90,
            status="requested",
            notes="Urgent sowing window closing tonight (at_risk)",
            created_by=owner.id,
            created_at=now - timedelta(hours=18),
        )
    )

    # 11c. 1 waiting ~90 hours (near starvation guard 96h)
    wait90_fr = other_farmers[35]
    wait90_fl = fields_by_farmer[wait90_fr.id][0]
    pending_bookings.append(
        Booking(
            farmer_id=wait90_fr.id,
            field_id=wait90_fl.id,
            service_id=services["tractor_rotavator"].id,
            group_id=wait90_fr.group_id,
            source="call",
            requested_date=today,
            deadline=now + timedelta(days=3),
            area_acres=wait90_fl.area_acres,
            est_duration_minutes=90,
            status="requested",
            notes="Waiting 90 hours — near starvation guard",
            created_by=owner.id,
            created_at=now - timedelta(hours=90),
        )
    )

    # 11d. 1 Mhow pending booking for tomorrow 10:15 (ready-made infeasible travel with TR-01 at Rau till 10:00)
    mhow_farmers = [
        fr
        for fr in farmers_list
        if fr.village_id == villages_by_code["mhow"].id and fr.id != bhanwar.id
    ]
    mhow_fr = mhow_farmers[0] if mhow_farmers else bhanwar
    mhow_fl = fields_by_farmer[mhow_fr.id][0]
    pending_bookings.append(
        Booking(
            farmer_id=mhow_fr.id,
            field_id=mhow_fl.id,
            service_id=services["tractor_rotavator"].id,
            source="phone",
            requested_date=tomorrow,
            preferred_window_start=_ist_dt(tomorrow, 10, 15),
            preferred_window_end=_ist_dt(tomorrow, 12, 0),
            deadline=now + timedelta(days=3),
            area_acres=Decimal("1.5000"),
            est_duration_minutes=90,
            status="requested",
            notes="Mhow 10:15 tomorrow (GeoRoute infeasible travel test vs TR-01 at Rau till 10:00)",
            created_by=owner.id,
            created_at=now - timedelta(hours=10),
        )
    )

    # 11e. 8 more varied pending bookings across Depalpur, Hatod, Gautampura, Betma, Rau
    extra_pending_pool = [
        (fr, fields_by_farmer[fr.id][0])
        for fr in other_farmers[36:]
        if fr.village_id != villages_by_code["sanwer"].id
    ][:8]
    for p_idx, (fr_p, fl_p) in enumerate(extra_pending_pool):
        svc_code = "seed_drill" if p_idx % 2 == 0 else "tractor_rotavator"
        pending_bookings.append(
            Booking(
                farmer_id=fr_p.id,
                field_id=fl_p.id,
                service_id=services[svc_code].id,
                group_id=fr_p.group_id,
                source="whatsapp_text" if p_idx % 2 == 0 else "app",
                requested_date=today + timedelta(days=(p_idx % 2) + 1),
                deadline=now + timedelta(days=2 + (p_idx % 4)),
                area_acres=fl_p.area_acres,
                est_duration_minutes=90,
                status="requested",
                notes=f"Pending FairQueue showcase booking #{p_idx + 1}",
                created_by=manager.id,
                created_at=now - timedelta(hours=6 + p_idx * 5),
            )
        )
    db.add_all(pending_bookings)
    db.flush()

    # 12. AgriPulse: active Monsoon onset simulation on Day 4 (seed=1 -> Depalpur, Gautampura, Betma cross on Day 5!)
    for key, val, is_assump in DEFAULT_AGRIPULSE_SETTINGS:
        db.add(AgriPulseSetting(key=key, value=val, is_assumption=is_assump, updated_at=now))
    db.add(
        AgriPulseSetting(
            key="showcase_version", value=SHOWCASE_VERSION, is_assumption=False, updated_at=now
        )
    )
    db.add(
        AgriPulseSetting(
            key="showcase_seeded_at", value=now.isoformat(), is_assumption=False, updated_at=now
        )
    )

    r_soy = AgriPulseRule(
        name="Soybean Seed Drill Monsoon Onset",
        rule_type="rainfall_cumulative",
        crop="soybean",
        service_id=services["seed_drill"].id,
        threshold_mm=Decimal("100.0"),
        demand_window_days=5,
        adoption_rate=Decimal("0.60"),
        daily_profile=[0.30, 0.30, 0.20, 0.12, 0.08],
        active=True,
    )
    r_wheat = AgriPulseRule(
        name="Wheat Combine Harvest Window",
        rule_type="calendar_window",
        crop="wheat",
        service_id=services["combine_harvester"].id,
        calendar_start_md="03-10",
        calendar_length_days=25,
        demand_window_days=25,
        adoption_rate=Decimal("0.90"),
        daily_profile=[round(1.0 / 25, 4)] * 25,
        follow_up_service_id=services["straw_reaper"].id,
        follow_up_area_pct=Decimal("0.80"),
        active=True,
    )
    db.add_all([r_soy, r_wheat])
    scenarios_objs: list[RainfallScenario] = []
    for nm, desc, defn in BUILT_IN_SCENARIOS:
        sc = RainfallScenario(name=nm, description=desc, definition=defn, built_in=True)
        scenarios_objs.append(sc)
        db.add(sc)
    db.flush()

    monsoon_sc = next(sc for sc in scenarios_objs if sc.name == "Monsoon onset")
    start_simulation(
        db,
        SimulationStartRequest(
            scenario_id=monsoon_sc.id,
            sim_start_date=today - timedelta(days=3),
            seed=MONSOON_SHOWCASE_SCENARIO_SEED,
        ),
        owner,
        strategies,
    )
    advance_simulation(db, days=3, actor=owner, strategies=strategies)

    # 13. Billing & Money (~25 total invoices across paid, partial, 0-30, 31-90, 90+ overdue buckets + Bhanwar Singh)
    existing_inv_count = db.query(Invoice).count()
    target_new_invoices = max(18, 25 - existing_inv_count)
    extra_invoices: list[Invoice] = []
    extra_payments: list[Payment] = []

    inv_templates = [
        # (farmer, amount, status, days_ago_issued, overdue_days, paid_fraction, promised_in_days)
        (bhanwar, Decimal("4500.00"), "issued", 48, 41, Decimal("0"), 2),  # 31-90 overdue
        (
            bhanwar,
            Decimal("3200.00"),
            "partially_paid",
            105,
            98,
            Decimal("0.25"),
            None,
        ),  # 90+ overdue
        (meena, Decimal("1800.00"), "issued", 22, 15, Decimal("0"), 4),  # 0-30 overdue
    ]
    for k in range(target_new_invoices - len(inv_templates)):
        fr_i = other_farmers[k % len(other_farmers)]
        amt = Decimal(str(1200 + (k % 6) * 650)) + Decimal("0.00")
        bucket = k % 5
        if bucket == 0:
            inv_templates.append((fr_i, amt, "paid", 20 + k, 0, Decimal("1"), None))
        elif bucket == 1:
            inv_templates.append((fr_i, amt, "partially_paid", 25, 18, Decimal("0.5"), 3))
        elif bucket == 2:
            inv_templates.append((fr_i, amt, "issued", 21, 14, Decimal("0"), None))
        elif bucket == 3:
            inv_templates.append((fr_i, amt, "issued", 55, 48, Decimal("0"), 5))
        else:
            inv_templates.append((fr_i, amt, "issued", 110, 102, Decimal("0"), None))

    for idx_i, (fr_i, amt, st, issued_ago, ov_days, paid_frac, prom_days) in enumerate(
        inv_templates
    ):
        paid_amt = (amt * paid_frac).quantize(Decimal("0.01"))
        bal_amt = (amt - paid_amt).quantize(Decimal("0.01"))
        issued_dt = now - timedelta(days=issued_ago)
        due_dt = (today - timedelta(days=ov_days)) if ov_days > 0 else (today + timedelta(days=5))
        inv = Invoice(
            number=next_invoice_number(db),
            farmer_id=fr_i.id,
            source_type="manual",
            source_id=None,
            status=st,
            subtotal=amt,
            tax=Decimal("0.00"),
            total=amt,
            paid=paid_amt,
            balance=bal_amt,
            issued_at=issued_dt,
            due_date=due_dt,
            promised_date=(today + timedelta(days=prom_days)) if prom_days else None,
            note=NO_GST_NOTE,
        )
        inv.lines.append(
            InvoiceLine(
                description="Farm machinery hire service",
                qty=Decimal("1.00"),
                unit="job",
                rate=amt,
                amount=amt,
            )
        )
        extra_invoices.append(inv)
        db.add(inv)
        if paid_amt > Decimal("0.00"):
            extra_payments.append(
                Payment(
                    invoice_id=inv.id,
                    farmer_id=fr_i.id,
                    amount=paid_amt,
                    method="upi" if idx_i % 2 == 0 else "cash",
                    reference=f"UPI-{SHOWCASE_SEED}{idx_i:04d}" if idx_i % 2 == 0 else None,
                    received_at=issued_dt + timedelta(days=2),
                    received_by=owner.id,
                    is_reversed=False,
                )
            )
    db.add_all(extra_payments)

    # Expenses, Loan + EMIs, Subsidy (filed)
    db.add_all(
        [
            Expense(
                category="diesel",
                machine_id=machines_by_code["TR-01"].id,
                amount=Decimal("6400.00"),
                date=today - timedelta(days=2),
                note="Diesel tank fill at Rau pump",
            ),
            Expense(
                category="maintenance",
                machine_id=machines_by_code["TR-02"].id,
                amount=Decimal("3850.00"),
                date=today - timedelta(days=4),
                note="Hydraulic oil & filter service",
            ),
            Expense(
                category="operator_pay",
                amount=Decimal("12500.00"),
                date=today - timedelta(days=1),
                note="Weekly operator advance",
            ),
            Expense(
                category="spare_parts",
                amount=Decimal("4200.00"),
                date=today - timedelta(days=6),
                note="Rotavator blades & oil filters",
            ),
        ]
    )
    loan = Loan(
        machine_id=machines_by_code["CH-01"].id,
        lender="Madhya Pradesh Gramin Bank, Indore",
        principal=Decimal("1400000.00"),
        emi_amount=Decimal("28500.00"),
        due_day=5,
        emis_remaining=36,
    )
    db.add(loan)
    db.flush()
    db.add_all(
        [
            LoanPayment(
                loan_id=loan.id,
                amount=Decimal("28500.00"),
                paid_on=today - timedelta(days=35),
                reference="EMI-MAY-2026",
            ),
            LoanPayment(
                loan_id=loan.id,
                amount=Decimal("28500.00"),
                paid_on=today - timedelta(days=5),
                reference="EMI-JUN-2026",
            ),
        ]
    )
    db.add(
        Subsidy(
            machine_id=machines_by_code["CH-01"].id,
            scheme="SMAM Custom Hiring Centre 40% Grant",
            claim_pct=Decimal("40.00"),
            eligible_amount=Decimal("560000.00"),
            status="filed",
            filed_on=today - timedelta(days=18),
        )
    )

    # 14. Tools: 6 out (2 overdue including Meena Devi in Hatod)
    tool_rental_specs = [
        (tools[0], meena, 6, -2, "Overdue sprayer — Meena Devi (Hatod)"),
        (tools[1], bhanwar, 5, -1, "Overdue sprayer — Bhanwar Singh"),
        (tools[30], other_farmers[12], 3, 2, "Active water pump rental"),
        (tools[31], other_farmers[13], 2, 3, "Active water pump rental"),
        (tools[2], other_farmers[14], 1, 4, "Active battery sprayer"),
        (tools[3], other_farmers[15], 1, 5, "Active battery sprayer"),
    ]
    for item_t, fr_t, out_days_ago, due_offset, note_t in tool_rental_specs:
        item_t.status = "out"
        db.add(
            ToolRental(
                tool_item_id=item_t.id,
                farmer_id=fr_t.id,
                checked_out_at=now - timedelta(days=out_days_ago),
                due_at=now + timedelta(days=due_offset),
                out_condition="good",
                deposit_amount=Decimal("1000.00"),
                notes=note_t,
            )
        )

    # 15. Maintenance: 2 machines with 3+ breakdowns (TR-02, RT-02), others <3, plus service logs
    bd_specs = [
        ("TR-02", 75, "Alternator belt slip", 390),
        ("TR-02", 42, "Coolant hose leak", 402),
        ("TR-02", 14, "Hydraulic relief valve replacement", 408),
        ("RT-02", 68, "Tine flange bolt shear", 140),
        ("RT-02", 34, "Gearbox oil seal seep", 155),
        ("RT-02", 9, "Side chain tensioner jam", 168),
        ("RT-08", 2, "Gearbox bearing damage (currently broken)", 190),
    ]
    for m_code, days_ago, desc, hrs in bd_specs:
        m_obj = machines_by_code[m_code]
        rep_at = now - timedelta(days=days_ago)
        res_at = None if m_code == "RT-08" else (rep_at + timedelta(hours=6))
        db.add(
            Breakdown(
                machine_id=m_obj.id,
                reported_by=mechanic.id,
                mechanic_id=mechanic.id,
                description=desc,
                reported_at=rep_at,
                resolved_at=res_at,
                engine_hours_at_report=Decimal(str(hrs)),
            )
        )
    s_log = ServiceLog(
        machine_id=machines_by_code["TR-02"].id,
        kind="service",
        at_engine_hours=Decimal("380.00"),
        cost=Decimal("2400.00"),
        notes="Periodic oil + filter replacement",
        performed_at=now - timedelta(days=20),
    )
    db.add(s_log)
    db.flush()
    db.add(ServiceLogPart(service_log_id=s_log.id, spare_part_id=spare_parts[0].id, qty_used=1))

    # 16. Ensure ~40 Hindi notifications and ~60 audit logs
    cur_notifs = db.query(Notification).count()
    extra_notifs: list[Notification] = []
    for n_idx in range(max(0, 40 - cur_notifs)):
        fr_n = farmers_list[n_idx % len(farmers_list)]
        extra_notifs.append(
            Notification(
                farmer_id=fr_n.id,
                user_id=fr_n.user_id,
                channel="whatsapp" if n_idx % 2 == 0 else "sms",
                template_key="showcase_advisory",
                language="hi",
                body=f"नमस्ते किसान भाई, धरती एग्री रेंटल्स में सोयाबीन बुवाई बुकिंग खुले हैं (#{n_idx + 1})।",
                status="sent",
                created_at=now - timedelta(hours=n_idx + 1),
            )
        )
    db.add_all(extra_notifs)

    cur_audits = db.query(AuditLog).count()
    extra_audits: list[AuditLog] = []
    for a_idx in range(max(0, 60 - cur_audits)):
        extra_audits.append(
            AuditLog(
                actor_id=owner.id if a_idx % 2 == 0 else manager.id,
                entity="system",
                entity_id=str(machines[a_idx % len(machines)].id),
                action="showcase_check",
                after={"seq": a_idx + 1},
                at=now - timedelta(hours=a_idx + 1),
            )
        )
    db.add_all(extra_audits)

    # 17. Prefill ~24h Activity Feed events across modules
    cur_act = db.query(ActivityEvent).count()
    if cur_act < 20:
        seed_events = [
            (
                "agripulse",
                "info",
                "Monsoon onset simulation on Day 4",
                "मानसून आगमन सिमुलेशन दिन 4 पर",
                "Depalpur at 98.1 mm; forecast warning active",
                "देपालपुर 98.1 मिमी पर; पूर्वानुमान चेतावनी सक्रिय",
                20,
            ),
            (
                "georoute",
                "info",
                "Machine CH-02 deployed at Depalpur",
                "कंबाइन CH-02 देपालपुर में तैनात",
                "Ready for pre-monsoon corridor",
                "केंद्र के बाहर कार्य के लिए तैयार",
                16,
            ),
            (
                "fleet",
                "warning",
                "Low spare-part stock: Hydraulic Seal Kit (1 left)",
                "स्पेयर पार्ट कम: हाइड्रोलिक सील किट (1 शेष)",
                "Below reorder level of 3",
                "रीऑर्डर स्तर 3 से नीचे",
                12,
            ),
            (
                "tools",
                "warning",
                "Tool SP-01 overdue in Hatod (Meena Devi)",
                "औज़ार SP-01 हातोद में विलंबित (मीना देवी)",
                "2 days past due date",
                "वापसी तिथि से 2 दिन अधिक",
                8,
            ),
            (
                "billing",
                "info",
                "Overdue dues reminder queued for Mhow",
                "महू के बकाया बिल का अनुस्मारक भेजा गया",
                "Bhanwar Singh balance pending",
                "भंवर सिंह का बकाया लंबित",
                4,
            ),
        ]
        for mod, sev, ten, thi, den, dhi, hrs_ago in seed_events:
            db.add(
                ActivityEvent(
                    at=now - timedelta(hours=hrs_ago),
                    module=mod,
                    actor_id=owner.id,
                    actor_name=owner.name,
                    title_en=ten,
                    title_hi=thi,
                    detail_en=den,
                    detail_hi=dhi,
                    severity=sev,
                )
            )

    db.commit()
    seed_geo_static(db, rebuild=True)

    return {
        "showcase_version": SHOWCASE_VERSION,
        "villages": len(villages_by_code),
        "farmers": len(farmers_list),
        "machines": len(machines),
        "operators": len(operators),
        "bookings": db.query(Booking).count(),
        "pending_bookings": db.query(Booking).filter(Booking.status == "requested").count(),
        "invoices": db.query(Invoice).count(),
        "notifications": db.query(Notification).count(),
        "audit_logs": db.query(AuditLog).count(),
        "activity_events": db.query(ActivityEvent).count(),
    }


def _print_login_table() -> None:
    print("\n=== Showcase Login Credentials ===")
    print(f"{'Role':<10} {'Name':<30} {'Login / Phone':<24} {'Secret / OTP'}")
    print("-" * 80)
    print(f"{'Owner':<10} {'Vikram Joshi':<30} {'owner@dharti.test':<24} Passw0rd!")
    print(f"{'Manager':<10} {'Anita Sharma':<30} {'manager@dharti.test':<24} Passw0rd!")
    print(f"{'Mechanic':<10} {'Rakesh Yadav':<30} {'mechanic@dharti.test':<24} Passw0rd!")
    print(f"{'Operator':<10} {'Mohan Singh (in-progress)':<30} {'+919826000001':<24} OTP 123456")
    print(f"{'Operator':<10} {'Dinesh Chouhan':<30} {'+919826000002':<24} OTP 123456")
    print(f"{'Farmer':<10} {'Ramesh Patel (Depalpur)':<30} {'+919826100001':<24} OTP 123456")
    print(
        f"{'Farmer':<10} {'Kailash Verma (Sanwer Sarpanch)':<30} {'+919826100002':<24} OTP 123456"
    )
    print(f"{'Farmer':<10} {'Sunita Bai (Gautampura)':<30} {'+919826100003':<24} OTP 123456")
    print(f"{'Farmer':<10} {'Bhanwar Singh (Mhow dues)':<30} {'+919826100004':<24} OTP 123456")
    print(f"{'Farmer':<10} {'Meena Devi (Hatod tool)':<30} {'+919826100005':<24} OTP 123456")


def main() -> None:
    parser = argparse.ArgumentParser(description="Reset domain tables and load showcase dataset")
    parser.add_argument(
        "--no-reset", action="store_true", help="Skip truncating existing domain tables"
    )
    args = parser.parse_args()

    if not args.no_reset:
        from scripts.reset_demo_data import reset_domain_tables

        reset_domain_tables(mode="showcase", yes=True)
    else:
        with SessionLocal() as db:
            summary = seed_showcase_db(db)
            print(f"Showcase seed summary: {summary}")
    _print_login_table()


if __name__ == "__main__":
    main()
