# Dharti Agri Rentals (धरती एग्री रेंटल्स)

**Travel-aware dispatch, explainable booking queues, tamper-evident job proof, and weather-triggered fleet planning for rural farm-machinery rentals.**

[![Python 3.12+](https://img.shields.io/badge/Python-3.12%2B-3776AB?logo=python&logoColor=white)](pyproject.toml)
[![FastAPI](https://img.shields.io/badge/FastAPI-0.115%2B-009688?logo=fastapi&logoColor=white)](pyproject.toml)
[![React 18 + TypeScript](https://img.shields.io/badge/React-18.3_%2B_TS_5.7-61DAFB?logo=react&logoColor=black)](frontend/package.json)
[![PostgreSQL 16](https://img.shields.io/badge/PostgreSQL-16_%2B_btree__gist-4169E1?logo=postgresql&logoColor=white)](alembic/versions/0001_initial.py)
[![OpenAPI](https://img.shields.io/badge/OpenAPI-171_Paths_%2F_210_Ops-6BA539?logo=openapiinitiative&logoColor=white)](openapi.json)
[![i18n EN/HI](https://img.shields.io/badge/i18n-EN_%2F_%E0%A4%B9%E0%A4%BF%E0%A4%82_523_keys-FF9933)](frontend/package.json)
[![Algorithm Coverage](https://img.shields.io/badge/Algorithms_Coverage-96%25-2EA44F)](app/algorithms/)

---

## Table of Contents

- [What Is Dharti?](#what-is-dharti)
- [Role Portals & User Experience](#role-portals--user-experience)
- [The Four Intelligence Engines](#the-four-intelligence-engines)
- [Core Platform Features](#core-platform-features)
- [System Architecture & Modular Monolith](#system-architecture--modular-monolith)
- [Quick Start](#quick-start)
- [Demo Mode, Showcase Data & Credentials](#demo-mode-showcase-data--credentials)
- [Database & Supabase Hardening](#database--supabase-hardening)
- [Commands & Verification](#commands--verification)
- [Documentation Map](#documentation-map)
- [Geo Assumptions](#geo-assumptions)
- [Platform Assumptions](#platform-assumptions)

---

## What Is Dharti?

Smallholder farming around Indore (Kharif **soybean** in monsoon, Rabi **wheat** in winter) runs on tight weather windows. When operations depend on phone notebooks and paper receipts, four failures repeat every season:

1. **Lost & biased requests:** Missed calls go unlogged and vocal repeat callers jump ahead of small first-time farmers.
2. **Double-bookings & travel surprises:** Dispatchers book a tractor in two places at once or ignore muddy rural road delays between villages.
3. **Meter, acreage & photo disputes:** Farmers contest inflated hour meters, operators contest unbillable black-soil stuck time, and photos get reused.
4. **Reactive monsoon rushes:** After 100 mm rain triggers sowing across villages, tractors sit parked in the wrong clusters while demand spikes.

**Dharti Agri Rentals** solves this end-to-end across a **FastAPI + PostgreSQL (`btree_gist`) backend** (`16` domain modules, `58` tables, `10` Alembic migrations, `171` OpenAPI paths) and a **React + Vite + TypeScript neumorphic frontend** (`62` routes, `523` bilingual English/Hindi keys, MSW offline demo support).

---

## Role Portals & User Experience

| Role | Shell / UI | Primary Capabilities |
|---|---|---|
| **Owner** | `StaffShell` (Desktop) | Full operational control, FairQueue weight tuning & accountable overrides, FieldProof tolerance settings & billing adjustments, GeoRoute road/speed admin, finance/loans/subsidies, and live demo tools (`/demo`). |
| **Manager** | `StaffShell` (Desktop) | Day-to-day dispatch across inbox, bookings, scheduler, FairQueue allocation, FieldProof review queue, AgriPulse demand plans, fleet, small tools, billing, dues, and reports. |
| **Mechanic** | `StaffShell` (Fleet-scoped) | Lands directly on `/fleet/machines` to triage breakdowns, log repairs/services, track diesel refills, and manage spare parts reorder levels. |
| **Operator** | `OperatorShell` (Mobile, HI default) | 44 px touch targets for **Today's Jobs**, FieldProof start/downtime/GPS boundary-trace/SHA-256 photo stepper, 30-min windowed amendments, fuel logs, and earnings check. |
| **Farmer** | `FarmerShell` (Mobile, HI default) | AgriPulse rain alerts, Bigha/Acre field booking wizard, live FairQueue `#rank of N` tracker (no raw scores), FieldProof evidence gallery & confirmation, GST-free UPI bills with formula breakdown, and small-tool status. |
| **Public / Judge** | Standalone Routes | Privacy-safe public queue board (`/queue`), expiring shared financial reports (`/r/:token`), and side-by-side **Phone + Staff Ripple Split Screen** (`/demo`). |

---

## The Four Intelligence Engines

All algorithmic logic lives in **`app/algorithms/`** with **zero FastAPI, SQLAlchemy, or database imports** (`96%` statement coverage across `1,372` statements), isolated behind clean service interfaces in [`app/core/strategies.py`](app/core/strategies.py).

| Engine | Problem Solved | Key Math / Logic | From-Scratch DSA (`app/algorithms/`) | Verified Highlight |
|---|---|---|---|---|
| **GeoRoute** | Prevents double-booking & village-to-village late arrivals | Undirected road graph (`haversine * 1.3`); edge weight `minutes = (km / speed) * 60 * road_factor * condition_factor * rain_multiplier`; `pg_advisory_xact_lock` + DB `EXCLUDE USING gist` | `WeightedGraph` (`graph.py`), `dijkstra` / `all_pairs` (`dijkstra.py`), `bisect` feasibility (`feasibility.py`) | Saves **102.0 min** on `Betma → Mhow` by bypassing the `kachha` track; cuts simulated late arrivals from **175 → 0** (`100%` on-time). |
| **FairQueue** | Transparent, starvation-free priority dispatch | `P = 0.30*U + 0.25*W + 0.20*F + 0.15*G + 0.10*D`; starvation guard (`wait > 96 h`); owner `pin_top`/`demote` overrides (min 10-char reason, max `3/day`) | `IndexedMaxHeap` (`O(n)` Floyd heapify, `O(log n)` ops, `O(k log n)` `top_k`), `rank_queue`, `jain_index` | Ranks 5,000 bookings `< 1 s`; cuts deadline misses (`62.17% → 57.33%`) and prioritizes first-time farmers (`F = 1/(1+served)`). |
| **FieldProof** | Tamper-evident completion proof & zero-dispute billing | Append-only Postgres triggers (`BEFORE UPDATE OR DELETE`); client + server SHA-256 verification; 12 deterministic anomaly flags; Decimal `ROUND_HALF_UP` GST-free invoices | Per-job SHA-256 `hashchain.py`, binary `merkle.py` (`O(n)`/`O(log n)`), equirectangular Shoelace `polygon.py` (`O(n²)` simple check) | Catches reused photos (`PHOTO_DUPLICATE`), blocks stale farmer confirmations (`409 STALE_RECORD`), and anchors daily Merkle roots. |
| **AgriPulse** | Weather-triggered demand & rule-based maintenance planning | Prefix-sum rainfall crossing (`100 mm` sowing / harvest windows); explicit `is_assumption` demand & bottleneck capacity; `>= 3`-event MTBF & risk grading | Prefix sums + `bisect` `first_crossing_index` (`O(log n)`), sliding-window `rolling_sum` (`O(n)`), greedy nearest-idle pre-positioning | Monsoon Onset (`seed=1`) crosses `100 mm` strictly on Day 5 for **Depalpur, Gautampura, Betma**; clear `data_source` honesty chips (`simulated \| manual \| open_meteo`). |

### Live Activity Feed & Per-Booking Impact View
- **Live Activity (`app/modules/activity/`):** Bilingual EN/HI `activity_events` stream (2,000-row rolling cap) emitted across modules—even recording rejected `409 TRAVEL_INFEASIBLE` attempts in a separate transaction (`separate_tx=True`) so dispatchers see near-misses immediately.
- **Impact View (`GET /api/v1/bookings/{id}/impact`):** Evaluates counterfactual FairQueue rank displacement (`displaced_top_5`), GeoRoute nearest-feasible machines, AgriPulse before/after demand & shortage impact, and FieldProof billing preview in one drawer.

---

## Core Platform Features

- **No-Lost-Request Intake (`/inbox`):** Logs missed calls, WhatsApp voice/text notes, and walk-ins with 1-click conversion into bookings.
- **Bookings & Bulk Group Orders (`/bookings`):** Supports single bookings, Sarpanch group bulk batches (`group_rates` override standard pricing), automatic `bigha_to_acre` conversion (storing original entered value & unit), and automatic `straw_reaper` follow-up booking when a `combine_harvester` job is verified (stubble-burning prevention).
- **Double-Book-Proof Scheduling (`/schedule`):** Allocates primary tractor + implement + operator atomically as PostgreSQL `tstzrange` rows protected by `EXCLUDE USING gist (resource_id WITH =, during WITH &&) WHERE (status = 'active')`.
- **Small Tool Rentals (`/tools`):** Manages 30 battery sprayers and 10 water pumps with a `₹1,000.00` refundable deposit, `24h`-block `₹300.00/day` late fee invoices, and damage deductions.
- **Zero-GST Billing, FIFO Dues & Finance (`/billing`, `/dues`, `/finance`):** Sequential `DH-YYYY-NNNNNN` invoices enforcing `tax = "0.00"` (`"Machine hire for farming: no GST"`), Decimal string serialization, oldest-first FIFO farmer payment allocation, `0-30 / 31-90 / 90+` ageing buckets, expenses, loan EMIs, and 40% machinery subsidy tracking.
- **Fleet, Operators & Audit (`/fleet/*`, `/operators`, `/audit-log`):** Live machine `current_village_id` tracking (auto-moved on job start/completion), breakdowns that safely release future unstarted allocations and notify farmers in Hindi, spare-part reorder alerts, operator shift/leave/payroll payouts, expiring public report shares (`/r/:token`), 8 CSV dataset exports, and append-only `audit_log`.

---

## System Architecture & Modular Monolith

```mermaid
flowchart TB
    UI["React 18 + Vite + TS Frontend (:3000)<br/>StaffShell · OperatorShell · FarmerShell · /demo"]
    API["FastAPI Application (:8000 /api/v1)<br/>Thin Routers · Pydantic v2 · JWT Auth · X-Request-ID"]

    subgraph Modules["16 Domain Modules (app/modules/)"]
        M1["auth · master · intake · activity · notifications"]
        M2["bookings · geo · fairqueue · fleet · jobs"]
        M3["fieldproof · agripulse · tools · billing · money · reports"]
    end

    Seams["7 Extensibility Seams (app/core/strategies.py)<br/>Queue · Allocation · Travel · Duration · Urgency · Events · Storage/Notify"]
    Algo["Pure Algorithms (app/algorithms/ — 96% covered)<br/>Graph/Dijkstra/Bisect · IndexedMaxHeap · HashChain/Merkle/Polygon · AgriPulse"]
    DB[("PostgreSQL 16 (58 tables · btree_gist)<br/>EXCLUDE USING gist · pg_advisory_xact_lock · RLS · Append-Only Triggers")]

    UI -->|"OpenAPI-typed REST + MSW fallback"| API
    API --> Modules
    Modules --> Seams
    Modules --> Algo
    Modules --> DB
```

### Extensibility Seams ([`app/core/strategies.py`](app/core/strategies.py))

| Seam | Active Default | Alternate / Pluggable Implementation |
|---|---|---|
| `QueueStrategy` | `FairQueueStrategy` (`QUEUE_STRATEGY=fairqueue`) | `FIFOQueueStrategy` (`fifo`) |
| `AllocationStrategy` | `GeoAllocationStrategy` (`ALLOCATION_STRATEGY=nearest`) | `FirstAvailableAllocationStrategy` (`first`) |
| `TravelTimeProvider` | `GraphTravelTimeProvider` (`TRAVEL_PROVIDER=graph`) | `FixedBufferTravelTimeProvider` (`fixed`, `30` min) |
| `UrgencyProvider` | `CropWindowUrgency` | `RainfallUrgency` (AgriPulse crossing boost) |
| `DurationEstimator` | `ThroughputDurationEstimator` | Custom telemetry estimator |
| `EventPublisher` | `ActivityEventPublisher` (writes `activity_events`) | `LoggingEventPublisher` |
| `StorageBackend` & `NotificationSender` | `LocalDiskStorageBackend` (`/media`) & `MockNotificationSender` | Cloud object store / WhatsApp Business API |

---

## Quick Start

### Option 1: Local Full-Stack (No Docker Required — Supabase or Local Postgres)

1. **Configure environment:**
   ```bash
   cp .env.example .env
   # Set DATABASE_URL and TEST_DATABASE_URL (e.g., Supabase session pooler port 5432 or local Postgres)
   # Set DEMO_TOOLS=true if running the /demo split screen and dev drawers
   ```

2. **Install backend & frontend dependencies:**
   ```bash
   python -m pip install -e ".[dev]"
   npm --prefix frontend install
   ```

3. **Migrate database & seed the showcase dataset:**
   ```bash
   alembic upgrade head
   make showcase        # deterministic seed=7 IST-relative showcase DB (<60s)
   ```

4. **Launch backend (`:8000`) + frontend (`:3000`) with one command:**
   ```bash
   make dev             # runs python -m scripts.dev
   ```
   - **Frontend UI:** `http://localhost:3000`
   - **Judge Split Screen:** `http://localhost:3000/demo` *(requires `DEMO_TOOLS=true` and `VITE_DEMO_TOOLS=true`)*
   - **Backend Swagger UI:** `http://localhost:8000/docs`
   - **Health Check:** `http://localhost:8000/api/v1/health`

### Option 2: Frontend-Only Offline Mode (No Database Needed)

Run the full UI powered by deterministic MSW mocks & snapshot data (`frontend/src/mocks/`):

```bash
npm --prefix frontend run dev:mock
```

*(If running in live mode and the backend is unreachable, `ServerStatusBanner` also offers a 1-click **"Use offline demo data"** fallback.)*

### Option 3: Docker Compose

```bash
cp .env.example .env
make up              # docker compose up --build -d (runs migrations via scripts/entrypoint.sh)
make showcase        # or: make seed-demo
```

---

## Demo Mode, Showcase Data & Credentials

[`scripts/seed_showcase.py`](scripts/seed_showcase.py) (`make showcase`, deterministic `seed=7`, IST-relative timestamps) populates the 7 Indore villages + Dharti Yard depot, 25 machines, 10 operators, ~70 farmers, 55+ bookings spanning FairQueue/GeoRoute/FieldProof scenarios (including the `TR-01` Rau `10:00` → Mhow `10:15` travel conflict), and an active AgriPulse Monsoon Onset simulation poised at Day 4.

### Seeded Demo Accounts (`.env.example` Dev Defaults)

| Role | Name | Identifier | Login Method |
|---|---|---|---|
| **Owner** | Vikram Joshi | `owner@dharti.test` | Email + dev password (`Passw0rd!` in `seed.py` / `seed_showcase.py`) |
| **Manager** | Anita Sharma | `manager@dharti.test` | Email + dev password |
| **Mechanic** | Rakesh Yadav | `mechanic@dharti.test` | Email + dev password |
| **Operator** | Mohan Singh *(in-progress job)* | `+919826000001` | Phone + `DEV_FIXED_OTP` (`123456`) |
| **Farmer** | Ramesh Patel *(0 jobs, `F = 1.0`)* | `+919826100001` | Phone + `DEV_FIXED_OTP` (`123456`) |
| **Farmer (Sarpanch)** | Kailash Verma *(Sanwer Kisan Samuh)* | `+919826100002` | Phone + `DEV_FIXED_OTP` (`123456`) |
| **Farmer** | Sunita Bai *(awaiting confirmation)* | `+919826100003` | Phone + `DEV_FIXED_OTP` (`123456`) |

Run `make demo-facts` (`python -m scripts.demo_facts`) to print exact live ranks, travel minutes, and crossing days from the database, and see [`docs/DEMO_SCRIPT.md`](docs/DEMO_SCRIPT.md) for the 7-minute presenter walkthrough (backup recording at [`docs/demo-backup.webm`](docs/demo-backup.webm)).

---

## Database & Supabase Hardening

- **Session Pooler (`port 5432`):** Configured in [`app/core/database.py`](app/core/database.py) with `sslmode=require`, `pool_pre_ping=True`, `pool_size=5`, `max_overflow=5`, and `connect_args={"prepare_threshold": None}`. Session mode preserves `pg_advisory_xact_lock` and Alembic DDL execution.
- **Row-Level Security Hardening:** Migrations `0003_enable_rls` and later feature revisions enable RLS with **zero policies** on `public` tables, blocking Supabase's auto-generated `anon`/`authenticated` REST API while the backend `postgres` role bypasses RLS.
- **Foreign Key & Query Indexes:** `0004_fk_indexes` and `0010_demo_polish_activity_and_indexes` index all FKs and hot composite queries (`bookings(status, requested_date)`, `jobs(operator_id, status)`, `invoices(farmer_id, status)`, `audit_log(entity, entity_id)`).
- **Database Immutability & Overlap Guarantees:** `0001_initial` installs `excl_booking_allocations_no_overlap` (`EXCLUDE USING gist`), and `0008_fieldproof` installs `BEFORE UPDATE OR DELETE` PostgreSQL triggers on `evidence_files`, `job_records`, `job_events`, and `fieldproof_anchors`.
- **Isolated Test Schema (`dharti_test`):** [`tests/conftest.py`](tests/conftest.py) runs migrations inside `dharti_test` (`search_path TO dharti_test, public, extensions`) and blocks destructive tests from running against `public`.
- **Rebuild from Scratch:**
  ```bash
  alembic downgrade base
  alembic upgrade head
  make showcase   # or: python -m scripts.seed --demo / --season
  ```

---

## Commands & Verification

### Backend & Readiness (`Makefile`)

| Command | Purpose |
|---|---|
| `make lint` | Run `ruff check` and `ruff format --check` across `app/`, `scripts/`, `tests/` |
| `make test` | Run `pytest` suite (`pytest --noconftest tests/*algorithm*.py --cov=app/algorithms` for pure DSA coverage) |
| `make preflight` | Print GREEN/RED readiness checks across DB, Alembic head, env secrets, and static data |
| `make perf-check` | Benchmark `p50`/`p95` latencies across 15 core endpoints (`scripts/perf_check.py`) |
| `make openapi` | Regenerate `openapi.json` from FastAPI routes |
| `make geo-seed` / `make georoute-bench` | Seed static 7-village graph (`data/geo_static.json`) / benchmark travel-blind vs GeoRoute |
| `make fairqueue-demo` / `make fairqueue-bench` | Run FairQueue allocation demo / benchmark FIFO vs FairQueue |
| `make fieldproof-demo` / `make agripulse-demo` | Run end-to-end FieldProof & AgriPulse Monsoon Onset CLI demos |

### Frontend (`frontend/package.json`)

| Command (`npm --prefix frontend run ...`) | Purpose |
|---|---|
| `dev` / `dev:mock` | Start Vite dev server against live API / MSW mocks |
| `check:contract` | Verify `frontend/contracts/openapi.json` matches backend `openapi.json` (`gen:api` regenerates TS types) |
| `i18n:check` | Verify 100% key parity between `en.ts` and `hi.ts` (`523` keys) |
| `lint` / `typecheck` | Run ESLint (`--max-warnings 0`) and `tsc --noEmit` |
| `test` | Run Vitest unit & component suite |
| `test:e2e` / `e2e:real` | Run Playwright E2E + `@axe-core/playwright` against MSW mocks / real backend |
| `demo:record` | Record the automated golden-path backup video (`docs/demo-backup.webm`) |

---

## Documentation Map

- [`docs/APP_INVENTORY.md`](docs/APP_INVENTORY.md) — complete 10-section factual product inventory (screens, controls, DSA, counts, gaps)
- [`docs/ARCHITECTURE.md`](docs/ARCHITECTURE.md) — system & sequence Mermaid diagrams, DSA complexity tables, extensibility seams
- [`docs/COVERAGE_MATRIX.md`](docs/COVERAGE_MATRIX.md) — feature-to-endpoint-to-table-to-test traceability matrix
- [`docs/API_CONTRACT.md`](docs/API_CONTRACT.md) & [`openapi.json`](openapi.json) — authoritative REST contract
- [`docs/DEMO_SCRIPT.md`](docs/DEMO_SCRIPT.md) & [`docs/DEMO_DAY_CHECKLIST.md`](docs/DEMO_DAY_CHECKLIST.md) — 7-minute live demo flow & recovery playbook
- [`docs/QA_CHEATSHEET.md`](docs/QA_CHEATSHEET.md) — judge Q&A covering locking, DSA choices, threat model, and AgriPulse honesty
- [`docs/INTEGRATION_REPORT.md`](docs/INTEGRATION_REPORT.md) & [`frontend/README.md`](frontend/README.md) — full-stack contract sync & UI notes
- Deep dives: [`docs/GEOROUTE.md`](docs/GEOROUTE.md) | [`docs/FAIRQUEUE.md`](docs/FAIRQUEUE.md) | [`docs/FIELDPROOF.md`](docs/FIELDPROOF.md) | [`docs/AGRIPULSE.md`](docs/AGRIPULSE.md)
- Benchmarks: [`docs/georoute_benchmark.md`](docs/georoute_benchmark.md) | [`docs/fairqueue_benchmark.md`](docs/fairqueue_benchmark.md)

---

## Geo Assumptions

1. **No PostGIS / no tile server:** Coordinates remain plain `NUMERIC(9,6)` columns (`lat`, `lng`). GeoJSON endpoints emit `[lng, lat]` pairs per RFC 7946; the frontend renders OpenStreetMap tiles with a plain no-tile fallback if offline.
2. **Static 7-village + depot topology:** [`data/geo_static.json`](data/geo_static.json) defines `Dharti Yard, Indore` (`is_depot=true`, excluded from farmer village lists) and 7 Indore-district villages (`Sanwer`, `Hatod`, `Gautampura`, `Depalpur`, `Betma`, `Rau`, `Mhow`) connected by 11 undirected roads. Coordinates are **approximate** and `bigha_to_acre` factors (`0.30`–`0.50`) are **illustrative** (existing DB factors are preserved on re-seed). An optional `--generate` kNN mode (`40` villages) and `--source osrm` cache remain available for scaling studies (`scripts/seed_geo.py`).
3. **Depots in `travel_times`:** `travel_times(from_village_id, to_village_id)` stores plain `UUID` PKs so depot node IDs sit alongside village nodes in the same precomputed matrix.
4. **Edge weight & speed scaling:** `(haversine_km * 1.3 / speed_kmph) * 60 * road_type_factor * condition_factor * rain_multiplier`. `base_minutes` is precomputed at tractor speed (`18.0 km/h`), so runtime lookups scale linearly in `O(1)` for combines (`12 km/h`) and service vehicles (`35 km/h`) without running Dijkstra per request.
5. **Canonical undirected roads:** `village_roads` stores each pair once (`village_a_id < village_b_id`) via DB `CHECK` and `UNIQUE` constraints.
6. **Advisory locking:** Scheduling/rescheduling acquires `pg_advisory_xact_lock(hashtextextended('resource:' || resource_id, 0))` in sorted UUID order before travel checks. Direct overlaps return `409 RESOURCE_CONFLICT`; travel-gap violations return `409 TRAVEL_INFEASIBLE` with `earliest_feasible_start` and up to 3 feasible alternatives.
7. **Operators travel with primary machine:** An operator's travel speed uses the job's primary machine speed profile.
8. **Origin of the first job of the day:** If a resource has no prior active allocation on that business day (`Asia/Kolkata`), its origin defaults to `machine.current_village_id` (or operator `home_village_id` / depot) at shift start (`06:00` for machines, `operator.shift_start` for operators).
9. **Matrix invalidation & fallback:** Road, speed, coordinate, or setting mutations invalidate the in-memory matrix and rebuild `travel_times` with an incremented `version` in the same transaction. Unseeded pairs fall back to `TRAVEL_BUFFER_MINUTES` (`30` min; `0` min within the same village).
10. **No live external routing calls:** Runtime scheduling uses only the in-memory matrix (`TRAVEL_PROVIDER=graph` or `fixed`).

---

## Platform Assumptions

1. **UUID v4 primary keys:** Used across all entities so `booking_allocations.resource_id` is globally unique across machines and operators for the `EXCLUDE USING gist` constraint.
2. **Money & zero GST:** All monetary columns use `NUMERIC(12,2)` and serialize as 2-decimal strings in JSON (`big.js` on the frontend). Agricultural machine hire carries zero GST; every invoice sets `tax = "0.00"` with the note `"Machine hire for farming: no GST"`.
3. **Invoice numbering:** Atomic PostgreSQL sequence `invoice_number_seq`, formatted `DH-{YYYY}-{6-digit-seq}`.
4. **Business hours & travel buffer:** Scheduled `[start, end]` must lie within `06:00–20:00 Asia/Kolkata` on the same local date (`FixedBufferTravelTimeProvider` adds `TRAVEL_BUFFER_MINUTES=30`; `GraphTravelTimeProvider` uses `0` trailing buffer because exact village-to-village travel is checked explicitly).
5. **Phone normalization:** Indian numbers normalize to E.164 (`+91XXXXXXXXXX`). Creating a farmer with an existing phone deduplicates and returns the existing farmer (`is_existing=true`).
6. **Breakdown cascade:** Reporting a breakdown marks the machine `broken` (leaving `current_village_id` unchanged), releases all active future allocations for unstarted bookings on that machine (including paired implements and operators), reverts bookings to `requested`, and sends Hindi notifications to farmers and mechanics.
7. **Tool rental late fee & deposit:** Late days count full 24-hour blocks past `due_at` billed at `SMALL_TOOL_DAILY_RATE` (`300.00`/day) on a separate GST-free invoice. Damage deduction is capped at `SMALL_TOOL_DEPOSIT` (`1000.00`). Returning a `damaged`/`broken`/`repair` tool sets its status to `repair`.
8. **Dashboard running cost:** Sum of `fuel_logs.amount`, `service_logs.cost`, and `expenses` linked to `machine_id` (fuel logs do not duplicate rows in `expenses`).
9. **Operator payroll:** Uses `job.billable_hours` (fallback `end_meter - start_meter`) for `completed`/`confirmed`/`disputed`/`verified` jobs; paying records an `operator_pay` expense.
10. **Daily tasks:** Triggered explicitly via `POST /api/v1/admin/run-daily-tasks` (no Celery/Redis daemon required).
11. **Stubble-burning rule:** Verifying a `combine_harvester` job automatically creates a next-day `requested` `straw_reaper` booking (`parent_booking_id`) for the same field and notifies the farmer in Hindi.
12. **Service throughput & minimum duration:** `tractor_rotavator` `1.00` ac/h, `seed_drill` `2.00` ac/h, `combine_harvester` `2.50` ac/h, `straw_reaper` `2.00` ac/h, `small_tools` `1.00`. `ThroughputDurationEstimator` enforces a 15-minute minimum (60-minute fallback when area/throughput is zero).
13. **Role enforcement:** `owner` and `manager` hold operational admin access; `mechanic` is scoped to fleet/workshop routes; `operator` manages assigned jobs, fuel, and own payroll; `farmer` accesses own profile, fields, bookings, jobs, invoices, and alerts (`PATCH/DELETE` admin field endpoints enforce staff roles on the backend).
