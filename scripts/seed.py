"""Seed script for Dharti Agri Rentals.

Usage:
    python -m scripts.seed --demo    # 20 farmers, full fleet/tools/villages/services
    python -m scripts.seed --season  # 1,200 farmers, full fleet/tools/villages/services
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

# 40 plausible villages around Indore, MP (approximate coordinates and bigha factors)
INDORE_VILLAGES: list[tuple[str, str, str, str, str]] = [
    ("Sanwer", "Indore", "22.977600", "75.829200", "0.6250"),
    ("Depalpur", "Indore", "22.851100", "75.545300", "0.6250"),
    ("Hatod", "Indore", "22.796600", "75.736400", "0.6250"),
    ("Mhow", "Indore", "22.552500", "75.756500", "0.6250"),
    ("Rau", "Indore", "22.633100", "75.815200", "0.6250"),
    ("Betma", "Indore", "22.690400", "75.614300", "0.6000"),
    ("Simrol", "Indore", "22.521000", "75.908000", "0.6250"),
    ("Kampel", "Indore", "22.671000", "76.002000", "0.6250"),
    ("Kshipra", "Indore", "22.845000", "75.981000", "0.6250"),
    ("Pithampur", "Dhar", "22.601200", "75.696800", "0.5800"),
    ("Dharampuri", "Indore", "22.820000", "75.790000", "0.6250"),
    ("Ajnod", "Indore", "23.021000", "75.741000", "0.6250"),
    ("Chandrawatiganj", "Indore", "22.976000", "75.709000", "0.6250"),
    ("Dharmakund", "Indore", "22.912000", "75.845000", "0.6250"),
    ("Mangliya", "Indore", "22.801000", "75.932000", "0.6250"),
    ("Khudel", "Indore", "22.692000", "76.038000", "0.6250"),
    ("Double Chowki", "Indore", "22.648000", "76.091000", "0.6250"),
    ("Badgonda", "Indore", "22.512000", "75.724000", "0.6000"),
    ("Manpur", "Indore", "22.433000", "75.619000", "0.6000"),
    ("Gautampura", "Indore", "22.989000", "75.524000", "0.6250"),
    ("Chambal", "Indore", "22.885000", "75.589000", "0.6250"),
    ("Rangwasa", "Indore", "22.681000", "75.774000", "0.6250"),
    ("Tejaji Nagar", "Indore", "22.652000", "75.899000", "0.6250"),
    ("Lasudiya", "Indore", "22.778000", "75.908000", "0.6250"),
    ("Palda", "Indore", "22.699000", "75.901000", "0.6250"),
    ("Bardari", "Indore", "22.852000", "75.845000", "0.6250"),
    ("Dhabli", "Indore", "22.752000", "75.961000", "0.6250"),
    ("Paliya", "Indore", "22.828000", "75.714000", "0.6250"),
    ("Dakacha", "Indore", "22.881000", "75.926000", "0.6250"),
    ("Jamli", "Indore", "22.567000", "75.712000", "0.6000"),
    ("Kajlana", "Indore", "22.931000", "75.769000", "0.6250"),
    ("Kudana", "Indore", "22.961000", "75.884000", "0.6250"),
    ("Tillor Khurd", "Indore", "22.605000", "75.964000", "0.6250"),
    ("Tillor Buzurg", "Indore", "22.618000", "75.982000", "0.6250"),
    ("Gokulpur", "Indore", "22.905000", "75.641000", "0.6250"),
    ("Atawada", "Indore", "22.874000", "75.502000", "0.6000"),
    ("Ujjaini", "Dewas", "22.741000", "76.098000", "0.6500"),
    ("Barlai", "Indore", "22.838000", "75.969000", "0.6250"),
    ("Bicholi", "Indore", "22.705000", "75.944000", "0.6250"),
    ("Harsola", "Indore", "22.575000", "75.822000", "0.6250"),
]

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
        existing = db.scalar(select(User).where(User.email == email))
        if existing is None:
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


def _seed_villages(db: Session) -> list[Village]:
    villages: list[Village] = []
    for name, district, lat, lng, factor in INDORE_VILLAGES:
        v = db.scalar(select(Village).where(Village.name == name, Village.district == district))
        if v is None:
            v = Village(
                name=name,
                district=district,
                lat=Decimal(lat),
                lng=Decimal(lng),
                bigha_to_acre=Decimal(factor),
            )
            db.add(v)
        villages.append(v)
    db.flush()
    return villages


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
    villages: list[Village],
    services: dict[str, Service],
    farmer_count: int,
) -> None:
    rng = random.Random(101)

    g1 = db.scalar(select(FarmerGroup).where(FarmerGroup.name == "Sanwer Sarpanch Group"))
    if g1 is None:
        g1 = FarmerGroup(name="Sanwer Sarpanch Group", village_id=villages[0].id)
        db.add(g1)
        db.flush()
        db.add(
            GroupRate(
                group_id=g1.id,
                service_id=services["tractor_rotavator"].id,
                rate=Decimal("900.00"),
            )
        )
        db.add(
            GroupRate(
                group_id=g1.id,
                service_id=services["combine_harvester"].id,
                rate=Decimal("1850.00"),
            )
        )

    g2 = db.scalar(select(FarmerGroup).where(FarmerGroup.name == "Depalpur Kisan Samuh"))
    if g2 is None:
        g2 = FarmerGroup(name="Depalpur Kisan Samuh", village_id=villages[1].id)
        db.add(g2)
        db.flush()
        db.add(
            GroupRate(
                group_id=g2.id,
                service_id=services["seed_drill"].id,
                rate=Decimal("820.00"),
            )
        )

    db.flush()

    for i in range(1, farmer_count + 1):
        phone = f"+9198261{i:05d}"
        if db.scalar(select(User).where(User.phone == phone)) is not None:
            continue
        name = f"{rng.choice(FIRST_NAMES_HI)} {rng.choice(LAST_NAMES_HI)}"
        village = villages[(i - 1) % len(villages)]
        group_id = g1.id if i <= 8 else (g2.id if 9 <= i <= 16 else None)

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
            created_via="phone" if i % 2 == 0 else "walk_in",
        )
        db.add(farmer)
        db.flush()

        if i == 1 and g1.sarpanch_farmer_id is None:
            g1.sarpanch_farmer_id = farmer.id
        if i == 9 and g2.sarpanch_farmer_id is None:
            g2.sarpanch_farmer_id = farmer.id

        # 1-2 fields per farmer
        num_fields = 1 if i > 5 else 2
        for fidx in range(num_fields):
            use_bigha = (i + fidx) % 2 == 0
            entered_val = Decimal(str(rng.randint(2, 12)))
            unit = "bigha" if use_bigha else "acre"
            area_acres = (
                entered_val * village.bigha_to_acre if use_bigha else entered_val
            ).quantize(Decimal("0.0001"))
            crop = "soybean" if (i + fidx) % 2 == 0 else "wheat"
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
                note="Initial default FairQueue configuration",
            )
        )
    db.flush()


def seed(mode: str) -> None:
    farmer_count = 20 if mode == "demo" else 1200
    with SessionLocal() as db:
        _seed_staff(db)
        villages = _seed_villages(db)
        services = _seed_services(db)
        _seed_fleet(db)
        _seed_operators(db)
        _seed_groups_and_farmers(db, villages, services, farmer_count)
        _seed_fairqueue_defaults(db, services)
        db.commit()
        from scripts.seed_geo import seed_geo

        geo_summary = seed_geo(db, source="haversine", rebuild=True)
    print(f"Seed complete (mode={mode}, target_farmers={farmer_count}).")
    print(f"Geo seed: {geo_summary}")
    print(
        "Staff logins: owner@dharti.test / manager@dharti.test / mechanic@dharti.test (Passw0rd!)"
    )
    print("Operator OTP login: +919826000001 (DEV_FIXED_OTP=123456)")
    print("Farmer OTP login:   +919826100001 (DEV_FIXED_OTP=123456)")


def main() -> None:
    parser = argparse.ArgumentParser(description="Seed Dharti Agri Rentals database")
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--demo", action="store_true", help="Seed 20 farmers + full fleet")
    group.add_argument("--season", action="store_true", help="Seed 1,200 farmers + full fleet")
    args = parser.parse_args()
    seed("demo" if args.demo else "season")


if __name__ == "__main__":
    main()
