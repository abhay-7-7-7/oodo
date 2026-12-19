"""Export real demo data (or deterministic offline snapshot from geo_static.json) for MSW mocks.

Usage:
    python -m scripts.export_demo_snapshot [--output frontend/src/mocks/snapshot.json] [--offline]
"""

from __future__ import annotations

import argparse
import json
import random
from datetime import UTC, date, datetime, time, timedelta
from decimal import Decimal
from pathlib import Path
from typing import Any
from uuid import NAMESPACE_URL, UUID, uuid5

from app.algorithms.dijkstra import all_pairs
from app.algorithms.graph import WeightedGraph
from app.modules.geo.static_loader import load_static_geo

ROOT = Path(__file__).resolve().parent.parent
DEFAULT_OUT = ROOT / "frontend" / "src" / "mocks" / "snapshot.json"

ROAD_TYPE_FACTORS = {
    "kachha": 1.5,
    "village_road": 1.2,
    "district_road": 1.0,
    "state_highway": 0.8,
}
BASE_SPEED_KMPH = 18.0


def _det_id(kind: str, key: str) -> str:
    return str(uuid5(NAMESPACE_URL, f"dharti:{kind}:{key}"))


def _build_offline_snapshot(seed: int = 42) -> dict[str, Any]:
    geo = load_static_geo()
    rng = random.Random(seed)
    now_iso = datetime(2026, 12, 19, 4, 30, 0, tzinfo=UTC).isoformat()
    today = date(2026, 12, 19)

    depot_id = _det_id("village", "depot")
    nodes: list[dict[str, Any]] = [
        {
            "id": depot_id,
            "code": "depot",
            "name": geo.depot.name,
            "district": geo.depot.district,
            "lat": geo.depot.lat,
            "lng": geo.depot.lng,
            "bigha_to_acre": "0.4000",
            "is_depot": True,
        }
    ]
    id_by_code = {"depot": depot_id}
    for vn in geo.villages:
        vid = _det_id("village", vn.code)
        id_by_code[vn.code] = vid
        nodes.append(
            {
                "id": vid,
                "code": vn.code,
                "name": vn.name,
                "district": vn.district,
                "lat": vn.lat,
                "lng": vn.lng,
                "bigha_to_acre": f"{Decimal(str(vn.bigha_to_acre)):.4f}",
                "is_depot": False,
            }
        )

    # Roads + graph for matrix
    g = WeightedGraph()
    node_meta = {n["id"]: n for n in nodes}
    for n in nodes:
        g.add_node(n["id"])
    roads: list[dict[str, Any]] = []
    for idx, r in enumerate(geo.roads, start=1):
        a_id = id_by_code[r.from_code]
        b_id = id_by_code[r.to_code]
        rf = ROAD_TYPE_FACTORS.get(r.road_type, 1.0)
        eff_mins = round((r.distance_km / BASE_SPEED_KMPH) * 60.0 * rf * r.condition_factor, 2)
        g.add_edge(a_id, b_id, eff_mins)
        roads.append(
            {
                "id": _det_id("road", f"{r.from_code}-{r.to_code}-{idx}"),
                "village_a_id": a_id,
                "village_b_id": b_id,
                "a_code": r.from_code,
                "b_code": r.to_code,
                "distance_km": round(r.distance_km, 3),
                "road_type": r.road_type,
                "condition_factor": r.condition_factor,
                "note": r.note,
                "base_minutes": eff_mins,
                "effective_minutes": eff_mins,
                "is_active": True,
            }
        )

    dist_map, _prev_map = all_pairs(g)
    ordered_nodes = sorted(nodes, key=lambda n: (0 if not n["is_depot"] else 1, n["name"]))
    matrix = [
        [round(dist_map[(u["id"], v["id"])], 2) for v in ordered_nodes] for u in ordered_nodes
    ]

    # Services
    service_defs = [
        (
            "tractor_rotavator",
            "Tractor + Rotavator",
            "hour",
            "1000.00",
            "1.00",
            True,
            [["tractor", 1], ["rotavator", 1]],
        ),
        (
            "seed_drill",
            "Seed Drill",
            "acre",
            "900.00",
            "2.00",
            True,
            [["tractor", 1], ["seed_drill", 1]],
        ),
        (
            "combine_harvester",
            "Combine Harvester",
            "acre",
            "2000.00",
            "2.50",
            True,
            [["combine_harvester", 1]],
        ),
        (
            "straw_reaper",
            "Straw Reaper",
            "acre",
            "800.00",
            "2.00",
            True,
            [["tractor", 1], ["straw_reaper", 1]],
        ),
        ("small_tools", "Small Tools (Sprayer / Pump)", "day", "300.00", "1.00", False, []),
    ]
    services = [
        {
            "id": _det_id("service", code),
            "code": code,
            "name": name,
            "billing_basis": basis,
            "rate": rate,
            "throughput_acres_per_hour": thr,
            "needs_operator": needs_op,
            "active": True,
            "requirements": [{"machine_type": mt, "qty": q} for mt, q in reqs],
        }
        for code, name, basis, rate, thr, needs_op, reqs in service_defs
    ]

    # Machines with exact seed_fleet_positions distribution
    from scripts.seed_fleet_positions import compute_fleet_assignment

    class _MockMachine:
        def __init__(self, code: str, mtype: str, eng: str, interval: str, last: str) -> None:
            self.id = _det_id("machine", code)
            self.code = code
            self.type = mtype
            self.status = "available"
            self.engine_hours = eng
            self.service_interval_hours = interval
            self.last_service_at_hours = last
            self.current_village_id = depot_id

    raw_machines: list[_MockMachine] = []
    for prefix, mtype, count, interval in [
        ("TR", "tractor", 8, "250.00"),
        ("RT", "rotavator", 8, "200.00"),
        ("SD", "seed_drill", 5, "150.00"),
        ("CH", "combine_harvester", 2, "200.00"),
        ("SR", "straw_reaper", 2, "150.00"),
    ]:
        for i in range(1, count + 1):
            eng = rng.randint(80, 900)
            last = max(0, eng - rng.randint(20, 210))
            raw_machines.append(
                _MockMachine(f"{prefix}-{i:02d}", mtype, f"{eng:.2f}", interval, f"{last:.2f}")
            )

    village_id_by_name = {n["name"]: n["id"] for n in nodes if not n["is_depot"]}
    assignments = compute_fleet_assignment(
        raw_machines,  # type: ignore[arg-type]
        depot_id=depot_id,
        village_id_by_name=village_id_by_name,
        seed=seed,
    )
    machines: list[dict[str, Any]] = []
    for m, vid, st, note in assignments:
        vmeta = node_meta[str(vid)]
        machines.append(
            {
                "id": m.id,
                "code": m.code,
                "type": m.type,
                "status": st,
                "engine_hours": m.engine_hours,
                "service_interval_hours": m.service_interval_hours,
                "last_service_at_hours": m.last_service_at_hours,
                "current_village_id": str(vid),
                "current_village_name": vmeta["name"],
                "location_note": note,
                "location_updated_at": now_iso,
            }
        )

    # 28 demo farmers across the 7 static villages
    first_hi = ["रामेश", "सुरेश", "महेश", "दिनेश", "राजेश", "गणेश", "कमलेश", "अशोक", "सीता", "गीता"]
    last_hi = ["पटेल", "पाटीदार", "शर्मा", "वर्मा", "चौहान", "यादव", "परमार", "सोलंकी"]
    groups = [
        {
            "id": _det_id("group", "sanwer"),
            "name": "Sanwer Kisan Samuh",
            "village_id": id_by_code["sanwer"],
        },
        {
            "id": _det_id("group", "depalpur"),
            "name": "Depalpur Krishak Mandal",
            "village_id": id_by_code["depalpur"],
        },
    ]
    farmers: list[dict[str, Any]] = []
    fields: list[dict[str, Any]] = []
    f_seq = 0
    for vn in geo.villages:
        vid = id_by_code[vn.code]
        for _ in range(vn.demo_farmers):
            f_seq += 1
            fid = _det_id("farmer", f"{f_seq}")
            gid = (
                groups[0]["id"]
                if vn.code == "sanwer"
                else (groups[1]["id"] if vn.code == "depalpur" else None)
            )
            farmers.append(
                {
                    "id": fid,
                    "user_id": _det_id("user", f"farmer-{f_seq}"),
                    "name": f"{rng.choice(first_hi)} {rng.choice(last_hi)}",
                    "phone": f"+9198261{f_seq:05d}",
                    "village_id": vid,
                    "village_name": vn.name,
                    "group_id": gid,
                    "created_via": "phone" if f_seq % 2 == 0 else "walk_in",
                }
            )
            area_val = Decimal(str(rng.randint(2, 10)))
            use_bigha = f_seq % 2 == 0
            acres = (area_val * Decimal(str(vn.bigha_to_acre)) if use_bigha else area_val).quantize(
                Decimal("0.0001")
            )
            fields.append(
                {
                    "id": _det_id("field", f"{f_seq}-1"),
                    "farmer_id": fid,
                    "village_id": vid,
                    "name": "खेत 1",
                    "area_acres": str(acres),
                    "entered_value": f"{area_val:.4f}",
                    "entered_unit": "bigha" if use_bigha else "acre",
                    "crop": "soybean" if f_seq % 2 == 0 else "wheat",
                }
            )

    # Seed 8 bookings & 2 invoices for realistic initial state
    bookings: list[dict[str, Any]] = []
    invoices: list[dict[str, Any]] = []
    for i in range(8):
        fr = farmers[i * 3 % len(farmers)]
        fl = next(x for x in fields if x["farmer_id"] == fr["id"])
        svc = services[i % 4]
        status = [
            "requested",
            "requested",
            "requested",
            "scheduled",
            "scheduled",
            "in_progress",
            "completed",
            "verified",
        ][i]
        bookings.append(
            {
                "id": _det_id("booking", str(i + 1)),
                "farmer_id": fr["id"],
                "farmer_name": fr["name"],
                "field_id": fl["id"],
                "village_id": fl["village_id"],
                "village_name": fr["village_name"],
                "service_id": svc["id"],
                "service_name": svc["name"],
                "group_id": fr["group_id"],
                "source": "phone",
                "requested_date": (today + timedelta(days=i % 3)).isoformat(),
                "area_acres": fl["area_acres"],
                "est_duration_minutes": 120,
                "status": status,
                "created_at": now_iso,
            }
        )
    for i in range(3):
        fr = farmers[i]
        sub = Decimal(["3500.00", "10800.00", "20000.00"][i])
        paid = Decimal(["1000.00", "0.00", "20000.00"][i])
        bal = sub - paid
        invoices.append(
            {
                "id": _det_id("invoice", str(i + 1)),
                "number": f"DH-2026-{i + 1:06d}",
                "farmer_id": fr["id"],
                "village_id": fr["village_id"],
                "source_type": "job",
                "status": "partially_paid"
                if 0 < paid < sub
                else ("paid" if bal == 0 else "issued"),
                "subtotal": f"{sub:.2f}",
                "tax": "0.00",
                "total": f"{sub:.2f}",
                "paid": f"{paid:.2f}",
                "balance": f"{bal:.2f}",
                "issued_at": now_iso,
                "due_date": (today + timedelta(days=7)).isoformat(),
            }
        )

    return {
        "source": "offline_static_seed",
        "generated_at": now_iso,
        "graph_version": 1,
        "depot_id": depot_id,
        "villages": nodes,
        "roads": roads,
        "matrix_node_ids": [n["id"] for n in ordered_nodes],
        "matrix": matrix,
        "services": services,
        "machines": machines,
        "groups": groups,
        "farmers": farmers,
        "fields": fields,
        "bookings": bookings,
        "invoices": invoices,
    }


