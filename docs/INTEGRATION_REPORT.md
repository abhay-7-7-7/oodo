# Dharti Agri Rentals — Full-Stack Integration Report

## 1. Run Instructions

### Start Backend + Frontend Together
```bash
make dev
# or cross-platform directly:
python -m scripts.dev
```
- Backend: `http://localhost:8000` (OpenAPI docs: `http://localhost:8000/docs`)
- Frontend: `http://localhost:3000` (`VITE_USE_MOCKS=false`, `VITE_API_URL=http://localhost:8000/api/v1`)
- CORS allows `http://localhost:3000` via `CORS_ORIGINS`.

### Reset & Seed 7-Village Demo Data
```bash
make seed-demo
# Equivalent to: python -m scripts.reset_demo_data --yes --mode demo
```
Seeds 1 depot (`Dharti Yard, Indore`) + 7 villages, 28 Hindi-named farmers, 2 farmer groups, 8 tractors (3 in yard, 5 deployed), 8 rotavators, 5 seed drills, 2 combines (1 yard, 1 Depalpur), 2 straw reapers (1 yard, 1 Hatod), 2 machines marked `in_service` in yard, 10 operators with `home_village_id`, and 6 active tool rentals (`status='out'`).

### Mock Mode (No Postgres Required)
```bash
npm --prefix frontend run dev:mock
# Regenerate deterministic snapshot:
python -m scripts.export_demo_snapshot --offline
```

### Contract Drift Check & Real-Backend E2E
```bash
npm --prefix frontend run check:contract
make e2e
# Equivalent to: npm --prefix frontend run e2e:real
```

---

## 2. Environment Variables

### Backend (`.env` at repo root — gitignored, placeholders only)
| Variable | Default | Purpose |
| --- | --- | --- |
| `DATABASE_URL` | `postgresql+psycopg://dharti:dharti@localhost:5432/dharti` | Primary PostgreSQL URL |
| `TEST_DATABASE_URL` | `postgresql+psycopg://dharti:dharti@localhost:5432/dharti_test` | Isolated test schema/DB URL |
| `JWT_SECRET` | `change-me-...` | JWT signing secret |
| `DEV_FIXED_OTP` | `123456` | Dev OTP for farmers/operators |
| `QUEUE_STRATEGY` | `fairqueue` | `fairqueue` or `fifo` |
| `ALLOCATION_STRATEGY` | `nearest` | `nearest` or `first` |
| `TRAVEL_PROVIDER` | `graph` | `graph` or `fixed` |
| `CORS_ORIGINS` | `http://localhost:3000` | Allowed frontend origins |
| `DEMO_TOOLS` | `false` | Gates `POST /geo/fleet/shuffle` & `POST /dev/demo/booking-burst` |

### Frontend (`frontend/.env.local` — gitignored)
| Variable | Default | Purpose |
| --- | --- | --- |
| `VITE_API_URL` | `http://localhost:8000/api/v1` | Backend API base URL |
| `VITE_USE_MOCKS` | `false` | Enable MSW mock worker (`snapshot.json` backed) |
| `VITE_DEMO_TOOLS` | `false` | Enables Demo Controls drawer when backend `/health` also has `demo_tools: true` |
| `VITE_DEV_OTP` | `123456` | Pre-filled helper hint in dev |
| `VITE_UPI_VPA` | `dhartiagri@upi` | UPI payment link VPA |
| `VITE_UPI_PAYEE_NAME` | `Dharti Agri Rentals` | UPI payee display name |

---

## 3. Contract Mismatch Table (Frontend vs Real Backend)

