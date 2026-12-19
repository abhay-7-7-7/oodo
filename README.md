# Dharti Agri Rentals — Base Backend

Production-ready base backend for **Dharti Agri Rentals**, a farm-machinery rental management platform serving ~1,200 small farmers across 40 villages near Indore (MP).

Built with Python 3.12, FastAPI, SQLAlchemy 2.0 (sync, psycopg3), Alembic, Pydantic v2, PostgreSQL 16 (`btree_gist`), pytest, ruff, and Docker Compose.

## Architecture

Modular monolith under `app/modules/<name>/{models,schemas,service,router}.py` (plus isolated pure algorithms in `app/algorithms/`):

- `auth` — JWT staff login, OTP login (farmers/operators via `DEV_FIXED_OTP`), `/auth/me`
- `master` — villages, farmer groups & override rates, farmers (phone dedupe, fields/history/ledger), fields (acre/bigha conversion), services & requirements
- `fleet` — machines (`current_village_id` tracking), operators (leaves & payroll), tool items, fuel logs, breakdowns (auto-releases allocations), service logs, spare parts
- `geo` — static 7-village + depot road graph (`data/geo_static.json`), `ETag`/`304` cached matrices, travel-aware scheduling, `GET /geo/*`, owner-only `DEMO_TOOLS` helpers
- `fairqueue` — transparent multi-factor priority queue, `IndexedMaxHeap`, starvation guard, reasoned overrides, `exclude_booking_ids` counterfactual ranking
- `fieldproof` — append-only trigger-protected evidence/records, SHA-256 hash chains, boundary polygons, anomaly flags, daily Merkle anchors
- `agripulse` — simulated/manual/Open-Meteo rainfall triggers, demand vs capacity planning, rule-based maintenance MTBF outlook
- `activity` — bilingual EN/HI live activity feed (`GET /activity`, `GET /activity/farmer`, 2,000-row cap) via `ActivityEventPublisher`
- `intake` — inbound requests inbox (missed calls, WhatsApp voice/text, walk-in) with convert & dismiss
- `bookings` — booking lifecycle, bulk bookings, FIFO/FairQueue queue, availability check, `GET /bookings/{id}/impact`, transactional scheduling with Postgres `EXCLUDE USING gist` double-booking guarantee
- `jobs` — start, downtime, photo upload, complete, confirm (accept/dispute), resolve dispute, auto-invoice, auto straw-reaper follow-up after combine verification
- `tools` — small tool checkout (Rs 1,000 deposit) and return (late days × Rs 300 invoice, damage deduction, refund)
- `billing` — sequential GST-free invoices (`DH-YYYY-NNNNNN`), payments (partial, oldest-first farmer allocation, reverse with audit), dues, reminders
- `money` — expenses, loans & EMI payments, subsidies
- `reports` — dashboard summary, machine metrics, dues by village, shareable public read-only report tokens, CSV exports
- `notifications` — Hindi templates (mock sender), append-only `audit_log`, `POST /admin/run-daily-tasks`

### Documentation Map

- [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) — system & sequence Mermaid diagrams, DSA complexity table, extensibility seams, demo assumptions
- [docs/COVERAGE_MATRIX.md](docs/COVERAGE_MATRIX.md) — end-to-end table of features, endpoints, tables, algorithms, and tests
- [docs/DEMO_SCRIPT.md](docs/DEMO_SCRIPT.md) — live judge walkthrough & stable showcase credentials
- [docs/QA_CHEATSHEET.md](docs/QA_CHEATSHEET.md) — architecture, concurrency, security, and honesty Q&A
- [docs/GEOROUTE.md](docs/GEOROUTE.md) | [docs/FAIRQUEUE.md](docs/FAIRQUEUE.md) | [docs/FIELDPROOF.md](docs/FIELDPROOF.md) | [docs/AGRIPULSE.md](docs/AGRIPULSE.md)

### Extensibility Seams (`app/core/strategies.py`)

