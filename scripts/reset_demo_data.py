"""Safely truncate ONLY domain tables and re-seed the 7-village static dataset.

Usage:
    python -m scripts.reset_demo_data --yes [--mode demo|season]
"""

from __future__ import annotations

import argparse
import sys

import app.models  # noqa: F401
from app.core.config import get_settings
from app.core.database import Base, engine
from sqlalchemy import text

from scripts.seed import seed


def reset_domain_tables(*, mode: str = "demo", yes: bool = False) -> None:
    settings = get_settings()
    if settings.environment.strip().lower() not in {"development", "dev", "test", "local"}:
        print(
            f"REFUSED: ENVIRONMENT='{settings.environment}' is not a development environment.",
            file=sys.stderr,
        )
        sys.exit(2)

    tables = [t.name for t in reversed(Base.metadata.sorted_tables) if t.name != "alembic_version"]
    print(f"Domain tables to truncate ({len(tables)}):")
    for t in tables:
        print(f"  - {t}")

    if not yes:
        print("\nREFUSED: pass --yes to confirm truncation and re-seeding.", file=sys.stderr)
        sys.exit(1)

    with engine.begin() as conn:
        quoted = ", ".join(f'"{t}"' for t in tables)
        conn.execute(text(f"TRUNCATE TABLE {quoted} RESTART IDENTITY CASCADE"))
        conn.execute(text("ALTER SEQUENCE invoice_number_seq RESTART WITH 1"))

    print(f"\nTruncated {len(tables)} tables. Re-seeding (mode={mode})...")
    if mode == "showcase":
        from app.core.database import SessionLocal

        from scripts.seed_showcase import seed_showcase_db

        with SessionLocal() as db:
            summary = seed_showcase_db(db)
        print(f"Showcase seed complete: {summary}")
        return
    seed(mode)


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Reset domain tables (never alembic_version) and re-seed"
    )
    parser.add_argument("--yes", action="store_true", help="Confirm destructive truncation")
    parser.add_argument("--mode", choices=["demo", "season", "showcase"], default="demo")
    args = parser.parse_args()
    reset_domain_tables(mode=args.mode, yes=args.yes)


if __name__ == "__main__":
    main()