def _build_db_snapshot() -> dict[str, Any]:
    from app.core.database import SessionLocal
    from app.modules.auth.models import User
    from app.modules.billing.models import Invoice
    from app.modules.bookings.models import Booking
    from app.modules.fleet.models import Machine
    from app.modules.geo.models import VillageRoad
    from app.modules.geo.service import get_geo_meta, get_travel_matrix
    from app.modules.master.models import Farmer, FarmerGroup, Field, Service, Village
    from sqlalchemy import select

    with SessionLocal() as db:
        meta = get_geo_meta(db)
        tm = get_travel_matrix(db, machine_type="tractor")
        villages = list(db.scalars(select(Village).order_by(Village.name.asc())).all())
        vmap = {v.id: v for v in villages}
        roads = list(db.scalars(select(VillageRoad)).all())
        services = list(db.scalars(select(Service)).all())
        machines = list(db.scalars(select(Machine).order_by(Machine.code.asc())).all())
        groups = list(db.scalars(select(FarmerGroup)).all())
        farmers = list(db.scalars(select(Farmer)).all())
        users = {u.id: u for u in db.scalars(select(User)).all()}
        fields = list(db.scalars(select(Field)).all())
        bookings = list(
            db.scalars(select(Booking).order_by(Booking.created_at.desc()).limit(50)).all()
        )
        invoices = list(
            db.scalars(select(Invoice).order_by(Invoice.issued_at.desc()).limit(50)).all()
        )

        def _s(v: Any) -> str | None:
            if v is None:
                return None
            if isinstance(v, UUID):
                return str(v)
            if isinstance(v, (datetime, date, time)):
                return v.isoformat()
            return str(v)

        depot = next((v for v in villages if v.is_depot), None)
        return {
            "source": "live_db",
            "generated_at": datetime.now(UTC).isoformat(),
            "graph_version": meta.graph_version,
            "depot_id": _s(depot.id) if depot else None,
            "villages": [
                {
                    "id": _s(v.id),
                    "name": v.name,
                    "district": v.district,
                    "lat": float(v.lat),
                    "lng": float(v.lng),
                    "bigha_to_acre": str(v.bigha_to_acre),
                    "is_depot": bool(v.is_depot),
                }
                for v in villages
            ],
            "roads": [
                {
                    "id": _s(r.id),
                    "village_a_id": _s(r.village_a_id),
                    "village_b_id": _s(r.village_b_id),
                    "distance_km": float(r.distance_km),
                    "road_type": r.road_type,
                    "condition_factor": float(r.condition_factor),
                    "note": r.note,
                    "is_active": bool(r.is_active),
                }
                for r in roads
            ],
            "matrix_node_ids": [_s(n.id) for n in tm.villages],
            "matrix": tm.matrix,
            "services": [
                {
                    "id": _s(s.id),
                    "code": s.code,
                    "name": s.name,
                    "billing_basis": s.billing_basis,
                    "rate": f"{s.rate:.2f}",
                    "throughput_acres_per_hour": str(s.throughput_acres_per_hour),
                    "needs_operator": bool(s.needs_operator),
                    "active": bool(s.active),
                }
                for s in services
            ],
            "machines": [
                {
                    "id": _s(m.id),
                    "code": m.code,
                    "type": m.type,
                    "status": m.status,
                    "engine_hours": str(m.engine_hours),
                    "service_interval_hours": str(m.service_interval_hours),
                    "last_service_at_hours": str(m.last_service_at_hours),
                    "current_village_id": _s(m.current_village_id),
                    "current_village_name": vmap[m.current_village_id].name
                    if m.current_village_id in vmap
                    else None,
                    "location_note": m.location_note,
                    "location_updated_at": _s(m.location_updated_at),
                }
                for m in machines
            ],
            "groups": [
                {"id": _s(g.id), "name": g.name, "village_id": _s(g.village_id)} for g in groups
            ],
            "farmers": [
                {
                    "id": _s(f.id),
                    "user_id": _s(f.user_id),
                    "name": users[f.user_id].name if f.user_id in users else "",
                    "phone": users[f.user_id].phone if f.user_id in users else "",
                    "village_id": _s(f.village_id),
                    "village_name": vmap[f.village_id].name if f.village_id in vmap else "",
                    "group_id": _s(f.group_id),
                    "created_via": f.created_via,
                }
                for f in farmers
            ],
            "fields": [
                {
                    "id": _s(fl.id),
                    "farmer_id": _s(fl.farmer_id),
                    "village_id": _s(fl.village_id),
                    "name": fl.name,
                    "area_acres": str(fl.area_acres),
                    "entered_value": str(fl.entered_value),
                    "entered_unit": fl.entered_unit,
                    "crop": fl.crop,
                }
                for fl in fields
            ],
            "bookings": [
                {
                    "id": _s(b.id),
                    "farmer_id": _s(b.farmer_id),
                    "field_id": _s(b.field_id),
                    "service_id": _s(b.service_id),
                    "group_id": _s(b.group_id),
                    "source": b.source,
                    "requested_date": _s(b.requested_date),
                    "area_acres": str(b.area_acres),
                    "est_duration_minutes": b.est_duration_minutes,
                    "status": b.status,
                    "created_at": _s(b.created_at),
                }
                for b in bookings
            ],
            "invoices": [
                {
                    "id": _s(inv.id),
                    "number": inv.number,
                    "farmer_id": _s(inv.farmer_id),
                    "source_type": inv.source_type,
                    "status": inv.status,
                    "subtotal": f"{inv.subtotal:.2f}",
                    "tax": f"{inv.tax:.2f}",
                    "total": f"{inv.total:.2f}",
                    "paid": f"{inv.paid:.2f}",
                    "balance": f"{inv.balance:.2f}",
                    "issued_at": _s(inv.issued_at),
                    "due_date": _s(inv.due_date),
                }
                for inv in invoices
            ],
        }


def main() -> None:
    parser = argparse.ArgumentParser(description="Export demo snapshot JSON for frontend MSW mocks")
    parser.add_argument("--output", type=Path, default=DEFAULT_OUT)
    parser.add_argument(
        "--offline", action="store_true", help="Build from static geo JSON without DB"
    )
    args = parser.parse_args()

    if args.offline:
        data = _build_offline_snapshot()
    else:
        try:
            data = _build_db_snapshot()
        except Exception as exc:
            print(
                f"DB unavailable ({type(exc).__name__}); falling back to offline static snapshot."
            )
            data = _build_offline_snapshot()

    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(
        f"Wrote {args.output} (source={data['source']}, villages={len(data['villages'])}, machines={len(data['machines'])}, farmers={len(data['farmers'])})"
    )


if __name__ == "__main__":
    main()
