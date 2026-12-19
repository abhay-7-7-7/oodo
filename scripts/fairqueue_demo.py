"""FairQueue end-to-end demo script against the configured database.

Usage:
    python -m scripts.fairqueue_demo
"""

from __future__ import annotations

import random
from datetime import UTC, datetime, timedelta
from decimal import Decimal

import app.models  # noqa: F401
from app.core.database import SessionLocal
from app.core.strategies import build_default_strategies
from app.core.time_utils import today_business
from app.modules.auth.models import User, UserRole
from app.modules.bookings.models import Booking
from app.modules.fairqueue.schemas import AllocateNextRequest
from app.modules.fairqueue.service import allocate_next, get_fairqueue_list
from app.modules.fleet.models import Machine
from app.modules.master.models import Farmer, Field, Service
from sqlalchemy import select


def main() -> None:
    rng = random.Random(2026)
    strategies = build_default_strategies()
    with SessionLocal() as db:
        owner = db.scalar(select(User).where(User.role == UserRole.OWNER.value).limit(1))
        svc = db.scalar(select(Service).where(Service.code == "tractor_rotavator"))
        farmers = list(db.scalars(select(Farmer).limit(20)).all())
        tractors = db.scalars(select(Machine).where(Machine.type == "tractor")).all()
        if owner is None or svc is None or not farmers:
            print("Run `python -m scripts.seed --demo` first.")
            return

        now = datetime.now(UTC)
        target_date = today_business() + timedelta(days=2)
        created_ids = []
        for i in range(20):
            farmer = farmers[i % len(farmers)]
            field = db.scalar(select(Field).where(Field.farmer_id == farmer.id).limit(1))
            if field is None:
                continue
            b = Booking(
                farmer_id=farmer.id,
                field_id=field.id,
                service_id=svc.id,
                group_id=farmer.group_id,
                source="demo_fairqueue",
                requested_date=target_date,
                deadline=now + timedelta(hours=rng.choice([4, 18, 36, 72, 120, 180])),
                area_acres=Decimal("2.0000"),
                est_duration_minutes=120,
                status="requested",
                created_by=owner.id,
                created_at=now - timedelta(hours=rng.randint(1, 110)),
            )
            db.add(b)
            db.flush()
            created_ids.append(b.id)
        db.commit()

        print(f"Created {len(created_ids)} simultaneous demo bookings (tractors={len(tractors)}).")
        ranked = get_fairqueue_list(db, strategies=strategies, service_id=svc.id, limit=25)
        print(
            f"\n{'Rank':>4} {'Code':<10} {'Village':<14} {'U':>6} {'W':>6} {'F':>6} {'G':>6} {'D':>6} {'Total':>7} Flags"
        )
        print("-" * 92)
        for item in ranked.items:
            f = item.factors
            flags = []
            if item.flags.at_risk:
                flags.append("AT_RISK")
            if item.flags.starvation_guard:
                flags.append("STARVED")
            if item.flags.override:
                flags.append(item.flags.override.upper())
            print(
                f"{item.rank:>4} {item.short_code:<10} {item.village_name[:14]:<14} "
                f"{f['U'].contribution:>6.3f} {f['W'].contribution:>6.3f} "
                f"{f['F'].contribution:>6.3f} {f['G'].contribution:>6.3f} "
                f"{f['D'].contribution:>6.3f} {item.score:>7.4f} {','.join(flags)}"
            )

        dry = allocate_next(
            db,
            AllocateNextRequest(service_id=svc.id, date=target_date, max_bookings=20, dry_run=True),
            owner,
            strategies,
        )
        print(
            f"\nDry-run allocate-next: scheduled={dry.scheduled_count}, skipped={dry.skipped_count}"
        )

        real = allocate_next(
            db,
            AllocateNextRequest(
                service_id=svc.id, date=target_date, max_bookings=20, dry_run=False
            ),
            owner,
            strategies,
        )
        print(f"Real allocate-next: scheduled={real.scheduled_count}, skipped={real.skipped_count}")
        for res in real.results:
            if res.outcome == "scheduled":
                print(f"  Rank {res.rank:>2}: SCHEDULED slot={res.slot_start}")
            else:
                print(f"  Rank {res.rank:>2}: SKIPPED   reason={res.skip_reason}")


if __name__ == "__main__":
    main()
