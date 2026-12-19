"""Preflight readiness check before live demonstration.

Prints a GREEN / RED table covering database, Alembic head, showcase facts,
activity feed, geo matrix, FairQueue, AgriPulse, FieldProof, OpenAPI contract drift,
secrets-not-committed scan, and DEMO_TOOLS flag. Exits non-zero on any RED.

Usage:
    python -m scripts.preflight
    make preflight
"""

from __future__ import annotations

import json
import subprocess
import sys
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import app.models  # noqa: F401
from alembic.config import Config
from alembic.script import ScriptDirectory
from app.core.config import get_settings
from app.core.database import SessionLocal
from app.core.security import create_access_token
from app.main import app
from app.modules.auth.models import User, UserRole
from fastapi.testclient import TestClient
from sqlalchemy import select, text


@dataclass
class CheckResult:
    name: str
    passed: bool
    detail: str
    fix_hint: str = ""


def run_preflight_checks(
    *, db_session: Any = None, client: TestClient | None = None
) -> list[CheckResult]:
    results: list[CheckResult] = []
    settings = get_settings()
    own_db = db_session is None
    db = db_session
    tc = client or TestClient(app)

    # 1. DB connectivity & latency
    try:
        if db is None:
            db = SessionLocal()
        t0 = time.perf_counter()
        db.execute(text("SELECT 1"))
        lat_ms = round((time.perf_counter() - t0) * 1000.0, 1)
        results.append(
            CheckResult(
                "DB Connectivity",
                lat_ms < 2000.0,
                f"SELECT 1 OK ({lat_ms} ms)",
                "Verify DATABASE_URL in .env and network access to Postgres",
            )
        )
    except Exception as exc:
        results.append(
            CheckResult(
                "DB Connectivity",
                False,
                f"Connection failed: {exc.__class__.__name__}",
                "Verify DATABASE_URL in .env and ensure Postgres is reachable",
            )
        )
        return results

    try:
        # 2. Alembic at head
        try:
            alembic_cfg = Config("alembic.ini")
            script = ScriptDirectory.from_config(alembic_cfg)
            expected_head = script.get_current_head()
            actual_head = db.execute(
                text("SELECT version_num FROM alembic_version LIMIT 1")
            ).scalar()
            ok = actual_head == expected_head
            results.append(
                CheckResult(
                    "Alembic Head",
                    ok,
                    f"db={actual_head}, head={expected_head}",
                    "Run `alembic upgrade head`",
                )
            )
        except Exception as exc:
            results.append(
                CheckResult(
                    "Alembic Head",
                    False,
                    f"Error checking alembic_version: {exc.__class__.__name__}",
                    "Run `alembic upgrade head`",
                )
            )

        # 3 & 4. Showcase version + counts match demo_facts
        from scripts.demo_facts import collect_demo_facts

        facts = collect_demo_facts(db)
        sv = facts.get("showcase_version")
        counts = facts.get("counts", {})
        counts_ok = (
            bool(sv)
            and counts.get("villages") == 7
            and counts.get("farmers", 0) >= 65
            and counts.get("machines") == 25
            and counts.get("operators") == 10
            and counts.get("pending_bookings", 0) >= 19
        )
        results.append(
            CheckResult(
                "Showcase Data & Facts",
                counts_ok,
                f"version={sv}, villages={counts.get('villages')}, farmers={counts.get('farmers')}, pending={counts.get('pending_bookings')}",
                "Run `python -m scripts.seed_showcase`",
            )
        )

        # 5. Activity feed alive
        act_cnt = counts.get("activity_events", 0)
        results.append(
            CheckResult(
                "Activity Feed",
                act_cnt > 0,
                f"{act_cnt} event(s) in activity_events",
                "Run `python -m scripts.seed_showcase`",
            )
        )

        # 6. Geo matrix loaded
        tt_cnt = db.execute(text("SELECT count(*) FROM travel_times")).scalar() or 0
        results.append(
            CheckResult(
                "Geo Matrix (8x8)",
                tt_cnt == 64,
                f"travel_times rows={tt_cnt}",
                "Run `python -m scripts.seed_geo`",
            )
        )

        # 7-9. API smoke checks (FairQueue, AgriPulse, FieldProof, Health)
        owner = db.scalar(select(User).where(User.role == UserRole.OWNER.value).limit(1))
        if owner is None:
            results.append(
                CheckResult(
                    "Smoke API Auth",
                    False,
                    "No owner user in DB",
                    "Run `python -m scripts.seed_showcase`",
                )
            )
        else:
            tok = create_access_token(owner.id, owner.role)
            hdrs = {"Authorization": f"Bearer {tok}"}

            r_fq = tc.get("/api/v1/fairqueue/queue", headers=hdrs)
            results.append(
                CheckResult(
                    "FairQueue Smoke",
                    r_fq.status_code == 200 and r_fq.json().get("total", 0) > 0,
                    f"HTTP {r_fq.status_code}, total={r_fq.json().get('total') if r_fq.status_code == 200 else 0}",
                    "Verify FairQueue config and pending bookings",
                )
            )

            r_ag = tc.get("/api/v1/agripulse/overview", headers=hdrs)
            r_pv = tc.post("/api/v1/agripulse/plans/preview", headers=hdrs, json={})
            ag_ok = r_ag.status_code == 200 and r_pv.status_code == 200
            results.append(
                CheckResult(
                    "AgriPulse Smoke",
                    ag_ok,
                    f"overview={r_ag.status_code}, preview={r_pv.status_code}",
                    "Run `python -m scripts.seed_agripulse` or `seed_showcase`",
                )
            )

            r_fp = tc.get("/api/v1/fieldproof/stats", headers=hdrs)
            results.append(
                CheckResult(
                    "FieldProof Smoke",
                    r_fp.status_code == 200,
                    f"stats HTTP {r_fp.status_code}",
                    "Run `python -m scripts.seed_showcase`",
                )
            )

        # 10. OpenAPI contract drift
        openapi_path = Path("openapi.json")
        if openapi_path.exists():
            committed = json.loads(openapi_path.read_text(encoding="utf-8"))
            live_schema = app.openapi()
            c_paths = set(committed.get("paths", {}).keys())
            l_paths = set(live_schema.get("paths", {}).keys())
            drift = c_paths != l_paths
            results.append(
                CheckResult(
                    "OpenAPI Contract Drift",
                    not drift,
                    f"committed={len(c_paths)} paths, live={len(l_paths)} paths",
                    "Run `python -m scripts.export_openapi` and commit openapi.json",
                )
            )
        else:
            results.append(
                CheckResult(
                    "OpenAPI Contract Drift",
                    False,
                    "openapi.json missing",
                    "Run `python -m scripts.export_openapi`",
                )
            )

        # 11. Secrets not committed scan
        env_tracked = subprocess.run(
            ["git", "ls-files", ".env"], capture_output=True, text=True, check=False
        )
        secret_ok = env_tracked.returncode == 0 and env_tracked.stdout.strip() == ""
        results.append(
            CheckResult(
                "Secrets Scan (.env)",
                secret_ok,
                ".env is untracked" if secret_ok else ".env IS tracked by git!",
                "Run `git rm --cached .env`",
            )
        )

        # 12. DEMO_TOOLS state
        results.append(
            CheckResult(
                "DEMO_TOOLS State",
                True,
                f"DEMO_TOOLS={'true' if settings.demo_tools else 'false'} (env={settings.environment})",
                "Set DEMO_TOOLS=true in .env if running live demo helpers",
            )
        )
        return results
    finally:
        if own_db and db is not None:
            db.close()


def main() -> None:
    rows = run_preflight_checks()
    print("\n=== DHARTI PREFLIGHT CHECK ===")
    print(f"{'Check':<26} {'Status':<8} {'Details'}")
    print("-" * 86)
    any_red = False
    for r in rows:
        badge = "GREEN" if r.passed else "RED"
        print(f"{r.name:<26} {badge:<8} {r.detail}")
        if not r.passed:
            any_red = True
            if r.fix_hint:
                print(f"  -> Fix: {r.fix_hint}")
    if any_red:
        sys.exit(1)


if __name__ == "__main__":
    main()
