"""Seed script for Dharti Agri Rentals (7 static villages + 1 depot).

Usage:
    python -m scripts.seed --demo    # 28 farmers across the 7 static villages + full fleet
    python -m scripts.seed --season  # 1,200 farmers distributed across the 7 static villages
"""

from __future__ import annotations

import argparse
import random
from datetime import date, time
from decimal import Decimal

import app.models  # noqa: F401
from app.core.database import SessionLocal
from app.core.security import hash_password
from app.modules.auth.models import User, UserRole
from app.modules.fleet.models import Machine, Operator, SparePart, ToolItem
from app.modules.geo.static_loader import load_static_geo
from app.modules.master.models import (
    Farmer,
    FarmerGroup,
    Field,
    GroupRate,
    Service,
    ServiceRequirement,
    Village,
)
from sqlalchemy import select
from sqlalchemy.orm import Session

from scripts.seed_agripulse import seed_agripulse
from scripts.seed_fieldproof_demo import seed_fieldproof_demo
from scripts.seed_fleet_positions import seed_fleet_positions
from scripts.seed_geo import seed_geo_static

FIRST_NAMES_HI = [
    "रामेश",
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
    "मोहन",
    "गोपाल",
    "श्याम",
    "हरि",
    "नारायण",
    "लक्ष्मण",
    "कैलाश",
    "बबलू",
    "सीता",
    "गीता",
    "रेखा",
    "सुनीता",
    "कविता",
    "लता",
    "मीना",
    "आशा",
]

LAST_NAMES_HI = [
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
    "जोशी",
    "मिश्रा",
    "तिवारी",
]

OPERATOR_NAMES = [
    "रवि पाटीदार",
    "विक्रम चौहान",
    "संदीप पटेल",
    "बंटी मालवीय",
    "राहुल सोलंकी",
    "अजय वर्मा",
    "दीपू जाट",
    "पवन यादव",
    "लखन परमार",
    "नरेश गुर्जर",
]


def _seed_staff(db: Session) -> None:
    pw_hash = hash_password("Passw0rd!")
    staff = [
        ("owner@dharti.test", "+919826000000", "धर्ती मालिक (Owner)", UserRole.OWNER.value),
        ("manager@dharti.test", "+919826000010", "धर्ती मैनेजर (Manager)", UserRole.MANAGER.value),
        (
            "mechanic@dharti.test",
            "+919826000020",
            "जगदीश मिस्त्री (Mechanic)",
            UserRole.MECHANIC.value,
        ),
    ]
    for email, phone, name, role in staff:
        if db.scalar(select(User).where(User.email == email)) is None:
            db.add(
                User(
                    role=role,
                    name=name,
                    phone=phone,
                    email=email,
                    password_hash=pw_hash,
                    language="hi",
                    is_active=True,
                )
            )
    db.flush()


def _seed_services(db: Session) -> dict[str, Service]:
    defs = [
        (
            "tractor_rotavator",
            "Tractor + Rotavator",
            "hour",
            Decimal("1000.00"),
            Decimal("1.00"),
            True,
            [("tractor", 1), ("rotavator", 1)],
        ),
        (
            "seed_drill",
            "Seed Drill",
            "acre",
            Decimal("900.00"),
            Decimal("2.00"),
            True,
            [("tractor", 1), ("seed_drill", 1)],
        ),
        (
            "combine_harvester",
            "Combine Harvester",
            "acre",
            Decimal("2000.00"),
            Decimal("2.50"),
            True,
            [("combine_harvester", 1)],
        ),
        (
            "straw_reaper",
            "Straw Reaper",
            "acre",
            Decimal("800.00"),
            Decimal("2.00"),
            True,
            [("tractor", 1), ("straw_reaper", 1)],
        ),
        (
            "small_tools",
            "Small Tools (Sprayer / Pump)",
            "day",
            Decimal("300.00"),
            Decimal("1.00"),
            False,
            [],
        ),
    ]
    out: dict[str, Service] = {}
    for code, name, basis, rate, throughput, needs_op, reqs in defs:
        svc = db.scalar(select(Service).where(Service.code == code))
        if svc is None:
            svc = Service(
                code=code,
                name=name,
                billing_basis=basis,
                rate=rate,
                throughput_acres_per_hour=throughput,
                needs_operator=needs_op,
                active=True,
            )
            for mtype, qty in reqs:
                svc.requirements.append(ServiceRequirement(machine_type=mtype, qty=qty))
            db.add(svc)
        out[code] = svc
    db.flush()
    return out