Services depend only on these interfaces (default dumb implementations only):
- `QueueStrategy` — `FIFOQueueStrategy` (ordered by `created_at`)
- `AllocationStrategy` — `FirstAvailableAllocationStrategy`
- `TravelTimeProvider` — `FixedBufferTravelTimeProvider` (30 min from `TRAVEL_BUFFER_MINUTES`)
- `DurationEstimator` — `ThroughputDurationEstimator` (`area / throughput_acres_per_hour`, rounded up)
- `EventPublisher` — `LoggingEventPublisher` (no-op logger)
- `StorageBackend` — `LocalDiskStorageBackend` (local disk served at `/media`)
- `NotificationSender` — `MockNotificationSender` (writes notification row and marks `sent`)

## Quick Start

### With Docker Compose (recommended)

```bash
cp .env.example .env
make up          # or: docker compose up --build -d
make seed-demo   # or: docker compose exec api python -m scripts.seed --demo
# Full 1,200-farmer dataset:
docker compose exec api python -m scripts.seed --season
```

Migrations run automatically on container start via `scripts/entrypoint.sh`.

- API base: `http://localhost:8000/api/v1`
- Swagger UI: `http://localhost:8000/docs`
- Health check: `http://localhost:8000/api/v1/health`
- Media files: `http://localhost:8000/media/...`

### Seeded Credentials

| Role | Login | Credential |
|------|-------|------------|
| Owner | `owner@dharti.test` | `Passw0rd!` |
| Manager | `manager@dharti.test` | `Passw0rd!` |
| Mechanic | `mechanic@dharti.test` | `Passw0rd!` |
| Operator (OTP) | `+919826000001` | `DEV_FIXED_OTP` (`123456`) |
| Farmer (OTP) | `+919826100001` | `DEV_FIXED_OTP` (`123456`) |

## Running Tests & Linting

```bash
# Inside Docker:
docker compose exec api pytest
docker compose exec api ruff check app scripts tests
docker compose exec api ruff format --check app scripts tests

# Or locally (with Postgres 16 running on localhost:5432):
python -m pip install -e ".[dev]"
alembic upgrade head
make test
make lint
```

## Export OpenAPI & Smoke Test

```bash
make openapi     # writes openapi.json
make showcase    # deterministic seed=7 IST-relative showcase DB (<60s)
make demo-facts  # prints live showcase facts (ranks, nearest machines, crossing day)
make preflight   # GREEN/RED readiness table across DB, Alembic, modules & secrets
make perf-check  # p50/p95 latency check across 15 core endpoints
make smoke       # runs scripts/smoke.sh against http://localhost:8000/api/v1
make geo-seed         # python -m scripts.seed_geo (loads data/geo_static.json)
make reset-demo       # python -m scripts.reset_demo_data --yes --mode demo
make georoute-demo    # python -m scripts.georoute_demo (scenarios a-d)
make georoute-bench   # python -m scripts.georoute_benchmark (blind vs first vs nearest)
make geo-demo         # runs scripts/geo_demo.sh
make fairqueue-demo   # runs scripts/fairqueue_demo.py (20 bookings, dry run + real)
make fairqueue-bench  # runs scripts/fairqueue_benchmark.py (FIFO vs FairQueue)
```

## GeoRoute v2 (Static 7 Villages + Depot)

Single source of truth: [data/geo_static.json](data/geo_static.json) (**7 approximate Indore villages + Dharti Yard depot, 11 undirected roads**). Full documentation, Mermaid diagram, complexity table, worked example, and benchmark summary live in [docs/GEOROUTE.md](docs/GEOROUTE.md).

Switch allocation strategy via `.env`: `ALLOCATION_STRATEGY=nearest` (default) or `ALLOCATION_STRATEGY=first`.

> Note: Village coordinates are **approximate** and `bigha_to_acre` values are **illustrative**. Existing database `bigha_to_acre` values are preserved when re-seeding.

## Database (Supabase)