| Area / Endpoint | Frontend Assumption (Before) | Real Backend Contract | Resolution |
| --- | --- | --- | --- |
| `GET /api/v1/geo/meta` | Did not exist; `GeoMap.tsx` imported `DEPOT_ID` from `@/mocks/seedData` and `INDORE_CENTER`/`INDORE_DEFAULT_ZOOM` from `@/lib/geo` | Returns `{ depot, village_count, graph_version, bounds, center, default_zoom }` | Updated `GeoMap.tsx` to read center, zoom, bounds, and depot ID from `/geo/meta`. |
| `GET /api/v1/geo/fleet` | Returned flat `GeoFleetItem[]` | Returns `FleetResponse { items, summary: { total_machines, total_operators, by_village, by_type, by_location_kind } }` | Updated BE + `tests/test_geo_api.py` + FE `GeoMap.tsx`, `DashboardPage.tsx`, `types.ts`, and `snapshotHandlers.ts`. |
| `GET /api/v1/geo/villages` | Missing `machines_here` & `tools_out` | Added `machines_here: string[]` and `tools_out: number` to feature properties | Added in BE `geo/service.py` and rendered in village popups in `GeoMap.tsx`. |
| `GET /api/v1/geo/roads` | Missing `condition_factor`, `note`, `effective_minutes` | Includes `condition_factor`, `note`, `effective_minutes` | Added to FE `GeoRoadFeature` type & `snapshotHandlers.ts`. |
| `GET /api/v1/geo/route` | Missing `avoided_edges` | Includes `avoided_edges[]` | Added `AvoidedEdge` type & rendered notice banner in `GeoMap.tsx` route ETA card. |
| `PUT /api/v1/geo/settings` | Returned `{ rain_multiplier, road_type_factors }` only | Added optional `elapsed_ms`, `graph_version` | Added in BE `GeoSettingsOut` so Demo Controls rain slider shows real matrix rebuild ms. |
| `POST /api/v1/bookings/{id}/schedule` (`TRAVEL_INFEASIBLE`) | `ScheduleConflictDialog.tsx` checked `alt.kind === 'alternate_machine'` | Backend emits `alt.kind === 'alternate_resources'` | Updated `TravelAlternative` type and `ScheduleConflictDialog.tsx` to handle both. |
| `Booking` duration field | FE read `booking.estimated_minutes` | Backend `BookingOut` returns `est_duration_minutes` | Made both optional in FE `Booking` type and read `est_duration_minutes ?? estimated_minutes ?? 60` in `ScheduleDialog.tsx` and mocks. |
| `GET /api/v1/health` | `{ status, database }` | Added `demo_tools: bool` | Exposed in `app/main.py` and consumed by `DevDemoDrawer.tsx`. |
| `GET /api/v1/geo/nearest-machines` | Not wired | Returns feasible machines ranked by travel minutes with `is_nearest` | Added BE endpoint + wired into `ScheduleDialog.tsx` (`CODE · at Village · N min away ★ Nearest`). |
| `PUT /api/v1/machines/{id}/location` | Not wired | Moves machine to village/depot, audit-logged, emits `machine_location_updated` | Added BE endpoint + wired into map machine popup (`Move machine` + `Return to yard`). |
| `POST /api/v1/geo/fleet/shuffle` & `POST /api/v1/dev/demo/booking-burst` | Disabled stubs in `DevDemoDrawer.tsx` | Owner-only, gated by `DEMO_TOOLS=true` (403 `DEMO_TOOLS_DISABLED` when off) | Wired into `DevDemoDrawer.tsx` along with breakdown, rain slider, daily tasks, and allocate-next. |
| `ToolStatus` / `PaymentMethod` / `InvoiceOut` | Legacy draft names (`rented`, `invoice_number`, `paid_amount`) | BE uses `out`, `number`, `paid`, includes `other` | Documented; `schema.d.ts` regenerated from `openapi.json` (`119 paths`). |

---

## 4. Endpoints Covered by UI vs Unused

- **Covered in active UI:** `/health`, `/auth/*`, `/geo/meta`, `/geo/villages`, `/geo/roads`, `/geo/fleet`, `/geo/route`, `/geo/travel-matrix`, `/geo/day-plan`, `/geo/check-feasibility`, `/geo/nearest-machines`, `/geo/fleet/shuffle`, `/geo/settings`, `/dev/demo/booking-burst`, `/machines/{id}/location`, `/machines`, `/bookings`, `/bookings/queue`, `/bookings/{id}/schedule`, `/bookings/{id}/reschedule`, `/availability`, `/fairqueue/queue`, `/fairqueue/bookings/{id}/explain`, `/fairqueue/config`, `/fairqueue/overrides`, `/fairqueue/allocate-next`, `/fairqueue/my-position`, `/public/queue`, `/dashboard/summary`, `/dashboard/machines`, `/dashboard/dues-by-village`, `/reports/share`, `/exports/{dataset}.csv`, `/admin/run-daily-tasks`, `/jobs/*`, `/farmers/*`, `/billing/*`, `/tools/*`.
- **Available in API but not yet surfaced in dedicated UI dialogs:** `/fairqueue/simulate`, `/fairqueue/compare`, `/fairqueue/decisions`, `/geo/matrix-table`, `/geo/rebuild-matrix` (available via admin API / demo scripts).