def _seed_fleet(db: Session) -> None:
    depot = db.scalar(
        select(Village).where(Village.is_depot.is_(True)).order_by(Village.name.asc())
    )
    if depot is None:
        depot = db.scalar(select(Village).order_by(Village.name.asc()))
    default_vid = depot.id if depot is not None else None
    fleet_specs = [
        ("TR", "tractor", 8, Decimal("250.00")),
        ("RT", "rotavator", 8, Decimal("200.00")),
        ("SD", "seed_drill", 5, Decimal("150.00")),
        ("CH", "combine_harvester", 2, Decimal("200.00")),
        ("SR", "straw_reaper", 2, Decimal("150.00")),
    ]
    rng = random.Random(42)
    for prefix, mtype, count, interval in fleet_specs:
        for i in range(1, count + 1):
            code = f"{prefix}-{i:02d}"
            if db.scalar(select(Machine).where(Machine.code == code)) is None:
                eng = Decimal(str(rng.randint(80, 900)))
                last = max(Decimal("0.00"), eng - Decimal(str(rng.randint(20, 210))))
                db.add(
                    Machine(
                        code=code,
                        type=mtype,
                        status="available",
                        engine_hours=eng,
                        service_interval_hours=interval,
                        last_service_at_hours=last,
                        purchase_date=date(2023, rng.randint(1, 12), rng.randint(1, 28)),
                        current_village_id=default_vid,
                    )
                )

    for i in range(1, 31):
        code = f"SP-{i:02d}"
        if db.scalar(select(ToolItem).where(ToolItem.code == code)) is None:
            db.add(ToolItem(code=code, type="sprayer", condition="good", status="in_store"))
    for i in range(1, 11):
        code = f"WP-{i:02d}"
        if db.scalar(select(ToolItem).where(ToolItem.code == code)) is None:
            db.add(ToolItem(code=code, type="pump", condition="good", status="in_store"))

    parts = [
        ("Engine Oil Filter", "SP-OIL-01", 20, 5),
        ("Rotavator Blade Set", "RT-BLD-01", 16, 4),
        ("Fuel Filter", "FL-FLT-01", 18, 5),
        ("Hydraulic Seal Kit", "HY-SLK-01", 10, 3),
    ]
    for name, sku, qty, reorder in parts:
        if db.scalar(select(SparePart).where(SparePart.sku == sku)) is None:
            db.add(SparePart(name=name, sku=sku, qty_on_hand=qty, reorder_level=reorder))
    db.flush()


def _seed_operators(db: Session) -> list[Operator]:
    ops: list[Operator] = []
    skill_sets = [
        ["tractor", "rotavator", "seed_drill", "straw_reaper", "combine_harvester"],
        ["tractor", "rotavator", "seed_drill", "straw_reaper"],
        ["tractor", "rotavator", "seed_drill"],
        ["tractor", "rotavator", "straw_reaper"],
        ["tractor", "rotavator", "combine_harvester"],
    ]
    for idx, name in enumerate(OPERATOR_NAMES):
        phone = f"+9198260000{idx + 1:02d}" if idx > 0 else "+919826000001"
        if idx == 9:
            phone = "+919826000019"
        user = db.scalar(select(User).where(User.phone == phone))
        if user is None:
            user = User(
                role=UserRole.OPERATOR.value,
                name=name,
                phone=phone,
                language="hi",
                is_active=True,
            )
            db.add(user)
            db.flush()
        op = db.scalar(select(Operator).where(Operator.user_id == user.id))
        if op is None:
            shift_start = time(6, 0) if idx < 7 else time(8, 0)
            shift_end = time(18, 0) if idx < 7 else time(20, 0)
            op = Operator(
                user_id=user.id,
                skills=skill_sets[idx % len(skill_sets)],
                hourly_rate=Decimal("150.00") if idx % 2 == 0 else Decimal("175.00"),
                shift_start=shift_start,
                shift_end=shift_end,
                works_days=[0, 1, 2, 3, 4, 5, 6],
                is_active=True,
            )
            db.add(op)
        ops.append(op)
    db.flush()
    return ops