- **Connection pooler:** The backend connects directly as the `postgres` role over Supabase's **session pooler (port `5432`)** with `sslmode=require`, `pool_pre_ping=True`, `pool_size=5`, `max_overflow=5`, and `connect_args={"prepare_threshold": None}` (see [database.py](app/core/database.py)). Session mode preserves advisory locks (`pg_advisory_xact_lock`) and Alembic DDL compatibility.
- **RLS hardening:** Migration `0003_enable_rls` enables Row Level Security with **no policies** on every table in `public` (and `0005_fairqueue` enables RLS on the 4 new FairQueue tables too). This blocks Supabase's auto-generated `anon`/`authenticated` REST API while the backend `postgres` role bypasses RLS.
- **FK & query indexes:** Migration `0004_fk_indexes` adds the 8 missing foreign-key indexes and 4 composite query indexes (`bookings(status, requested_date)`, `jobs(operator_id, status)`, `invoices(farmer_id, status)`, `audit_log(entity, entity_id)`).
- **Test isolation (`dharti_test` schema):** `TEST_DATABASE_URL` points at the `dharti_test` schema. [conftest.py](tests/conftest.py) runs `alembic upgrade head` inside `dharti_test`, sets `search_path TO dharti_test, public, extensions` via a `connect` event listener when the pooler URL omits `options`, and **refuses to run destructive tests** against Supabase's shared `public` schema.
- **Rebuild from scratch:**
  ```bash
  alembic downgrade base
  alembic upgrade head
  python -m scripts.seed --demo   # or --season
  ```

## FairQueue (Transparent Booking Prioritisation)

See [docs/FAIRQUEUE.md](docs/FAIRQUEUE.md) for the full formula, indexed max-heap rationale, complexity table, worked 5-booking example, and starvation/override policy, and [docs/fairqueue_benchmark.md](docs/fairqueue_benchmark.md) for real FIFO vs FairQueue simulation numbers.

Switch strategy via `.env`: `QUEUE_STRATEGY=fairqueue` (default) or `QUEUE_STRATEGY=fifo`.

## GeoRoute (Geography & Travel-Aware Scheduling)

GeoRoute makes scheduling travel-aware using a pure-Python weighted graph and Dijkstra (`heapq`) with zero external graph libraries, no PostGIS, and no tile serving. All `/api/v1/geo` endpoints return standard GeoJSON (`[lng, lat]` order) for frontend OpenStreetMap rendering.

### Seeding the Geo Graph

```bash
# Default deterministic haversine * 1.3 winding factor (idempotent, k=4 kNN + bridging edges):
python -m scripts.seed_geo

# Optional: fetch road distances from public OSRM and cache to data/osrm_cache.json
# (automatically falls back to haversine on any failure):
python -m scripts.seed_geo --source osrm
```

`scripts/seed.py` also calls `seed_geo()` automatically after seeding villages.

### Switching Travel Providers

Set `TRAVEL_PROVIDER` in `.env` or environment:
- `TRAVEL_PROVIDER=graph` (default): reads the in-memory all-pairs shortest-path matrix, checks exact previous/next job travel gaps under `pg_advisory_xact_lock`, and uses `0` trailing allocation padding so back-to-back same-village jobs work cleanly.
- `TRAVEL_PROVIDER=fixed`: uses the fixed `TRAVEL_BUFFER_MINUTES` (default `30`) provider from the base platform.

## Geo assumptions

