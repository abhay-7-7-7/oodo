"""GeoRoute end-to-end demo script against the real DB services.

Scenarios:
  (a) Print the 8x8 village-by-village minutes matrix
  (b) Betma -> Mhow: direct kachha edge time vs chosen path via depot and Rau
  (c) TR-01 finishes in Rau at 10:00, booking in Mhow at 10:15 -> 409 TRAVEL_INFEASIBLE,
      then schedule at the suggested earliest feasible time
  (d) rain_multiplier 1.5 turns a feasible booking infeasible; reset afterwards

Usage:
    python -m scripts.georoute_demo
"""

from __future__ import annotations

from datetime import timedelta
from decimal import Decimal

import app.models  # noqa: F401
from app.core.database import SessionLocal
from app.core.exceptions import TravelInfeasibleError
from app.core.strategies import build_default_strategies
from app.core.time_utils import today_business
from app.modules.auth.models import User, UserRole
from app.modules.bookings.models import Booking
from app.modules.bookings.schemas import BookingScheduleRequest
from app.modules.bookings.service import schedule_booking
from app.modules.fleet.models import Machine, Operator
from app.modules.geo.schemas import GeoSettingsUpdate
from app.modules.geo.service import get_matrix_table, get_route, update_geo_settings
from app.modules.master.models import Farmer, Field, Service, Village
from sqlalchemy import select