def _seed_groups_and_farmers(
    db: Session,
    services: dict[str, Service],
    mode: str,
) -> int:
    geo = load_static_geo()
    rng = random.Random(101)

    villages_by_code: dict[str, Village] = {}
    for vn in geo.villages:
        row = db.scalar(select(Village).where(Village.name == vn.name))
        if row is not None:
            villages_by_code[vn.code] = row

    sanwer = villages_by_code["sanwer"]
    depalpur = villages_by_code["depalpur"]

    g_sanwer = db.scalar(select(FarmerGroup).where(FarmerGroup.name == "Sanwer Kisan Samuh"))
    if g_sanwer is None:
        g_sanwer = FarmerGroup(name="Sanwer Kisan Samuh", village_id=sanwer.id)
        db.add(g_sanwer)
        db.flush()
        db.add(
            GroupRate(
                group_id=g_sanwer.id,
                service_id=services["tractor_rotavator"].id,
                rate=Decimal("900.00"),
            )
        )
        db.add(
            GroupRate(
                group_id=g_sanwer.id,
                service_id=services["combine_harvester"].id,
                rate=Decimal("1850.00"),
            )
        )

    g_depalpur = db.scalar(select(FarmerGroup).where(FarmerGroup.name == "Depalpur Krishak Mandal"))
    if g_depalpur is None:
        g_depalpur = FarmerGroup(name="Depalpur Krishak Mandal", village_id=depalpur.id)
        db.add(g_depalpur)
        db.flush()
        db.add(
            GroupRate(
                group_id=g_depalpur.id,
                service_id=services["seed_drill"].id,
                rate=Decimal("820.00"),
            )
        )
    db.flush()

    # Exact farmer allocation plan per village
    plan: list[tuple[str, int]] = []
    if mode == "demo":
        for vn in geo.villages:
            plan.append((vn.code, vn.demo_farmers))
    else:
        total_target = 1200
        assigned = 0
        for idx, vn in enumerate(geo.villages):
            if idx == len(geo.villages) - 1:
                cnt = total_target - assigned
            else:
                cnt = round(total_target * vn.season_pct / 100)
                assigned += cnt
            plan.append((vn.code, cnt))

    farmer_seq = 0
    sanwer_assigned = 0
    depalpur_assigned = 0
    for vcode, count in plan:
        village = villages_by_code[vcode]
        for _ in range(count):
            farmer_seq += 1
            phone = f"+9198261{farmer_seq:05d}"
            if db.scalar(select(User).where(User.phone == phone)) is not None:
                continue
            name = f"{rng.choice(FIRST_NAMES_HI)} {rng.choice(LAST_NAMES_HI)}"

            group_id = None
            if vcode == "sanwer" and (mode == "demo" or sanwer_assigned < 8):
                group_id = g_sanwer.id
                sanwer_assigned += 1
            elif vcode == "depalpur" and (mode == "demo" or depalpur_assigned < 6):
                group_id = g_depalpur.id
                depalpur_assigned += 1

            user = User(
                role=UserRole.FARMER.value,
                name=name,
                phone=phone,
                language="hi",
                is_active=True,
            )
            db.add(user)
            db.flush()

            farmer = Farmer(
                user_id=user.id,
                village_id=village.id,
                group_id=group_id,
                created_via="phone" if farmer_seq % 2 == 0 else "walk_in",
            )
            db.add(farmer)
            db.flush()

            if vcode == "sanwer" and g_sanwer.sarpanch_farmer_id is None:
                g_sanwer.sarpanch_farmer_id = farmer.id
            if vcode == "depalpur" and g_depalpur.sarpanch_farmer_id is None:
                g_depalpur.sarpanch_farmer_id = farmer.id

            num_fields = 1 if farmer_seq > 5 else 2
            for fidx in range(num_fields):
                use_bigha = (farmer_seq + fidx) % 2 == 0
                entered_val = Decimal(str(rng.randint(2, 12)))
                unit = "bigha" if use_bigha else "acre"
                area_acres = (
                    entered_val * village.bigha_to_acre if use_bigha else entered_val
                ).quantize(Decimal("0.0001"))
                crop = "soybean" if (farmer_seq + fidx) % 2 == 0 else "wheat"
                db.add(
                    Field(
                        farmer_id=farmer.id,
                        village_id=village.id,
                        name=f"खेत {fidx + 1}",
                        area_acres=area_acres,
                        entered_value=entered_val.quantize(Decimal("0.0001")),
                        entered_unit=unit,
                        crop=crop,
                    )
                )
    db.flush()
    return farmer_seq


