# Dharti Agri Rentals — Base Backend

Production-ready base backend for **Dharti Agri Rentals**, a farm-machinery rental management platform serving ~1,200 small farmers across 40 villages near Indore (MP).

Built with Python 3.12, FastAPI, SQLAlchemy 2.0 (sync, psycopg3), Alembic, Pydantic v2, PostgreSQL 16 (`btree_gist`), pytest, ruff, and Docker Compose.

## Architecture

Modular monolith under `app/modules/<name>/{models,schemas,service,router}.py`:

- `auth` — JWT staff login, OTP login (farmers/operators via `DEV_FIXED_OTP`), `/auth/me`
- `master` — villages, farmer groups & override rates, farmers (phone dedupe, fields/history/ledger), fields (acre/bigha conversion), services & requirements
- `fleet` — machines, operators (leaves & payroll), tool items, fuel logs, breakdowns (auto-releases allocations), service logs, spare parts
- `intake` — inbound requests inbox (missed calls, WhatsApp voice/text, walk-in) with convert & dismiss
- `bookings` — booking lifecycle, bulk bookings, FIFO queue, availability check, transactional scheduling with Postgres `EXCLUDE USING gist` double-booking guarantee
- `jobs` — start, downtime, photo upload, complete, confirm (accept/dispute), resolve dispute, auto-invoice, auto straw-reaper follow-up after combine verification
- `tools` — small tool checkout (Rs 1,000 deposit) and return (late days × Rs 300 invoice, damage deduction, refund)
- `billing` — sequential GST-free invoices (`DH-YYYY-NNNNNN`), payments (partial, oldest-first farmer allocation, reverse with audit), dues, reminders
- `money` — expenses, loans & EMI payments, subsidies
- `reports` — dashboard summary, machine metrics, dues by village, shareable public read-only report tokens, CSV exports
- `notifications` — Hindi templates (mock sender), append-only `audit_log`, `POST /admin/run-daily-tasks`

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
make smoke       # runs scripts/smoke.sh against http://localhost:8000/api/v1
```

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