1. **No PostGIS / no tile server:** Coordinates remain plain `NUMERIC(9,6)` columns (`lat`, `lng`). GeoJSON endpoints emit `[lng, lat]` pairs per RFC 7946.
2. **Depots in `travel_times`:** `travel_times(from_village_id, to_village_id)` stores plain `UUID` PKs without a village-only foreign key so depot node IDs live alongside village node IDs in the same precomputed matrix. When a depot has `village_id = NULL`, it connects to its 4 nearest villages via `haversine * 1.3` (`district_road`); when linked to a village, it connects directly to that village (`0 km` if co-located).
3. **Edge weight formula (minutes):** `(distance_km / speed_kmph) * 60 * road_type_factor * rain_multiplier`. `travel_times.base_minutes` is precomputed at reference tractor speed (`18.0 km/h`) with current `road_type_factors` and `rain_multiplier`. Because edge weights scale linearly with `1 / speed_kmph`, all shortest paths are speed-invariant and runtime lookups for any `machine_type` scale `base_minutes` by `18.0 / speed_kmph` in `O(1)` memory lookup without running Dijkstra per request.
4. **Canonical undirected roads:** `village_roads` stores each undirected pair once with `village_a_id < village_b_id` enforced by a DB `CHECK` and `UNIQUE` constraint.
5. **Advisory locking:** Scheduling/rescheduling acquires `pg_advisory_xact_lock(hashtextextended('resource:' || resource_id, 0))` in sorted UUID order before travel checks to serialize concurrent requests for the same machine/operator without deadlocks. Direct overlaps return `409 RESOURCE_CONFLICT`; travel-gap violations return `409 TRAVEL_INFEASIBLE` with `earliest_feasible_start` and up to 3 re-checked feasible alternatives.
6. **Operators travel with primary machine:** An operator's travel speed profile is derived from the job's primary machine (`tractor`, `combine_harvester`, etc.).
7. **Origin of the first job of the day:** If a resource has no active prior allocation on that business day (`Asia/Kolkata`), its origin is the depot at shift start (`06:00` for machines, `operator.shift_start` for operators).
8. **Fallback when graph is unseeded:** If no depot or road matrix exists for a village pair (e.g., minimal base test fixtures), `GraphTravelTimeProvider` falls back to `TRAVEL_BUFFER_MINUTES` (`30` min) while keeping same-village travel at `0` min.
9. **Matrix invalidation & rebuild:** Any admin mutation to village coordinates, roads, speed profiles, or geo settings invalidates the in-memory cache, rebuilds `travel_times` with a bumped monotonic `version`, and reloads the cache inside the same transaction.
10. **No live external API calls:** OSRM is only consulted when manually running `scripts/seed_geo.py --source osrm` and results are cached in `data/osrm_cache.json`. Runtime requests never call external APIs.

## Assumptions