def _seed_fairqueue_defaults(db: Session, services: dict[str, Service]) -> None:
    from app.algorithms.fairqueue_scoring import FairQueueParams, FairQueueWeights
    from app.modules.fairqueue.models import CropWindow, FairQueueConfig

    windows = [
        ("soybean", "seed_drill", 5),
        ("wheat", "seed_drill", 7),
        ("soybean", "combine_harvester", 10),
        ("wheat", "combine_harvester", 10),
        ("soybean", "straw_reaper", 10),
        ("wheat", "straw_reaper", 10),
        ("soybean", "tractor_rotavator", 6),
        ("wheat", "tractor_rotavator", 6),
        ("other", "tractor_rotavator", 6),
        ("other", "seed_drill", 7),
        ("other", "combine_harvester", 10),
        ("other", "straw_reaper", 10),
    ]
    for crop, svc_code, days in windows:
        svc = services.get(svc_code)
        if svc is None:
            continue
        exists = db.scalar(
            select(CropWindow).where(CropWindow.crop == crop, CropWindow.service_id == svc.id)
        )
        if exists is None:
            db.add(CropWindow(crop=crop, service_id=svc.id, window_days=days))

    if db.scalar(select(FairQueueConfig).where(FairQueueConfig.is_active.is_(True))) is None:
        db.add(
            FairQueueConfig(
                version=1,
                weights=FairQueueWeights().as_dict(),
                params=FairQueueParams().as_dict(),
                is_active=True,
                note="Initial default FairQueue configuration (D_max=180 for 7-village graph)",
            )
        )
    db.flush()


def seed(mode: str) -> None:
    with SessionLocal() as db:
        _seed_staff(db)
        geo_summary = seed_geo_static(db, rebuild=False)
        services = _seed_services(db)
        _seed_fleet(db)
        _seed_operators(db)
        total_farmers = _seed_groups_and_farmers(db, services, mode)
        _seed_fairqueue_defaults(db, services)
        fleet_summary = seed_fleet_positions(db, seed=42)
        fp_summary = seed_fieldproof_demo(db) if mode == "demo" else {"created_jobs": 0}
        ag_summary = seed_agripulse(db, include_maintenance_history=(mode == "demo"))
        db.commit()
        geo_summary = seed_geo_static(db, rebuild=True)
    print(f"Seed complete (mode={mode}, target_farmers={total_farmers}).")
    print(f"Geo seed: {geo_summary}")
    print(f"Fleet positions: {fleet_summary}")
    print(f"FieldProof seed: {fp_summary}")
    print(f"AgriPulse seed: {ag_summary}")
    print(
        "Staff logins: owner@dharti.test / manager@dharti.test / mechanic@dharti.test (Passw0rd!)"
    )
    print("Operator OTP login: +919826000001 (DEV_FIXED_OTP=123456)")
    print("Farmer OTP login:   +919826100001 (DEV_FIXED_OTP=123456)")


def main() -> None:
    parser = argparse.ArgumentParser(description="Seed Dharti Agri Rentals database")
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--demo", action="store_true", help="Seed 28 farmers across 7 villages")
    group.add_argument("--season", action="store_true", help="Seed 1,200 farmers across 7 villages")
    args = parser.parse_args()
    seed("demo" if args.demo else "season")


if __name__ == "__main__":
    main()