def main() -> None:
    strategies = build_default_strategies()
    with SessionLocal() as db:
        owner = db.scalar(select(User).where(User.role == UserRole.OWNER.value).limit(1))
        svc = db.scalar(select(Service).where(Service.code == "tractor_rotavator"))
        tr1 = db.scalar(select(Machine).where(Machine.code == "TR-01"))
        rt1 = db.scalar(select(Machine).where(Machine.code == "RT-01"))
        op1 = db.scalar(select(Operator).limit(1))
        farmer = db.scalar(select(Farmer).limit(1))
        by_name = {v.name: v for v in db.scalars(select(Village)).all()}

        if not all([owner, svc, tr1, rt1, op1, farmer]) or "Betma" not in by_name:
            print("Run `python -m scripts.seed --demo` first.")
            return

        # (a) 8x8 minutes matrix
        print("\n=== (a) 8x8 Tractor Minutes Matrix ===")
        mt = get_matrix_table(db, machine_type="tractor")
        header = f"{'From/To':<20}" + "".join(f"{n[:7]:>9}" for n in mt.names)
        print(header)
        print("-" * len(header))
        for row in mt.rows:
            line = f"{row['from'][:19]:<20}" + "".join(
                f"{row[n]:>9.1f}" if row[n] is not None else f"{'inf':>9}" for n in mt.names
            )
            print(line)

        # (b) Betma -> Mhow avoiding kachha
        print("\n=== (b) Betma -> Mhow (Avoids Monsoon-Damaged Kachha Track) ===")
        route = get_route(db, by_name["Betma"].id, by_name["Mhow"].id, machine_type="tractor")
        path_str = " -> ".join(p.name for p in route.path)
        print(f"Chosen path: {path_str} | {route.distance_km:.2f} km | {route.minutes:.2f} min")
        for av in route.avoided_edges:
            savings = av["minutes"] - route.minutes
            print(
                f"Avoided direct {av['road_type']}: {av['from_name']} -> {av['to_name']} "
                f"({av['distance_km']} km, {av['minutes']} min, saves {savings:.2f} min) [{av['note']}]"
            )

        # (c) Rau 10:00 -> Mhow 10:15
        print("\n=== (c) Rau 10:00 -> Mhow 10:15 Travel-Infeasible Scenario ===")
        rdate = today_business() + timedelta(days=7)
        f_rau = Field(
            farmer_id=farmer.id,
            village_id=by_name["Rau"].id,
            name="GeoDemo Rau",
            area_acres=Decimal("1.0000"),
            entered_value=Decimal("1.0000"),
            entered_unit="acre",
            crop="soybean",
        )
        f_mhow = Field(
            farmer_id=farmer.id,
            village_id=by_name["Mhow"].id,
            name="GeoDemo Mhow",
            area_acres=Decimal("1.0000"),
            entered_value=Decimal("1.0000"),
            entered_unit="acre",
            crop="soybean",
        )
        db.add_all([f_rau, f_mhow])
        db.flush()

        b1 = Booking(
            farmer_id=farmer.id,
            field_id=f_rau.id,
            service_id=svc.id,
            source="demo_georoute",
            requested_date=rdate,
            area_acres=Decimal("1.0000"),
            est_duration_minutes=60,
            status="requested",
        )
        b2 = Booking(
            farmer_id=farmer.id,
            field_id=f_mhow.id,
            service_id=svc.id,
            source="demo_georoute",
            requested_date=rdate,
            area_acres=Decimal("1.0000"),
            est_duration_minutes=60,
            status="requested",
        )
        db.add_all([b1, b2])
        db.commit()

        from datetime import datetime

        s1_start = datetime.fromisoformat(f"{rdate.isoformat()}T09:00:00+05:30")
        schedule_booking(
            db,
            b1.id,
            BookingScheduleRequest(
                start=s1_start, machine_ids=[tr1.id, rt1.id], operator_id=op1.id
            ),
            owner,
            strategies,
        )
        print(f"Scheduled TR-01 in Rau: 09:00 -> 10:00 IST (booking {b1.id})")

        s2_bad = datetime.fromisoformat(f"{rdate.isoformat()}T10:15:00+05:30")
        try:
            schedule_booking(
                db,
                b2.id,
                BookingScheduleRequest(
                    start=s2_bad, machine_ids=[tr1.id, rt1.id], operator_id=op1.id
                ),
                owner,
                strategies,
            )
        except TravelInfeasibleError as exc:
            d = exc.details
            print(
                f"Rejected 10:15 IST with {exc.code}: needed={d['needed_minutes']} min, "
                f"available={d['available_minutes']} min, earliest={d['earliest_feasible_start']}"
            )
            print(f"Alternatives suggested: {len(d['alternatives'])}")
            s2_ok = datetime.fromisoformat(d["earliest_feasible_start"])
            schedule_booking(
                db,
                b2.id,
                BookingScheduleRequest(
                    start=s2_ok, machine_ids=[tr1.id, rt1.id], operator_id=op1.id
                ),
                owner,
                strategies,
            )
            print(f"Re-scheduled TR-01 at earliest feasible time: {s2_ok.isoformat()}")

        # (d) Rain multiplier 1.5
        print("\n=== (d) Rain Multiplier 1.5 Impact ===")
        rdate2 = rdate + timedelta(days=1)
        b3 = Booking(
            farmer_id=farmer.id,
            field_id=f_rau.id,
            service_id=svc.id,
            source="demo_georoute",
            requested_date=rdate2,
            area_acres=Decimal("1.0000"),
            est_duration_minutes=60,
            status="requested",
        )
        b4 = Booking(
            farmer_id=farmer.id,
            field_id=f_mhow.id,
            service_id=svc.id,
            source="demo_georoute",
            requested_date=rdate2,
            area_acres=Decimal("1.0000"),
            est_duration_minutes=60,
            status="requested",
        )
        db.add_all([b3, b4])
        db.commit()

        update_geo_settings(db, GeoSettingsUpdate(rain_multiplier=1.5), owner)
        try:
            schedule_booking(
                db,
                b3.id,
                BookingScheduleRequest(
                    start=datetime.fromisoformat(f"{rdate2.isoformat()}T09:00:00+05:30"),
                    machine_ids=[tr1.id, rt1.id],
                    operator_id=op1.id,
                ),
                owner,
                strategies,
            )
            try:
                schedule_booking(
                    db,
                    b4.id,
                    BookingScheduleRequest(
                        start=datetime.fromisoformat(f"{rdate2.isoformat()}T10:45:00+05:30"),
                        machine_ids=[tr1.id, rt1.id],
                        operator_id=op1.id,
                    ),
                    owner,
                    strategies,
                )
            except TravelInfeasibleError as exc:
                print(
                    f"Rain (1.5x) rejected 10:45 IST (45 min gap): "
                    f"needed={exc.details['needed_minutes']} min!"
                )
        finally:
            update_geo_settings(db, GeoSettingsUpdate(rain_multiplier=1.0), owner)
            print("Reset rain_multiplier back to 1.0.")


if __name__ == "__main__":
    main()