1. **Primary keys:** UUID v4 primary keys are used across all entities so `booking_allocations.resource_id` is globally unique across machines and operators, letting `EXCLUDE USING gist (resource_id WITH =, during WITH &&) WHERE (status = 'active')` work directly without cross-type ID collisions.
2. **Village coordinates & bigha factors:** All 40 Indore-area villages in `scripts/seed.py` use **approximate** lat/lng coordinates and **approximate** `bigha_to_acre` factors (typically `0.58`–`0.65`, default Indore standard `0.6250`). Admins can update them via `PATCH /api/v1/villages/{id}`.
3. **Money & GST:** All monetary values use `NUMERIC(12,2)` and serialize as 2-decimal strings (e.g. `"1000.00"`). Agricultural machine hire carries zero GST; every invoice sets `tax = "0.00"` and carries the note `"Machine hire for farming: no GST"`.
4. **Invoice numbering:** Sequential atomic numbering via PostgreSQL sequence `invoice_number_seq`, formatted `DH-{YYYY}-{6-digit-seq}`.
5. **Business hours & travel buffer:** The work window `[start, end]` of a scheduled booking must fall within `06:00–20:00 Asia/Kolkata` on the same local date. The travel buffer (default 30 min) is appended to the end of the allocation range (`[start, end + buffer)`) to prevent tight back-to-back overlaps.
6. **Phone normalization:** Phone numbers are normalized to E.164 Indian format (`+91XXXXXXXXXX`) when 10 digits or `0XXXXXXXXXX` are supplied. Creating a farmer with an existing phone returns the existing farmer record (`201`).
7. **Breakdown handling:** Reporting a breakdown marks the machine `broken`, releases **all** active future allocations for any affected non-started bookings (so paired implements and operators aren't orphaned), returns those bookings to `requested`, and notifies both affected farmers and mechanic(s) in Hindi.
8. **Tool rental late fee:** Late days are counted as full 24-hour days past `due_at` (`(returned_at - due_at).days`), billed at `SMALL_TOOL_DAILY_RATE` (`300.00`/day) as a separate GST-free invoice. Damage deduction is capped at the `deposit_amount` (`1000.00`), and `deposit_refunded = deposit_amount - damage_deduction`. Returning an item with condition `damaged`/`broken`/`repair` moves it to `repair` status.
9. **Dashboard running cost:** Computed as sum of `fuel_logs.amount`, `service_logs.cost`, and any `expenses` explicitly linked to that `machine_id`. To avoid double-counting, logging fuel does not automatically duplicate an `expenses` row.
10. **Operator payroll:** Uses `job.billable_hours` when recorded, otherwise `end_meter - start_meter`, for jobs with status in `completed`/`confirmed`/`disputed`/`verified`. Calling `POST /api/v1/operators/{id}/payroll/pay` records an `operator_pay` expense.
11. **Daily tasks:** No background worker/Celery/Redis is used. Daily reminders and alerts are triggered explicitly via `POST /api/v1/admin/run-daily-tasks`.
12. **Stubble-burning rule:** Verifying a `combine_harvester` job automatically creates a `requested` `straw_reaper` booking linked via `parent_booking_id` for the next day on the same field and sends a Hindi notification.
13. **Service throughput defaults:** `tractor_rotavator`: `1.00` acre/hr, `seed_drill`: `2.00` acre/hr, `combine_harvester`: `2.50` acre/hr, `straw_reaper`: `2.00` acre/hr, `small_tools`: `1.00`.
14. **Minimum duration:** `ThroughputDurationEstimator` enforces a minimum estimate of 15 minutes (60 minutes fallback if area or throughput is zero).
15. **Role matrix:** `owner` and `manager` have full admin access; `operator` can view own profile/payroll/jobs, start/downtime/photo/complete assigned jobs, log fuel, and report breakdowns; `mechanic` can report/resolve breakdowns, manage service logs and spare parts; `farmer` can read only own profile/fields/history/ledger/bookings/jobs/invoices/notifications and confirm/dispute their own completed jobs.

## FieldProof (Evidence-Based Completion & Billing)
- Append-only `evidence_files`, `job_records`, `job_events`, and `fieldproof_anchors` protected by PostgreSQL `BEFORE UPDATE OR DELETE` immutability triggers (migration `0008_fieldproof`).
- Per-job SHA-256 hash chains, GPS Shoelace boundary area & anomaly flag engine (`app/algorithms/`), Decimal billing breakdown, and daily Merkle root anchors.
- See [docs/FIELDPROOF.md](docs/FIELDPROOF.md) for the full design, thresholds, worked billing math, and honest threat model.
- Run story demo: `make fieldproof-demo` (`python -m scripts.fieldproof_demo`).

## AgriPulse (Weather-Triggered Demand Intelligence)
- Rule-based demand & capacity engine powered by pure algorithms under `app/algorithms/agripulse/` (`rainfall.py`, `demand.py`, `capacity.py`, `planner.py`, `maintenance.py`, `simulation.py`) and persisted via migration `0009_agripulse`.
- Transparent `data_source` provenance (`simulated | manual | open_meteo | open_meteo_archive`), `is_assumption=true` behavioral parameter flags, `confidence="rule_based"` maintenance outlook, `RainfallUrgency` seam integration into FairQueue (`urgency_source`), and optional `auto_travel_adjust` in GeoRoute.
- See [docs/AGRIPULSE.md](docs/AGRIPULSE.md) for exact formulas, worked examples, calibration rules, and Open-Meteo attribution.
- Run Monsoon Onset simulation demo: `make agripulse-demo` (`python -m scripts.agripulse_demo`).
- Optional one-time historical archive prefetch: `python -m scripts.agripulse_prefetch_replay`.