---

## 5. Assumptions

1. **In-service yard machines:** `scripts/seed_fleet_positions.py` marks 1 rotavator and 1 seed drill in the yard as `in_service` so all 8 tractors remain available for scheduling demos and benchmarks.
2. **Origin rule fallback:** When a machine has no earlier allocation that day, `check_resource_travel` and `get_day_plan` start from `machine.current_village_id` (falling back to depot). Operators start from `operator.home_village_id` (falling back to depot).
3. **Offline MSW snapshot:** Because outbound TCP `5432` to Supabase timed out and Docker was stopped in this environment, `frontend/src/mocks/snapshot.json` was generated with `python -m scripts.export_demo_snapshot --offline` using the exact same `data/geo_static.json`, `app.algorithms.dijkstra.all_pairs`, and `compute_fleet_assignment` logic. Run `python -m scripts.export_demo_snapshot` (without `--offline`) once connected to Postgres to refresh from the live DB.
4. **Demo tools gating:** `DEMO_TOOLS` defaults to `false` in `app/core/config.py` and `.env.example`, and is enabled only in untracked local `.env` / `frontend/.env.local`.

---

## 6. Five-Minute Demo Checklist

1. Open `/` as `owner@dharti.test` (`Passw0rd!`) → confirm 7 Indore villages + 1 depot (`"N in yard"` badge) fit neatly on the hero map.
2. Click a segment on **"Fleet at a glance"** ring chart (e.g. `Deployed`) → non-matching markers dim on the map.
3. Open **Demo Controls** drawer → click **Shuffle fleet positions** → markers reposition and toast confirms count.
4. Click **Create 20 bookings burst** → navigate to `/bookings/queue`.
5. Expand **Why this order?** on a booking → inspect FairQueue factor bars (`U`, `W`, `F`, `G`, `D`) and Hindi explanation.
6. Click **Allocate next (preview)** → inspect dry-run plan → **Confirm & Schedule**.
7. Open **Schedule** on a pending booking → observe `"CODE · at Village · N min away ★ Nearest"`. Trigger a tight slot to verify the `TRAVEL_INFEASIBLE` dialog and one-click alternative.
8. Log in as operator (`+919826000001`, OTP `123456`) → start job, log downtime, upload photo, complete job.
9. Log in as farmer (`+919826100001`, OTP `123456`) → verify **My Queue Position** card and confirm completed job → invoice generated.
10. Open `/queue` (logged out) → confirm anonymised public queue with zero names, phone numbers, or amounts.

---

## 7. Known Gaps & Honest Verification Status

### Verified & Passing on This Host
- Backend `ruff check app scripts tests` and `ruff format --check` → **0 errors**.
- Backend `scripts/export_openapi.py` → **`openapi.json` (119 paths)** synced to `frontend/contracts/openapi.json`.
- Backend pure tests (`test_fairqueue_algorithms.py`, `test_georoute_algorithms.py`, `test_geo_graph.py`, pure fleet assignment test) → **14 passed**.
- Frontend `npm run check:contract` → **OK (119 paths matched)**.
- Frontend `npm run typecheck` → **0 errors**.
- Frontend `npm run lint` (`--max-warnings 0`) → **0 errors, 0 warnings**.
- Frontend `npm run test` (Vitest, incl. `geoCoords.test.ts` within 1 km check) → **3 files / 12 tests passed**.
- Frontend `npm run build` and `npm run build:mock` → **both succeeded**.

### Blocked in This Environment (Not Run Here — Wired in GitHub Actions CI)
- Outbound TCP ports `5432` and `6543` to Supabase pooler (`aws-1-eu-west-1.pooler.supabase.com`) timed out, and local Docker Desktop service is stopped with no local Postgres installed.
- Therefore **not executed locally**:
  - `alembic upgrade head` (applying `0007_machine_locations.py`)
  - Live `scripts/seed.py --demo` / `make seed-demo`
  - Postgres-backed `pytest` integration tests (`tests/test_fleet_positions.py` DB tests and existing DB suites)
  - Live `npm run e2e:real` Playwright run and `docs/screens/*.png` screenshot capture
- All of the above are wired into `.github/workflows/ci.yml` (`lint-and-test`, OpenAPI drift check, and `e2e-real` with a `postgres:16` service).
