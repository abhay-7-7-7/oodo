# Dharti Agri Rentals — Product Inventory

> Factual inventory generated directly from the codebase in `d:\oodo` (`backend` + `frontend`). No passwords, keys, tokens, or connection strings are included. Items that could not run live in this environment (remote PostgreSQL TCP `5432` timeouts) are explicitly marked `UNKNOWN (live DB unreachable)`.

---

## 1. One-Page Summary

**Product (3 sentences):** Dharti Agri Rentals is a farm-machinery rental, dispatch, evidence-billing, and weather-demand management platform built for small farmers across 7 villages around Indore, Madhya Pradesh (`data/geo_static.json`, `README.md`). It replaces phone-notebook scheduling and dispute-prone paper receipts with travel-aware scheduling (`GeoRoute`), transparent priority queuing (`FairQueue`), tamper-evident job completion (`FieldProof`), and rule-based rainfall planning (`AgriPulse`). It serves five distinct user roles across a desktop operations portal and Hindi-first mobile views for operators and farmers (`frontend/src/routes/AppRoutes.tsx`).

**Problem Statement Answered:** Eliminates double-booked machines, late arrivals from unmodeled village travel delays, opaque favoritism in booking queues, lost missed-call/WhatsApp requests, billing disputes over hour meters/field acres, and reactive fleet shortages after monsoon triggers (`README.md`, `docs/COVERAGE_MATRIX.md`).

**Tech Stack:**
- **Frontend (`frontend/package.json`):** React `18.3.1`, TypeScript `5.7.2`, Vite `5.4.11`, Tailwind CSS `3.4.17`, `gisketch-neumorphism` `2.0.0`, TanStack Query `5.62.11`, Zustand `5.0.2`, React Hook Form `7.54.2` + Zod `3.24.1`, React Router `6.28.1`, Leaflet `1.9.4` + `react-leaflet` `4.2.1`, Recharts `2.15.0`, `i18next` `24.2.0` / `react-i18next` `15.2.0`, `big.js` `6.2.2`, `date-fns-tz` `3.2.0`, MSW `2.6.8`.
- **Backend (`pyproject.toml`):** Python `3.12+`, FastAPI `>=0.115.0`, SQLAlchemy `2.0.36+` (sync), psycopg `3.2.3+`, Alembic `1.14.0+`, Pydantic `2.9.0+`, PyJWT `2.9.0+`, bcrypt `4.2.0+`, Pillow `>=10.0.0`, httpx `>=0.27.0`.
- **Database & Hosting/Tooling:** PostgreSQL 16/17 (Supabase session pooler port `5432`, `btree_gist` extension), Docker Compose (`Dockerfile`, `docker-compose.yml`), `ruff`, `pytest` + `hypothesis` + `pytest-cov` + `networkx` + `shapely`, ESLint + Prettier, Vitest, Playwright + `@axe-core/playwright`, GitHub Actions (`.github/workflows/ci.yml`, `.github/workflows/frontend-ci.yml`).

**Verified Codebase Counts:**

| Metric | Count | Source / Command |
|---|---:|---|
| OpenAPI paths / HTTP operations | `171` paths / `210` operations | `openapi.json` |
| Database tables (SQLAlchemy metadata) | `58` tables | `app/models.py` (`Base.metadata.tables`) |
| Alembic migrations | `10` (`0001_initial` → `0010_demo_polish_activity_and_indexes`) | `alembic/versions/` |
| Backend modules / pure algorithm files | `16` modules / `18` algorithm files | `app/modules/`, `app/algorithms/` |
| Frontend routes (`<Route path=...>`) | `62` routes | `frontend/src/routes/AppRoutes.tsx` |
| Frontend shared component / feature files | `16` shared `.tsx` / `53` feature `.tsx` | `frontend/src/components/`, `frontend/src/features/` |
| i18n translation keys (EN & HI) | `523` keys (`100%` parity) | `npm run i18n:check` (`en.ts`, `hi.ts`) |
| Backend tests (`test_*.py`) | `77` test functions (`18` files); `38` non-DB unit tests passed locally | `tests/` |
| Backend algorithm test coverage | `96%` (`1,372` stmts, `55` missed) | `pytest --noconftest --cov=app/algorithms` |
| Frontend Vitest tests | `33` tests (`8` files, all passed) | `npm test` |
| Frontend Playwright E2E tests | `12` MSW specs (passed) + `7` `real.spec.ts` specs | `npm run test:e2e`, `frontend/e2e/real.spec.ts` |
| Lines of Code (LOC) | Backend `app/`: `26,394` (`*.py`); Frontend `src/`: `35,544` hand-written (`50,761` incl. `schema.d.ts`) | Line count over `app/` & `frontend/src/` |

---

## 2. Users and Their Logins

| Role | Can Do | Cannot Do | Shell / Layout | Demo Persona(s) & Login Method (`scripts/seed_showcase.py`, `scripts/seed.py`) |
|---|---|---|---|---|
| **owner** | Full access across all 16 modules, admin settings, FairQueue config & overrides (`pin_top`/`demote`), FieldProof settings & billing adjustments, Geo settings/roads/rebuild, `DEMO_TOOLS` (`/dev/demo/*`, `/geo/fleet/shuffle`, `/demo`). | N/A (highest privilege). | `StaffShell` (desktop sidebar + topbar) | **Vikram Joshi** (`owner@dharti.test` — email + password in `.env.example`) |
| **manager** | Operational admin: farmers, fields, groups, villages, inbox, bookings, schedule, FairQueue queue/allocate, FieldProof review (`approve`/`adjust`/`reject`), AgriPulse plans/triggers/outreach, fleet, tools, billing, reports. | Owner-only routes (`403`): FairQueue config & overrides, FieldProof settings & `adjust-billing`, Geo settings/speed/roads/rebuild, `DEMO_TOOLS` actions. | `StaffShell` (desktop sidebar + topbar) | **Anita Sharma** (`manager@dharti.test` — email + password in `.env.example`) |
| **mechanic** | Fleet & workshop routes: machines list/detail, report/resolve breakdowns, service logs, spare parts & stock adjustments, fuel logs (`mechanicAllowed: true`). | Admin/finance/bookings/FairQueue/AgriPulse/FieldProof review/Demo routes (`RequireRole` redirects to `/403`, sidebar hides non-mechanic items). | `StaffShell` (filtered Fleet-only sidebar, lands on `/fleet/machines`) | **Rakesh Yadav** (`mechanic@dharti.test` — email + password in `.env.example`) |
| **operator** | Mobile Today jobs, start/downtime/photo/complete/amend FieldProof jobs, log fuel, report breakdowns, view own payroll/earnings & profile. | Staff portal, booking creation/scheduling, billing, admin tools. | `OperatorShell` (mobile-first, bottom 5-tab nav, Hindi default) | **Mohan Singh** (`+919826000001`), **Dinesh Chouhan** (`+919826000002` — phone + dev OTP) |
| **farmer** | Mobile Home, AgriPulse rain alerts, book machine wizard, live FairQueue position, cancel own open booking, confirm/dispute completed job, UPI bill links & calculation accordion, tool rentals, view profile/fields/notifications/activity. | Staff portal, operator portal, admin field/farmer `PATCH` endpoints (live backend returns `403`, UI shows office-contact message; MSW mock allows CRUD). | `FarmerShell` (mobile-first, bottom 6-tab nav, Hindi default) | **Ramesh Patel** (`+919826100001`), **Kailash Verma** (`+919826100002`, Sarpanch), **Sunita Bai** (`+919826100003`), **Bhanwar Singh**, **Meena Devi** (phone + dev OTP) |

---

## 3. Screen-by-Screen Inventory

### Global Features (Available Across Shells)
- **Command Palette (`Ctrl+K` / `⌘K`):** Quick jump search across staff pages (`CommandPalette.tsx`, opens via topbar search button or `⌘K`, no API call).
- **Language Toggle (`EN` / `हिं`):** Switches `i18next` between English and Hindi, persisted per `?frame=` namespace (`uiStore.ts`, `storageNamespace.ts`).
- **Theme Toggle:** Switches light (warm cream) and dark (charcoal-green) tokens (`uiStore.ts`, `styles/index.css`).
- **Notifications Bell:** Topbar badge polling `GET /api/v1/notifications?limit=10`, clicks navigate to `/notifications` (`StaffShell.tsx`).
- **Offline Demo Fallback Banner:** `ServerStatusBanner.tsx` checks `GET /api/v1/health`; on network failure offers **Retry** and **Use offline demo data** (starts MSW dynamically, sets `localStorage.dharti_offline_demo=true`, displays `"Demo data (offline snapshot active)"` ribbon with **Reconnect live backend**).
- **Impact Drawer (`BookingImpactDrawer.tsx`):** Global right slide-over triggered by new booking toast on `LiveActivityFeed` or **Impact** buttons on Queue/Activity, calling `GET /api/v1/bookings/{id}/impact`.
- **Print Views & CSV Exports:** Print CSS (`@media print` in `styles/index.css`) hides nav/header/`.no-print` for Invoices, Evidence Packs, AgriPulse Plans, and Public Reports; CSV export downloads via `GET /api/v1/exports/{dataset}.csv`.

---

### Staff Shell (`StaffShell`, desktop sidebar + topbar)

| Route | Screen Name | Roles | Purpose | Visible Controls & API Calls | Data Displayed & Source | Empty / Error / Offline & Cross-Module Effects | Click Path from Login |
|---|---|---|---|---|---|---|---|
| `/` | Dashboard | Owner, Manager | Live operations overview across KPIs, fleet map, rain watch, evidence integrity, activity, and dues. | Period toggle (`today\|week\|season` → `GET /dashboard/summary`); Fleet ring filter & village bar click (focuses `<GeoMap>`); **Share** (`POST /reports/share`); **Export** dropdown (`GET /exports/{dataset}.csv`); **Open Scheduler / Full Map** links; embedded `LiveActivityFeed` (`GET /activity` 2s/15s + Pause). | KPIs (`dashboard/summary`), Fleet locations (`geo/fleet`), Dues (`dashboard/dues-by-village`), Machines (`dashboard/machines`), Rain top-3 (`agripulse/overview`), FieldProof stats (`fieldproof/stats`), Today schedule (`bookings`), Activity (`activity`). | Map falls back to `"map tiles unavailable"` plain mode on tile errors; unreachable backend triggers `ServerStatusBanner`. | Default landing for Owner/Manager. |
| `/activity` | Live Activity Feed | Owner, Manager | Real-time bilingual audit stream with module filters and ripple impact triggers. | Module filter buttons (`all`, `bookings`, `fairqueue`, `georoute`, `fieldproof`, `agripulse`, `billing`, `fleet`, `tools` → `GET /activity?module=`); **Pause/Resume** toggle; **See Impact** (opens `BookingImpactDrawer`); entity link button. | `ActivityEventOut` rows (EN/HI title & detail, severity, relative IST time) from `GET /activity`. | `EmptyState` when 0 events; `ErrorState` + Retry; polls 2s when `demo_tools=true`, 15s otherwise. Booking arrivals trigger toast opening Impact Drawer. | Sidebar → Overview → **Live Activity**. |
| `/features` | All Features Directory | Owner, Manager | Hub directory listing every Dharti module route for quick discovery. | Feature cards navigating to each module route (no API calls). | Static route catalog (`FeatureDirectoryPage.tsx`). | N/A. | Sidebar → Overview → **All Features**. |
| `/map` | GeoRoute Coverage Map | Owner, Manager | Interactive 7-village + depot map for fleet tracking, road speeds, reachability, route ETA, and day replay. | **Fly to village** `Combobox`; layer tabs (`demand\|dues\|fleet\|roads\|reach\|rain`); **Route** origin/dest/speed profile (`GET /geo/route`); **Move machine** (`PUT /machines/{id}/location`); **Day Replay** Play/Pause, `1x/4x/16x`, `DatePicker`, machine select (`GET /geo/day-plan`); Zoom `+`/`-`/fit (`GET /geo/meta`). | Villages (`geo/villages`), Roads (`geo/roads`), Fleet (`geo/fleet`), Travel matrix (`geo/travel-matrix`). | Offline tile error hides OSM tiles cleanly; moving a machine updates `/geo/fleet`, nearest-machine ranking, and emits `activity_events`. | Sidebar → Overview → **GeoRoute Map**. |
| `/agripulse` | AgriPulse Command Center | Owner, Manager | Monitor village rainfall accumulation, play scenarios, detect crossings, and launch demand/capacity plans. | Scenario select + **Start scenario** (`POST /agripulse/simulation/start`); **Advance 1d / 3d** (`POST /agripulse/simulation/advance`); **Reset** (`POST /agripulse/simulation/reset`); **Evaluate now** (`POST /agripulse/evaluate`); **Sync weather** (`POST /agripulse/rainfall/sync`); **Create plan** / **Dismiss** triggers (`POST /agripulse/plans`). | `data_source` chip, `SIMULATED` banner, 7 circular gauges + 12-day sparklines (`agripulse/overview`), `<GeoMap initialLayer="rain">` with `MOVE_MACHINE` arrows. | Shows `SimulatedBanner` when `simulated`; `open_meteo` failures serve cached data with `stale=true`; advancing simulation creates `demand_triggers` & farmer alerts. | Sidebar → AgriPulse → **Command center**. |
| `/agripulse/plans`, `/agripulse/plans/:id` | AgriPulse Plan Workspace | Owner, Manager | Compare rainfall-triggered demand against fleet capacity, run What-If sliders, and apply relocations/allocations/outreach. | Service selector; 5 normalized daily-profile sliders + adoption/utilisation/shift sliders (400ms debounced `POST /agripulse/plans/preview`); **Reset defaults**; **Approve** / **Discard** (`POST .../approve\|discard`); Recommendation **Apply**/**Dismiss**; **Apply allocations** (`POST .../apply-allocations`); **Preview / Send Outreach** (`POST .../notify-farmers`); **Print**. | `AgriPulsePlan` / `AgriPulsePlanPreview`, Recharts composed chart + accessible table, `FairQueue` explanations (`fairqueue/bookings/{id}/explain`). | Shows `Estimate` & `Assumption` badges; `"Preview (not saved)"` ribbon on slider edits; applying `MOVE_MACHINE` updates `machines.current_village_id`. | Sidebar → AgriPulse → **Plans** (or **Create plan** from `/agripulse`). |
| `/agripulse/maintenance` | AgriPulse Maintenance Outlook | Owner, Manager | Rule-based service-due projection and 90-day breakdown MTBF risk table. | Window date pickers (`GET /agripulse/maintenance/outlook?window_start&window_end`); row click opens detail drawer (`GET /machines/{id}`) + 14-day projection + **Schedule service**. | `AgriPulseMaintenanceMachine` rows (`hours_to_service`, `projected_crossing_date`, `breakdowns_90d`, `mtbf_hours`, `risk_level`, `confidence="rule_based"`). | Displays permanent `"Rule-based indicators..."` banner; `< 3` breakdowns shows `"Insufficient data"` (`mtbf_hours=null`). | Sidebar → AgriPulse → **Maintenance**. |
| `/agripulse/rainfall` | Rainfall Observations & Forecasts | Owner, Manager | Inspect per-village observed/forecast series, log manual gauge readings, and sync Open-Meteo. | Village selector (`GET /geo/villages`); **Log manual gauge** form (`POST /agripulse/rainfall`); **Sync weather** (`POST /agripulse/rainfall/sync`). | Daily rainfall table + Recharts bar/line chart (`GET /agripulse/rainfall?village_id=`). | Shows `data_source` chip & Open-Meteo CC BY 4.0 attribution. | Sidebar → AgriPulse → **Rainfall**. |
| `/agripulse/rules` | AgriPulse Trigger Rules | Owner, Manager | Manage cumulative rainfall, rolling rainfall, and calendar-window trigger rules. | **Add / Edit Rule** modal (`POST /agripulse/rules`, `PUT /agripulse/rules/{id}`), active toggle. | Rules list (`GET /agripulse/rules`). | Validates adoption rate and daily profile weights. | Sidebar → AgriPulse → **Rules**. |
| `/agripulse/settings` | AgriPulse Settings | Owner, Manager | Configure rainfall provider (`simulated\|manual\|open_meteo`) and assumption defaults. | Settings form (`GET/PUT /agripulse/settings`), highlighting `is_assumption` fields. | `AgriPulseSetting` key/value pairs. | Switching provider updates `/agripulse/overview` `data_source`. | Sidebar → AgriPulse → **Settings**. |
| `/bookings/queue` | FairQueue Dispatch Queue | Owner, Manager | Ranked pending booking queue with FLIP reorder animation, factor explainers, and batch allocation. | **Public queue** link; **Queue config** (Owner); **Allocate next (preview)** (`POST /fairqueue/allocate-next` dry run → **Confirm & Schedule**); **Impact** drawer button; **Schedule** (`ScheduleDialog`); **Why this order?** toggle (`GET /fairqueue/bookings/{id}/explain`). | `Paginated<Booking>` from `GET /bookings/queue` with `rank`, `score`, `factors`, `flags`, `urgency_source`, rank delta `▲▼`. | Empty queue shows `"Queue is empty"`; allocating updates bookings, allocations, fleet, and emits activity events. | Sidebar → GeoRoute & FairQueue → **FairQueue**. |
| `/fairqueue/config` | FairQueue Config & Overrides | Owner | Tune 5 scoring weights (`U,W,F,G,D`), parameters, and manage accountable `pin_top`/`demote` overrides. | Weight & param form (`GET/PUT /fairqueue/config`, validates `sum == 1.0`); **Add Override** (`POST /fairqueue/overrides`, min 10-char reason); **Revoke** (`DELETE /fairqueue/overrides/{id}`). | Active config, config history, overrides list (`GET /fairqueue/overrides`). | Daily cap (`3/day`) returns `409 OVERRIDE_LIMIT_EXCEEDED`; writes `audit_log`. | Sidebar → GeoRoute & FairQueue → **FairQueue Config**. |
| `/geo-settings` | GeoRoute Settings & Roads | Owner (view Manager) | Edit road speed profiles, rain multiplier, road factors, manage village roads, and rebuild matrix. | Speed profile inputs (`PUT /geo/speed-profiles`); rain multiplier & road factors (`PUT /geo/settings`); Roads CRUD (`POST/PUT/DELETE /geo/roads/admin`); **Rebuild Matrix** (`POST /geo/rebuild-matrix`). | Speed profiles, Geo settings, roads table, `<GeoMap roadPickMode>`. | Any mutation bumps `graph_version` and rebuilds `travel_times` + in-memory cache. | Sidebar → GeoRoute & FairQueue → **GeoRoute Settings**. |
| `/inbox` | Inbound Requests Inbox | Owner, Manager | Capture missed calls, WhatsApp voice/text, and walk-ins so zero farmer requests are lost. | **Log Request** modal (`POST /inbound-requests`); status/channel filters; **Convert to Booking** (`POST /inbound-requests/{id}/convert`); **Dismiss** (`POST .../dismiss`). | `InboundRequest` items (`GET /inbound-requests`). | Converting creates farmer (if new) + booking in FairQueue and marks request `converted`. | Sidebar → Operations → **Inbox**. |
| `/bookings` | Bookings List & Bulk Group | Owner, Manager | Filter all bookings, create single or group-batch bookings, schedule, or cancel. | Search/status/date filters (`GET /bookings`); **New Booking** (`/bookings/new`); **Group Bulk Booking** dialog (`POST /bookings/bulk`); **Schedule** (`ScheduleDialog`); **Cancel** (`POST /bookings/{id}/cancel`). | `Paginated<Booking>` table with status badges & area. | Empty state offers create booking CTA; cancelling releases allocations & updates queue. | Sidebar → Operations → **Bookings**. |
| `/bookings/new` | Booking Wizard (Staff) | Owner, Manager | 5-step guided booking creation (`Farmer → Field → Service → Date → Review`). | Farmer `Combobox` + inline create (`POST /farmers`); Field select + inline `AreaInput` (`POST /fields`); Service cards (`GET /services`); DatePicker + window radio; **Submit** (`POST /bookings`). | Farmers, villages (`bigha_to_acre`), fields, services. | Shows `ErrorState` on failure; created booking enters FairQueue and triggers Impact toast. | Bookings → **New Booking**. |
| `/bookings/:id` | Booking Detail & Impact Tab | Owner, Manager | Inspect booking lifecycle, allocations, and full cross-module ripple impact. | **Overview \| Impact** tabs (`BookingImpactView` → `GET /bookings/{id}/impact`); **Schedule / Reschedule** (`ScheduleDialog`); **Unschedule** (`POST /bookings/{id}/unschedule`); **Cancel**; links to Farmer/Job/Invoice. | `Booking` detail (`GET /bookings/{id}`) + 5-step `Timeline`. | `404` renders `EmptyState`. | Click any booking row. |
| `/schedule` | Dispatch Scheduler | Owner, Manager | Day-view timeline per machine/operator with drag-and-drop and `409 TRAVEL_INFEASIBLE` resolution. | Date prev/today/next; resource type filter; draggable unscheduled queue cards; timeline drop/click **Schedule** (`ScheduleDialog` → `GET /availability`, `GET /geo/nearest-machines`, `POST /geo/check-feasibility`, `POST /bookings/{id}/schedule`); **Unschedule**; conflict modal (`ScheduleConflictDialog`). | Day timeline (`GET /schedule`), unscheduled queue, travel gap hatch indicators. | Scheduling conflict opens `ScheduleConflictDialog` with `needed_minutes`, `available_minutes`, `earliest_feasible_start`, and up to 3 one-click alternatives. | Sidebar → Operations → **Scheduler**. |
| `/jobs`, `/jobs/:id` | Jobs List & Detail (+ FieldProof Tab) | Owner, Manager | Monitor field jobs, log downtime, resolve disputes, and audit FieldProof evidence/hash chains. | Filter by status (`GET /jobs`); on `/jobs/:id`: **Overview \| FieldProof Evidence** tabs (`StaffEvidenceTab`); **Add Downtime** (`POST /jobs/{id}/downtime`); **Confirm / Resolve Dispute** (`POST /jobs/{id}/confirm\|resolve`); **Verify Now** (`GET .../verify-chain`); **Diff** (`GET .../diff`); **Merkle Proof** (`GET .../proof`); **Evidence Pack JSON / Print**. | `Job` (`GET /jobs/{id}`), `FieldProofJobDetailResponse` (`GET /fieldproof/jobs/{id}`), evidence gallery with duplicate links, Leaflet boundary polygon map. | Broken chain highlights exact broken `seq` in red; verifying combine job auto-creates straw reaper follow-up booking & generates GST-free invoice. | Sidebar → Operations → **Jobs** → row. |
| `/evidence/review` | FieldProof Review Queue | Owner, Manager | Review `needs_review` and `disputed` jobs with critical flags before billing. | Filter tabs; **Review** button opening `ReviewPanelDialog` (`approve\|adjust\|reject` with min 10-char reason + adjusted hours/acres → `POST /fieldproof/records/{id}/review`). | `ReviewQueueItem` list (`GET /fieldproof/review-queue`) with flag severity badges. | Approving/adjusting verifies job and issues GST-free invoice (`DH-YYYY-NNNNNN`); rejecting returns job to `completed` for operator amendment. | Sidebar → Operations → **Evidence Review**. |
| `/farmers`, `/farmers/:id` | Farmers Directory & Detail | Owner, Manager | Manage farmers, groups, fields, work history, and dues ledger + FIFO payments. | Search/village filters (`GET /farmers`); **Add Farmer** (`POST /farmers`); on `/farmers/:id`: **Add Field** (`POST /fields`), **Record Payment** (`FifoPaymentDialog` → `POST /farmers/{id}/payments`), History & Ledger tabs (`GET /farmers/{id}/history\|ledger`). | `Paginated<Farmer>`, fields, bookings/jobs history, invoices & payments. | Phone deduplication returns existing farmer (`is_existing=true`); FIFO payment allocates oldest-first across unpaid invoices. | Sidebar → People → **Farmers**. |
| `/groups` | Farmer Groups & Rates | Owner, Manager | Manage Sarpanch farmer groups and negotiated per-service override rates. | **Create Group** (`POST /farmer-groups`); **Set Group Rate** (`POST /farmer-groups/{id}/rates`). | `FarmerGroup` list with member count & `GroupRate` pills. | Group rates override standard service rates in bookings & billing. | Sidebar → People → **Farmer Groups**. |
| `/villages` | Villages & Coordinates | Owner, Manager | Manage the 7 villages, `bigha_to_acre` conversion factors, and map pins. | **Edit Factor / Name** (`PATCH /villages/{id}`); **Pin on Map** (`<GeoMap pickCoordsMode>` → `PUT /geo/villages/{id}/coordinates`). | `Paginated<Village>` (`is_depot=false` farmer villages + depot badge). | Updating coordinates triggers GeoRoute matrix rebuild. | Sidebar → People → **Villages**. |
| `/operators` | Operators, Leaves & Payroll | Owner, Manager | Manage operators, machine skills, shifts, leaves, and hourly payroll payouts. | **Add Operator** (`POST /operators`); **Manage Leaves** (`GET/POST /operators/{id}/leaves`); **Payroll** period (`GET /operators/{id}/payroll`) + **Pay** (`POST .../payroll/pay`). | `Operator` cards with skills, shift hours, `works_days`, `home_village_id`. | Paying payroll creates an `operator_pay` expense entry. | Sidebar → People → **Operators**. |
| `/fleet/machines`, `/fleet/machines/:id` | Fleet Machines & Detail | Owner, Manager, Mechanic | Track 25 machines, current village locations, service dues, fuel, and breakdowns. | Status/type filters (`GET /machines`); **Add Machine** (`POST /machines`); **Move** (`PUT /machines/{id}/location`); **Log Service** (`POST /machines/{id}/service-logs`); **Log Fuel** (`POST /fuel-logs`); **Report Breakdown** (`POST /machines/{id}/breakdowns`). | Machines (`GET /machines`), service-due alerts (`GET /machines/service-due`), detail history (`GET /machines/{id}`). | Breakdown marks machine `broken`, releases future allocations, returns bookings to `requested`, and notifies farmers + mechanic in Hindi. | Sidebar → Fleet → **Machines** (Mechanic lands here). |
| `/fleet/breakdowns` | Breakdowns Log | Owner, Manager, Mechanic | Track open and resolved machine breakdowns. | Filter open/all; **Resolve Breakdown** modal (`POST /breakdowns/{id}/resolve`). | Breakdown list (`GET /breakdowns`). | Resolving restores machine status to `available` and logs resolution notes. | Sidebar → Fleet → **Breakdowns**. |
| `/fleet/spare-parts` | Spare Parts Inventory | Owner, Manager, Mechanic | Track spare parts stock and reorder alerts. | **Add Part** (`POST /spare-parts`); **Adjust Stock** (`POST /spare-parts/{id}/adjust`). | `SparePart` table (`GET /spare-parts`), low-stock highlights (`qty_on_hand <= reorder_level`). | Low-stock count surfaces in dashboard KPIs and AgriPulse `SPARES_LOW` checks. | Sidebar → Fleet → **Spare Parts**. |
| `/fleet/fuel` | Fuel Logs | Owner, Manager, Mechanic | Monitor diesel refills, litres, costs, and meter readings per machine. | Machine filter + **Log Fuel** dialog (`GET/POST /fuel-logs`). | Fuel entries (`GET /fuel-logs`). | Contributes to machine running cost on Dashboard (`dashboard/machines`). | Sidebar → Fleet → **Fuel**. |
| `/tools` | Small Tool Rentals | Owner, Manager | Checkout & return battery sprayers and water pumps with ₹1,000 refundable deposit. | **Checkout Tool** (`POST /tool-rentals/checkout`); **Return Tool** with live late-day/damage/refund preview (`POST /tool-rentals/{id}/return`). | Tool availability (`GET /tool-items/availability`), rentals list (`GET /tool-rentals`). | Late days (`24h` blocks past `due_at`) auto-generate a ₹300/day GST-free invoice; damaged condition moves tool to `repair`. | Sidebar → Tools → **Small Tools**. |
| `/billing`, `/billing/invoices/:id`, `/dues` | Billing, Invoices & Ageing Dues | Owner, Manager | Issue/inspect zero-GST invoices, record payments, set promise dates, and chase overdue buckets. | Invoice filters (`GET /invoices`); `/billing/invoices/:id`: **Record Payment**, **Set Promise Date** (`POST .../promise`), **Void** (`POST .../void`), **Adjust Billing** (Owner → `POST /fieldproof/jobs/{id}/adjust-billing`), **Print**; `/dues`: bucket/village view (`GET /dues`), **Reminders** (`GET /reminders/due`). | Sequential `DH-YYYY-NNNNNN` invoices, `calc_breakdown`, `replaced_by_invoice_id`, `0-30`, `31-90`, `90+` buckets. | All invoices enforce `tax = "0.00"` (`Machine hire for farming: no GST`); payments update farmer `outstanding_balance`. | Sidebar → Money → **Billing** / **Dues**. |
| `/finance` | Expenses, Loans & Subsidies | Owner, Manager | Track diesel/maintenance/payroll expenses, EMI loans, and 40% machinery subsidies. | Tabs (`Expenses \| Loans \| Subsidies`); **Add/Delete Expense** (`GET/POST/DELETE /expenses`); **Pay EMI** (`POST /loans/{id}/pay`); **Update Subsidy** (`PATCH /subsidies/{id}`). | Expense rows, Loan EMI progress bars, Subsidy claim stage badges (`not_filed→filed→approved→received`). | Paying EMI decrements `emis_remaining` and records an `emi` expense. | Sidebar → Money → **Finance**. |
| `/reports` | Reports & Exports | Owner, Manager | View financial/utilisation charts and export all 8 datasets as CSV. | Period toggle (`today\|week\|season`), Recharts revenue/expense charts, **Export CSV** buttons (`GET /exports/{dataset}.csv`). | `dashboard/summary`, `dashboard/dues-by-village`. | Produces RFC CSV downloads for accounting/audit. | Sidebar → Money → **Reports**. |
| `/notifications`, `/audit-log`, `/services`, `/settings` | System Administration | Owner, Manager | View Hindi notification log, append-only audit trail, edit service rates, run daily tasks, and manage FieldProof anchors/settings. | **Run Daily Tasks** (`POST /admin/run-daily-tasks`); Service rate editor (`PATCH /services/{id}`); FieldProof thresholds (`GET/PUT /fieldproof/settings`), Merkle anchors (`GET /fieldproof/anchors`, `POST .../compute`, `GET /fieldproof/verify-anchor`). | `notifications`, `audit_log`, `services`, `fieldproof_settings`, `fieldproof_anchors`. | Audit log rows are immutable append-only (`before`/`after` JSONB); editing rates affects future bookings. | Sidebar → System. |

---

### Operator Shell (`OperatorShell`, mobile-first, Hindi default, 44px targets)

| Route | Screen Name | Roles | Purpose | Visible Controls & API Calls | Data Displayed & Source | Empty / Error / Offline & Cross-Module Effects | Click Path from Login |
|---|---|---|---|---|---|---|---|
| `/operator/today`, `/operator/jobs` | Operator Today Jobs | Operator | Mobile list of assigned/in-progress/completed jobs with 1-tap start/continue and breakdown report. | Job cards navigating to `/operator/jobs/:id`; quick **Breakdown** shortcut (`POST /machines/{id}/breakdowns`). | Operator's jobs (`GET /jobs`). | Empty state when no jobs assigned today. | Default landing for Operator (`+919826000001` + OTP). |
| `/operator/jobs/:id` | Operator Job Flow (FieldProof) | Operator | Start job with meter + GPS, log downtime, trace field boundary, upload SHA-256 photos, and submit immutable completion record. | **Start**: start meter, optional meter photo (`POST /fieldproof/evidence`), GPS accuracy chip + Retry (`POST /jobs/{id}/start`); **Downtime** (`POST /jobs/{id}/downtime`); **Complete 4-step Stepper**: End meter → Area + **Trace field boundary** (`BoundaryTracerModal`, live GPS `watchPosition` / **Simulate trace**) → Field photo (`SHA-256` computed in browser) → Review & Indicative Bill (`POST /jobs/{id}/complete` w/ UUID `client_record_id`); **Correct this record** within amend window (`POST /fieldproof/jobs/{id}/amend`). | Job detail (`GET /jobs/{id}`), FieldProof versions & flags (`GET /fieldproof/jobs/{id}`). | Blocks submission if `field_after` photo missing (`422`); flags `PHOTO_DUPLICATE` / `METER_GAP` route job to `needs_review`; completion updates machine `current_village_id` and creates `job_records` v1. | Operator Today → tap any job card. |
| `/operator/fuel` | Operator Fuel Log | Operator | Record diesel fills directly from the field. | Machine select, litres, amount, meter reading form (`POST /fuel-logs`). | Assigned machines & recent fuel entries (`GET /fuel-logs`). | Updates machine running cost on Dashboard. | Operator bottom nav → **Fuel**. |
| `/operator/earnings` | Operator Earnings | Operator | Check hours worked and payroll due for selected period. | Date range pickers (`GET /operators/{opId}/payroll?from&to`). | Hours summary, hourly rate, payable amount. | Read-only for operator; staff pays from `/operators`. | Operator bottom nav → **Earnings**. |
| `/operator/profile` | Operator Profile | Operator | View operator skills, shift hours, language/theme toggles, and sign out. | Language toggle, theme toggle, **Sign out**. | Operator user & shift profile (`useAuthStore`). | Clears session on logout. | Operator bottom nav → **Profile**. |

---

### Farmer Shell (`FarmerShell`, mobile-first, Hindi default)

| Route | Screen Name | Roles | Purpose | Visible Controls & API Calls | Data Displayed & Source | Empty / Error / Offline & Cross-Module Effects | Click Path from Login |
|---|---|---|---|---|---|---|---|
| `/farmer/home` | Farmer Home | Farmer | Single-screen summary: AgriPulse weather alerts, pending job confirmations, dues, live queue rank, next job, and friendly updates. | Dismissible weather alert **Book now** (prefills `/farmer/book`); `FarmerConfirmCard` (`POST /jobs/{id}/confirm` w/ `record_hash`, gallery, mini-map, Dispute chips); Dues tile; **Book Machine** CTA. | `GET /agripulse/my-alerts`, `GET /jobs?status=completed`, `GET /farmers/{id}`, `GET /fairqueue/my-position` (polls 10s, **no raw scores**), `GET /bookings`, `GET /activity/farmer`. | Handles `409 STALE_RECORD` by refetching and showing operator amendment banner + `/diff` highlights; confirming clean job issues zero-GST invoice. | Default landing for Farmer (`+919826100001` + OTP). |
| `/farmer/book` | Farmer Booking Wizard | Farmer | Guided booking with Bigha/Acre live conversion, Hindi service cards, and animated post-submit checklist. | Field cards + inline add (`POST /fields`); Service cards with EN/HI descriptions; DatePicker + window; **Submit** (`POST /bookings`); Post-submit **"What happens next"** checklist polling `/fairqueue/my-position` every 10s + **View My Requests** / **Back to Home**. | `GET /farmers/{id}`, `/farmers/{id}/fields`, `/villages`, `/services`, `/fairqueue/my-position`. | Displays `ErrorState` on booking error; emits booking & FairQueue rank-shift events in staff Live Activity Feed. | Farmer bottom nav → **Book** (or Home CTA). |
| `/farmer/bookings` | My Requests | Farmer | Track live queue positions, 5-stage progress timeline, and cancel pending requests. | AgriPulse weather banner; per-card live `#rank of N` + plain EN/HI reason (polls `GET /fairqueue/my-position` 10s); 5-step progress bar; **Cancel** (`ConfirmDialog` → `POST /bookings/{id}/cancel`). | `GET /bookings?farmer={id}`, `GET /fairqueue/my-position`, `GET /agripulse/my-alerts`. | Cancelling frees queue slot and re-ranks remaining bookings. | Farmer bottom nav → **Requests**. |
| `/farmer/bills` | My Bills & UPI Pay | Farmer | Inspect GST-free invoices, calculation formulas, and pay via UPI deep link. | **"How was this calculated?"** accordion (`FarmerBillCalcAccordion` → `GET /fieldproof/jobs/{job_id}`); **Pay via UPI** (`upi://pay?...`). | `GET /invoices?farmer_id={id}` (`tax = 0.00`). | Displays manual UPI verification note; links to evidence summary. | Farmer bottom nav → **Bills**. |
| `/farmer/tools` | My Tool Rentals | Farmer | Track borrowed battery sprayers/pumps, due dates, and late-day badges. | Read-only rentals list (`GET /tool-rentals`). | Active & returned `ToolRental` rows filtered to farmer. | Highlights overdue days (`tools.daysLate`). | Farmer bottom nav → **Tools**. |
| `/farmer/more` | Profile, Fields, Updates & Settings | Farmer | Edit profile/language, manage saved fields (Acres/Bigha), read updates/notifications, and sign out. | Profile form (`PATCH /farmers/{id}`); **Add / Edit Field** modal (`AreaInput` + crop select → `POST /fields`, `PATCH /fields/{id}`); **Delete Field** (`ConfirmDialog` blocking open bookings → `DELETE /fields/{id}`); Language/Theme toggles; **Sign out**. | `GET /farmers/{id}`, `/villages`, `/farmers/{id}/fields`, `/activity/farmer`, `/notifications`. | On live backend where `PATCH/DELETE` fields/farmers enforce admin roles (`403`/`404`/`405`), shows clear bilingual office-contact notice; full CRUD works in MSW mode. | Farmer bottom nav → **More**. |

---

### Public & Demo-Only Routes

| Route | Screen Name | Roles | Purpose | Visible Controls & API Calls | Data Displayed & Source |
|---|---|---|---|---|---|
| `/login` | Sign In | Public | Staff email/password & Farmer/Operator OTP authentication with farmland branding. | Staff form (`POST /auth/staff/login`) + 3 quick-login buttons (Owner/Manager/Mechanic); OTP tab (`POST /auth/otp/request`, `POST /auth/otp/verify`) + Operator/Farmer quick-fill; EN/हिं + Theme toggles; `ServerStatusBanner`. | Tagline `"Smarter Resources. Fairer Access. Better Farming."`, farmland SVG, API/Mock status. |
| `/queue` | Public FairQueue Board | Public (no auth) | Transparent privacy-safe queue board (zero names, phones, or rupee amounts). | Village filter, manual Refresh (`GET /public/queue`). | Short booking code (`BK-XXXXXX`), village, service, date, rank, approx wait hours, reason, flags. |
| `/r/:token` | Public Shared Report | Public (token) | Read-only snapshot shareable with partners/auditors via expiring token. | Print/PDF button (`GET /public/reports/{token}`). | Summary KPIs, fleet utilization, village dues, expiry timestamp. |
| `/403`, `*` | Forbidden / 404 | Any | Graceful access-denied and missing-page screens with role-aware return button. | **Go to Home** button (`homeRouteForRole`). | Bilingual title & description. |
| `/__kit` | UI Kit Kitchen Sink | Public | Component showcase for `gisketch-neumorphism` controls in light & dark themes. | Buttons, badges, inputs, dialogs, progress bars (no API calls). | Static design token gallery. |
| `/demo` | Judge Demo Split Screen | Owner, Manager (`demo_tools=true` or offline demo) | Side-by-side live demonstration: `390×800` phone iframe (`?frame=demo_phone`) + staff ripple tabs + Golden Path presenter panel. | **Persona switcher** (Ramesh, Sunita, Kailash, Mohan → `POST /auth/otp/verify` into `demo_phone` storage); iframe path pills; collapsible **Golden Path** (`Show me` / `Do it for me` → `booking-burst`, `simulation/advance`, `fast-forward-job`); elapsed timer; **Reset Demo** (`ConfirmDialog` requiring `"RESET"` → `POST /dev/demo/reset-showcase`); Right tabs: `Live Activity`, `FairQueue`, `Map`, `Impact`, `AgriPulse`. | Embedded mobile shell + live backend/MSW state. Disabled (`ErrorState`) if `demo_tools=false` and not offline demo. |
| Topbar `Demo` (`DevDemoDrawer`) | Dev Demo Controls Drawer | Owner, Manager (`VITE_DEMO_TOOLS=true` + `demo_tools=true`) | Quick fault/scenario injection buttons from any staff page. | **Shuffle Fleet** (`POST /geo/fleet/shuffle`), **Booking Burst (20)** (`POST /dev/demo/booking-burst`), **Break Machine** (`POST /machines/{id}/breakdowns`), **Rain Multiplier** slider (`PUT /geo/settings`), **Tamper Evidence** (`POST /dev/demo/tamper`), **Run Monsoon / Advance Day / Gen Demand / Reset Sim**. | Live `geo_settings` & `agripulse/overview`. |

---

## 4. The Four Intelligence Features (plus Live Activity & Impact)

### 4.1 FairQueue (Transparent Priority Dispatch)
- **Problem solved:** Replaces hidden staff favoritism with deterministic, explainable dispatch priority so first-time small farmers aren't starved behind repeat callers, while legitimate group batches and urgent crop windows still move first (`docs/FAIRQUEUE.md`).
- **How it works:** On every queue request, loads pending (`status='requested'`) bookings, seasonal verified job counts, sibling group counts, nearest travel minutes (`TravelTimeProvider`), active config weights/params, and active owner overrides; computes normalized `[0, 1]` factors (`U, W, F, G, D`) statelessly; sorts `pin_top` -> `starvation_guard` (oldest first) -> `IndexedMaxHeap` -> `demote` (`app/algorithms/fairqueue_scoring.py`, `app/modules/fairqueue/service.py`).
- **Formulas & Defaults (`FairQueueWeights`, `FairQueueParams`, `app/algorithms/fairqueue_scoring.py`):**
  - Score: $P = 0.30\,U + 0.25\,W + 0.20\,F + 0.15\,G + 0.10\,D$ (sum $= 1 \pm 10^{-9}$).
  - **Urgency (`U`, `wU=0.30`):** $\text{laxity\_hours} = (\text{deadline} - \text{now}) - \text{est\_duration}$; $U = 1 - \text{clamp}(\text{laxity} / L_{\max}, 0, 1)$, $L_{\max}=168\text{ h}$ (7 days). $\text{laxity} \le 0 \Rightarrow U=1$, `at_risk=true`. No deadline $\Rightarrow U=0$.
  - **Waiting (`W`, `wW=0.25`):** $W = \text{clamp}((\text{now} - \text{created\_at}) / W_{\max}, 0, 1)$, $W_{\max}=72\text{ h}$.
  - **Farmer Fairness (`F`, `wF=0.20`):** $F = 1 / (1 + \text{served\_jobs})$ in current season (Monsoon 1 Jun–31 Oct, Winter 1 Nov–31 Mar).
  - **Group (`G`, `wG=0.15`):** $G = \text{clamp}(\text{pending\_group\_count} / G_{\text{ref}}, 0, 1)$ if `group_id` present and count $\ge G_{\min}=5$ ($G_{\text{ref}}=20$); else $0$.
  - **Distance (`D`, `wD=0.10`):** $D = 1 - \text{clamp}(t_{\text{nearest}} / D_{\max}, 0, 1)$, $D_{\max}=180\text{ min}$ default in `FairQueueParams` (`d_max_minutes = 180.0`; note `docs/FAIRQUEUE.md` cites `90` while `app/algorithms/fairqueue_scoring.py` line 43 sets `180.0` for Indore scale); `fixed` provider $\Rightarrow D=0.5$.
  - **Starvation Guard:** `wait_hours > 96.0` overrides scored ranking (oldest first).
  - **Overrides:** Owner-only `pin_top`/`demote`, min 10-char reason, `max_overrides_per_day = 3`.
- **DSA & Complexity (from scratch in `app/algorithms/`):**
  - `IndexedMaxHeap` (`app/algorithms/indexed_heap.py`): binary max-heap array + `dict` index map; `heapify_from` `O(n)` (Floyd), `push`/`pop`/`update_key`/`remove` `O(log n)`, `top_k` `O(k log n)` non-mutating, `peek`/`contains` `O(1)`.
  - `rank_queue` (`app/algorithms/fairqueue_scoring.py`): `O(n log n)` full stateless sort.
  - `jain_index` (`app/algorithms/fairness_metrics.py`): $\frac{(\sum x)^2}{n \sum x^2}$ in `O(n)`.
- **UI & Endpoints:** Staff `/bookings/queue` (FLIP list + rank deltas + `Why this order?`), `/fairqueue/config`, Public `/queue`, Farmer Home/Bookings/Post-submit checklist (`10s` polling, no raw scores), Impact Drawer/Tab; 14 `/api/v1/fairqueue/*` + `/public/queue` + `/bookings/queue` endpoints.
- **Connections:** Reads `GeoRoute` travel minutes for `D`; accepts `RainfallUrgency` seam from `AgriPulse` (`urgency_source`); `allocate-next` invokes travel-aware `schedule_booking`.
- **Demo Numbers:** Live DB `demo_facts.py` values `UNKNOWN (live DB unreachable locally)`. Pure algorithm tests verify 5,000 bookings rank `< 1 s`.
- **Benchmarks (`docs/fairqueue_benchmark.md` — Seed `20261219`, 1,200 farmers, 600 bookings over 20 days, 8 tractors):**

| Metric | FIFO | FairQueue | Notes |
|---|---:|---:|---|
| Mean wait (h) | 169.07 | 169.07 | Lower is better |
| P95 wait (h) | 286.03 | 286.03 | Lower is better |
| Deadline-miss rate (%) | 62.17 | 57.33 | Lower is better |
| Jain fairness index (wait) | 0.8043 | 0.7931 | Higher is better (FIFO wins slightly on pure wait equality due to urgency jumps) |
| Small-farmer mean wait (h) | 167.58 | 167.47 | <= 5 acres; lower is better |
| Utilisation (%) | 100.0 | 100.0 | Identical capacity |

- **Tests:** `7` pure unit/property/complexity tests (`test_fairqueue_algorithms.py`), `4` API/DB integration tests (`test_fairqueue_api.py`).
- **Limitations:** `U, W, D` are time/context-dependent, so the queue rebuilds per request rather than maintaining a global persistent heap.

---

### 4.2 GeoRoute (Static 7-Village Graph & Travel-Aware Scheduling)
- **Problem solved:** Prevents dispatchers from booking a tractor in Mhow 15 minutes after finishing in Rau, and stops machines from routing across monsoon-damaged mud tracks when a faster highway detour exists (`docs/GEOROUTE.md`).
- **How it works:** Loads `data/geo_static.json` (`Dharti Yard` depot + 7 villages + 11 undirected roads); calculates distances as `haversine_km * 1.3`; computes edge minutes; runs all-pairs Dijkstra into memory + `travel_times` table; under `pg_advisory_xact_lock(resource_id)`, uses binary search over active allocations (defaulting first-of-day origin to `machine.current_village_id`) to validate incoming/outgoing travel legs before inserting `booking_allocations`.
- **Formulas & Defaults (`app/modules/geo/`, `data/geo_static.json`):**
  - $\text{minutes} = (\text{haversine\_km} \times 1.3 / \text{speed\_kmph}) \times 60 \times \text{road\_type\_factor} \times \text{condition\_factor} \times \text{rain\_multiplier}$.
  - Road factors (`geo_settings`): `state_highway = 0.8`, `district_road = 1.0`, `village_road = 1.2`, `kachha = 1.5`; `Betma–Mhow` `kachha` has `condition_factor = 2.0`.
  - Speeds (`speed_profiles`): `tractor / rotavator / seed_drill / straw_reaper = 18 km/h`, `combine_harvester = 12 km/h`, `service_vehicle = 35 km/h`.
- **DSA & Complexity (from scratch in `app/algorithms/`):**
  - `WeightedGraph` (`app/algorithms/graph.py`): adjacency `dict` of `dict`s, `O(1)` add/lookup.
  - `dijkstra` / `shortest_path` / `all_pairs` (`app/algorithms/dijkstra.py`): `heapq` lazy deletion, `O((V + E) log V)` per source, `O(V(V+E) log V)` all-pairs; `O(1)` cached matrix lookup (`TravelMatrixCache`).
  - `insertion_feasible` / `earliest_feasible_start` / `validate_day_plan` (`app/algorithms/feasibility.py`): `bisect_right` neighbor lookup `O(log n)`.
- **UI & Endpoints:** Dashboard hero map, `/map`, `/geo-settings`, Scheduler (`ScheduleDialog` + `ScheduleConflictDialog`), `BookingImpactView` mini-map; 22 `/api/v1/geo/*` endpoints (with `ETag`/`304` versioned caching on `/meta`, `/matrix-table`, `/roads`, `/travel-matrix`) + `PUT /machines/{id}/location` + `/availability`.
- **Connections:** Feeds travel times into `FairQueue` (`D`), `AgriPulse` greedy pre-positioning, and `Scheduler`/`allocate-next`; `AgriPulse` can optionally adjust `rain_multiplier` (`auto_travel_adjust`); `FieldProof` job start/completion moves `machines.current_village_id`.
- **Demo Numbers (verified from `data/geo_static.json` + pure Dijkstra):**
  - Direct `Betma → Mhow` (`kachha`, `condition_factor=2.0`): `27.04 km` = **`270.4 min`**.
  - Optimal Dijkstra `Betma → Dharti Yard → Rau → Mhow`: **`168.4 min`** (`98.3 + 32.4 + 37.7`), saving **`102.0 min`** (`avoided_edges`).
  - `Rau → Mhow` (`state_highway`): `14.13 km` = **`37.7 min`**, so a `10:15` Mhow booking after a `10:00` Rau finish (`15.0 min` gap) triggers `409 TRAVEL_INFEASIBLE` with `earliest_feasible_start` ~`10:38` (`10:40` rounded).
- **Benchmarks (`docs/georoute_benchmark.md` — Seed `20261219`, 5 days, 8 tractors, 200 bookings, Dijkstra replay):**

| Metric | (A) Travel-Blind | (B) GeoRoute (first) | (C) GeoRoute (nearest) |
|---|---:|---:|---:|
| Jobs scheduled | 200 | 183 | 184 |
| Jobs completed / day | 40.0 | 36.6 | 36.8 |
| Late arrivals | 175 | 0 | 0 |
| Total delay (min) | 61737.0 | 0.0 | 0.0 |
| Total travel (min) | 23479.8 | 12764.6 | 6395.3 |
| Total idle (min) | 4530.4 | 2655.4 | 9929.7 |
| Promise-keeping rate (%) | 12.5 | 100.0 | 100.0 |

*(Note: Travel-blind packs 16 more jobs on paper, and Nearest incurs higher idle time `9,929.7` min because machines stay parked near their cluster rather than chaining long cross-district hops.)*
- **Tests:** `5` pure algorithm tests (`test_georoute_algorithms.py`) + `1` graph test (`test_geo_graph.py`) + `12` DB/API tests (`test_geo_api.py`, `test_geo_scheduling.py`, `test_georoute_v2.py`, `test_fleet_positions.py`).
- **Limitations:** No live traffic or Google/OSRM routing at runtime (static graph; optional offline OSRM cache via `scripts/seed_geo.py --source osrm`), approximate coordinates.

---

### 4.3 FieldProof (Append-Only Evidence & Tamper-Evident Billing)
- **Problem solved:** Stops disputes over hour-meter inflation, fake field photos reused across jobs, wrong acreages, and silent post-hoc record edits (`docs/FIELDPROOF.md`).
- **How it works:** Evidence photos are SHA-256 hashed client-side (`crypto.subtle`) and recomputed server-side (`422 HASH_MISMATCH` if altered, `PHOTO_DUPLICATE` if hash already exists on another job); completion writes immutable `job_records` (`v1`) and `job_events` linked via per-job SHA-256 hash chain under `pg_advisory_xact_lock(job_id)`; `evidence_flags` runs 12 deterministic anomaly checks; clean jobs auto-verify on farmer `record_hash` confirmation (`409 STALE_RECORD` if operator amended) and generate a GST-free invoice strictly from the verified `JobRecord`; daily Merkle root anchors are stored in `fieldproof_anchors`.
- **Formulas & Defaults (`fieldproof_settings`, `app/algorithms/`):**
  - `billing_rules.py` (`Decimal` `ROUND_HALF_UP`, `tax = 0.00`): Hourly = `(end_meter - start_meter - unbillable_downtime_hours) × rate`; Acreage = `verified_acres × rate`.
  - Defaults (`docs/FIELDPROOF.md` / `0008_fieldproof.py`): `area_vs_field_tolerance_pct=15`, `area_vs_gps_tolerance_pct=15` (`>30` critical), `throughput_tolerance_pct=50`, `meter_gap_tolerance_hours=0.3`, `meter_clock_ratio_min=0.5`, `meter_clock_ratio_max=1.1`, `gps_radius_km=3` (`>6` critical), `gps_min_accuracy_m=50`, `clock_skew_minutes=10`, `amend_window_minutes=30`, `required_photo_categories=["field_after"]`.
- **DSA & Complexity (from scratch in `app/algorithms/`):**
  - `hashchain.py`: `canonical_json` + SHA-256 (`prev_hash = "0"*64` genesis), `verify_chain` `O(m)` over `m` records/events.
  - `merkle.py`: binary SHA-256 Merkle tree (odd nodes duplicated), `build_tree` `O(n)`, `proof`/`verify_proof` `O(log n)`.
  - `polygon.py`: equirectangular projection + Shoelace `polygon_area_acres` (`4046.8564224 m²/ac`) `O(n)`, `is_simple_polygon` segment-intersection check `O(n²)` (`n <= 300`, max span 5 km, min 4 pts).
  - `geo_math.py`: `haversine_km` `O(1)`; `billing_rules.py` `O(1)`; `evidence_flags.py` `O(k)` over `k` evidence files.
- **UI & Endpoints:** Operator `/operator/jobs/:id` (GPS + boundary tracer + stepper + amend), Farmer `/farmer/home` (`FarmerConfirmCard` + `FarmerBillCalcAccordion`), Staff `/jobs/:id?tab=evidence`, `/evidence/review`, Dashboard `EvidenceIntegrityWidget`, `/settings`; 18 `/api/v1/fieldproof/*` + 4 extended `/jobs/{id}/*` + `POST /dev/demo/tamper`.
- **Connections:** Moves machine to job village on start/complete; verified jobs feed `FairQueue` seasonal `served_jobs` (`F`), `AgriPulse` served acres, `Billing` invoices, and `Activity` feed; combine verification triggers auto `straw_reaper` booking.
- **Demo Numbers:** Verified unit case: `4.40 h - 0.50 h` stuck downtime `= 3.90 h × ₹1,000.00 = ₹3,900.00`, `tax = ₹0.00` (`test_fieldproof_algorithms.py`); Ramesh 12 bigha Depalpur (`0.30` factor) `= 3.60 ac × ₹900.00 = ₹3,240.00` (`test_demo_polish_unit.py`). Live seeded job hashes `UNKNOWN (live DB unreachable)`.
- **Tests:** `9` pure algorithm tests (`test_fieldproof_algorithms.py`) + `4` API/DB trigger tests (`test_fieldproof_api.py`) + `3` Vitest component tests + `5` Playwright E2E specs.
- **Limitations:** Postgres triggers prevent SQL `UPDATE`/`DELETE` by application roles, not a superuser disabling triggers and rewriting the whole chain (caught only by comparing external daily Merkle anchors); GPS/photos can still be spoofed at capture, hence flag-and-review triage (`docs/FIELDPROOF.md`).

---

### 4.4 AgriPulse (Weather-Triggered Demand & Capacity Intelligence)
- **Problem solved:** Alerts staff and farmers when cumulative monsoon rain crosses sowing thresholds (`100 mm`) or March harvest windows open, translates registered village acres into daily machine/operator shortages, and suggests machine relocations before demand surges (`docs/AGRIPULSE.md`).
- **How it works:** Reads rainfall from `SimulatedRainfallProvider` (default), `ManualRainfallProvider`, or `OpenMeteoProvider` (`httpx`, 8s timeout, 2 retries, 3h `weather_cache`); detects threshold crossings and forecast warnings; estimates known booked vs `is_assumption` expected demand across `demand_window_days`; computes pool bottlenecks (`min(implements, tractors, operators)`); produces deterministic recommendations (`MOVE_MACHINE`, `PRE_SEASON_SERVICE`, `BRING_BACK_MACHINE`, `OPERATOR_COVER`, `EXTEND_SHIFT`, `CLUSTER_VILLAGES`, `SPARES_LOW`, `FARMER_OUTREACH`) requiring explicit manager approval.
- **Formulas & Defaults (`agripulse_settings`, `app/algorithms/agripulse/`):**
  - Demand: $\text{potential} = \max(0, \text{registered} - \text{served} - \text{booked})$; $\text{expected} = \text{potential} \times \text{adoption\_rate} \times \text{profile}[d]$ (`adoption_rate=0.6`, `profile=[0.30, 0.30, 0.20, 0.12, 0.08]`, `is_assumption=true`).
  - Capacity: $\text{units} \times (\text{shift\_hours} \times 60 \times \text{utilisation\_factor}) \times (\text{throughput}/60) \times \frac{\text{avg\_job\_min}}{\text{avg\_job\_min} + \text{travel\_overhead}}$ (`shift_hours=14`, `utilisation_factor=0.7` `is_assumption=true`).
  - Maintenance (`app/algorithms/agripulse/maintenance.py`): `high` if overdue, crossing inside window, or `>= 2` breakdowns in 90d; `medium` if within 25% of interval or 1 breakdown in 90d; `mtbf` requires `>= 3` events else `None` (`insufficient_data`).
- **DSA & Complexity (from scratch in `app/algorithms/agripulse/`):**
  - `rainfall.py`: prefix sums `O(n)`, `bisect` `first_crossing_index` `O(log n)`, sliding-window `rolling_sum` `O(n)`.
  - `demand.py` `O(f + d)`, `capacity.py` `O(d * s)`, `planner.py` greedy nearest-idle pre-positioning `O(v * m)` (explicitly heuristic, non-increasing travel invariant), `maintenance.py` `O(k log k)` MTBF, `simulation.py` deterministic seeded generator `O(D * V)`.
- **UI & Endpoints:** Dashboard Rain Watch, `/agripulse`, `/agripulse/plans/:id`, `/agripulse/maintenance`, `/agripulse/rainfall`, `/agripulse/rules`, `/agripulse/settings`, Map Rain layer, Farmer Home/Requests weather banners; 33 `/api/v1/agripulse/*` endpoints + `/geo/villages` rain summary + FairQueue `urgency_source`.
- **Demo Numbers (verified via `generate_scenario_series(seed=1)` in `test_demo_polish_unit.py` + `seed_showcase.py`):**
  - Monsoon Onset (`seed=1`): Day 4 stays `< 100 mm` across all 7 villages (`Depalpur 98.1`, `Gautampura 83.8`, `Betma 81.7`, `Hatod 75.1`, `Sanwer 63.2`, `Mhow 60.5`, `Rau 57.5 mm`); advancing 1 day to Day 5 crosses `100 mm` strictly for **`Depalpur` (`120.6 mm`)**, **`Gautampura` (`103.7 mm`)**, and **`Betma` (`101.1 mm`)**.
- **Tests:** `10` pure algorithm tests (`test_agripulse_algorithms.py`) + `3` DB integration tests (`test_agripulse_integration.py`) + `3` Vitest component tests + `3` Playwright E2E tests.
- **Limitations:** No ML, no crop yield/price predictions, behavioral adoption/profile defaults are explicitly flagged `is_assumption=true`, maintenance outlook is `confidence="rule_based"` (`docs/AGRIPULSE.md`).

### 4.5 Live Activity Feed & Booking Impact View (Demo Layer)
- **How they work:** `ActivityEventPublisher` (`app/core/strategies.py`) writes bilingual EN/HI rows into `activity_events` (`2,000`-row cap, using `separate_tx=True` so rejected `409 TRAVEL_INFEASIBLE` attempts are still visible). `GET /bookings/{id}/impact` evaluates FairQueue `displaced_top_5` and AgriPulse before/after demand/shortage read-only using `exclude_booking_ids` (`app/modules/bookings/impact.py`).
- **UI & Endpoints:** `GET /activity`, `GET /activity/farmer`, `GET /bookings/{id}/impact`; surfaced on Dashboard, `/activity`, `/bookings/:id` Impact tab, `BookingImpactDrawer`, and `/demo`.

---

## 5. Core Platform Features

| Feature | What It Does | UI Location(s) | Key Endpoints | Why It Matters / Problem Scene Answered |
|---|---|---|---|---|
| **Booking Lifecycle** | Tracks `requested → scheduled → in_progress → completed → verified` (or `cancelled`), bulk group bookings, `parent_booking_id` follow-ups. | `/bookings`, `/bookings/new`, `/bookings/:id`, `/farmer/book`, `/farmer/bookings` | `GET/POST /bookings`, `POST /bookings/bulk`, `POST /bookings/{id}/cancel` | Prevents dropped orders during **"Calls before the monsoon"**. |
| **Scheduling & Double-Book Lock** | Allocates machines + operator in `tstzrange` under `pg_advisory_xact_lock` + Postgres `EXCLUDE USING gist (resource_id WITH =, during WITH &&) WHERE (status='active')`. | `/schedule`, `ScheduleDialog`, `/bookings/queue` | `GET /availability`, `GET /schedule`, `POST /bookings/{id}/schedule\|reschedule\|unschedule` | Makes double-booking physically impossible at the DB layer. |
| **Jobs & Operator Flow** | Operator assigns/starts, logs billable/unbillable downtime (`stuck`, `breakdown`, `weather`), uploads photos, completes; staff confirms/resolves disputes. | `/jobs`, `/jobs/:id`, `/operator/today`, `/operator/jobs/:id` | `POST /jobs/{id}/start\|downtime\|photos\|complete\|confirm\|resolve` | Handles **"Stuck in the black soil"** (unbillable stuck downtime excluded from bill). |
| **Small Tool Rentals** | Checks out 30 sprayers / 10 pumps with ₹1,000 refundable deposit (`SMALL_TOOL_DEPOSIT`); bills ₹300/day late fee (`24h` blocks) & damage deductions. | `/tools`, `/farmer/tools` | `GET /tool-items/availability`, `POST /tool-rentals/checkout\|{id}/return` | Solves **"Whitefly in August"** rapid sprayer dispatch & deposit reconciliation. |
| **Billing, No GST & FIFO Payments** | Sequential `DH-YYYY-NNNNNN` invoices; enforces `tax = "0.00"` (`Machine hire for farming: no GST`); partial payments, oldest-first FIFO farmer allocation, reversals, promise dates. | `/billing`, `/billing/invoices/:id`, `/farmers/:id`, `/farmer/bills` | `GET /invoices`, `POST /invoices/{id}/void\|promise`, `POST /payments`, `POST /farmers/{id}/payments` | Answers **"The owner, after the wheat is sold"** lump-sum recovery cleanly. |
| **Dues & Reminders** | Ageing buckets (`0-30`, `31-90`, `90+`) by farmer & village, promise-to-pay tracking, daily task reminders. | `/dues`, `/notifications` | `GET /dues`, `GET /reminders/due`, `POST /admin/run-daily-tasks` | Keeps cash collection structured after harvest. |
| **Fleet, Breakdowns & Spares** | Tracks 25 machines (`current_village_id`), fuel logs, breakdowns (auto-releases future bookings), service logs, spare parts reorder alerts. | `/fleet/machines`, `/fleet/breakdowns`, `/fleet/spare-parts`, `/fleet/fuel` | `GET/POST /machines`, `POST /machines/{id}/breakdowns\|service-logs`, `GET/POST /spare-parts` | Protects peak-window **"Wheat harvest in March"** uptime. |
| **Operators, Leaves & Payroll** | Skills (`tractor`, `combine_harvester`, etc.), `shift_start/end`, `works_days`, `home_village_id`, leaves, hourly payroll payout -> expense. | `/operators`, `/operator/earnings` | `GET/POST /operators`, `POST /operators/{id}/leaves\|payroll/pay` | Ensures operator availability bottleneck is accurate. |
| **Inbound Inbox** | Logs missed calls, WhatsApp voice/text, walk-ins with media URL and 1-click convert-to-booking. | `/inbox` | `GET/POST /inbound-requests`, `POST .../convert\|dismiss` | Solves **"Calls before the monsoon"** when staff miss calls. |
| **Money (Expenses, Loans, Subsidies)** | Tracks diesel/maintenance/payroll/EMI expenses, machine loans with `emis_remaining`, and 40% machinery subsidy claims (`not_filed→received`). | `/finance` | `GET/POST /expenses`, `POST /loans/{id}/pay`, `GET/PATCH /subsidies` | Gives owner net profitability and EMI cashflow visibility. |
| **Reports & Public Sharing** | Period summaries, machine utilisation/profitability, village dues, expiring `report_shares` tokens, 8 CSV exports. | `/reports`, `/r/:token`, `/` | `GET /dashboard/*`, `POST /reports/share`, `GET /public/reports/{token}`, `GET /exports/{dataset}.csv` | Lets owner share verified snapshot with lenders/partners. |
| **Hindi Notifications & Audit Log** | Mock WhatsApp/SMS notifications in Hindi stored in `notifications`; plain append-only `audit_log` (`before`/`after` JSONB + reason). | `/notifications`, `/audit-log`, `/farmer/more` | `GET /notifications`, `GET /audit-log` | Farmer trust + staff accountability. |
| **Bigha-to-Acre & Farmer Groups** | Per-village `bigha_to_acre` factor converts bigha on save while keeping original unit/value; Sarpanch `farmer_groups` override service rates via `group_rates`. | `/villages`, `/groups`, `AreaInput` everywhere | `PATCH /villages/{id}`, `POST /fields`, `POST /farmer-groups/{id}/rates` | Accurate local land units around Indore & fair village group pricing. |

---

## 6. How Data Flows

### 6.1 Architecture & Request Lifecycle (`docs/ARCHITECTURE.md`)

```mermaid
flowchart TB
    Client["Web / Mobile Clients (Staff, Operator, Farmer)"]
    API["FastAPI Application (/api/v1 + X-Request-ID Middleware)"]

    subgraph Core["Core & Extensibility Seams (app/core/)"]
        Config["Settings & .env"]
        DB["SessionPooler Engine + pg_advisory_xact_lock"]
        Auth["JWT Bearer + DEV_FIXED_OTP"]
        Seams["Strategies: Queue / Alloc / Travel / Urgency / Events / Storage / Notify"]
    end

    subgraph Modules["Domain Modules (app/modules/)"]
        Master["master & intake"]
        Bookings["bookings & impact"]
        Fleet["fleet & tools"]
        Geo["geo & demo_helpers"]
        FairQueue["fairqueue"]
        FieldProof["jobs & fieldproof"]
        AgriPulse["agripulse"]
        Billing["billing & money & reports"]
        Activity["activity & notifications"]
    end

    subgraph Algo["Pure Isolated Algorithms (app/algorithms/)"]
        GraphDSA["WeightedGraph + Dijkstra + Feasibility Bisect"]
        QueueDSA["IndexedMaxHeap + FairQueue Scoring + Jain Index"]
        ProofDSA["HashChain + Merkle + Shoelace Polygon + Billing Rules + Flags"]
        PulseDSA["Prefix Sum Rainfall + Demand/Capacity + Greedy Planner + MTBF"]
    end

    PG[("PostgreSQL 16 (btree_gist + EXCLUDE + RLS + Append-Only Triggers)")]

    Client --> API
    API --> Core
    API --> Modules
    Modules --> Seams
    Modules --> Algo
    Modules --> PG
```

1. **Request Lifecycle:** React + TanStack Query calls `/api/v1/*` with JWT Bearer (`frontend/src/lib/api/client.ts`) → FastAPI `X-Request-ID` logging middleware (`app/main.py`) → thin `router.py` validates Pydantic schema + role dependency (`app/core/deps.py`) → `service.py` mutates SQLAlchemy models inside a transaction using `app/algorithms/*` + `app/core/strategies.py` seams → PostgreSQL enforces constraints/triggers → JSON response serializes `Decimal` money as 2-decimal strings and UTC `timestamptz`.
2. **One Booking End-to-End (Phone → Payment):**
   - `FarmerBookPage` submits `POST /bookings` → `bookings` creates `Booking(status='requested')`, resolves `crop_windows` deadline (`fairqueue`), saves area snapshot (`master` `fields`), queues Hindi `Notification` (`notifications`), publishes `activity_events` (`activity`).
   - `FairQueue` ranks the booking (`GET /bookings/queue`); `GET /bookings/{id}/impact` computes counterfactual `displaced_top_5`, GeoRoute nearest machines, and AgriPulse before/after impact.
   - Manager schedules (`POST /bookings/{id}/schedule`) → `bookings`/`geo` acquire `pg_advisory_xact_lock`, verify `GeoRoute` travel legs, insert `booking_allocations` (`EXCLUDE USING gist`), create `Job(status='assigned')`.
   - Operator runs `/operator/jobs/:id` → `POST /jobs/{id}/start` (`job_events` seq 1, moves `machines.current_village_id`) → `POST /fieldproof/evidence` (`evidence_files` w/ SHA-256) → `POST /jobs/{id}/complete` (`job_records` v1, 12 `evidence_flags`, moves `machines.current_village_id`).
   - Farmer confirms `record_hash` (`POST /jobs/{id}/confirm`) → `fieldproof`/`billing` verify job, create zero-GST `invoices` + `invoice_lines` (`calc_breakdown`, `fieldproof_record_id`), and if `combine_harvester` auto-create next-day `straw_reaper` booking.
   - Staff records payment (`POST /farmers/{id}/payments` or `POST /payments`) → `billing` creates `payments`, updates invoice `paid`/`balance`/`status`, emits `activity_events`.
3. **Breakdown Cascade:** `POST /machines/{id}/breakdowns` sets `machines.status='broken'`, releases all active future `booking_allocations` for unstarted bookings on that machine (including paired implements/operators), reverts bookings to `requested`, sends Hindi alerts to affected farmers & mechanic, and publishes a `fleet` activity event.
4. **Rainfall Trigger Cascade:** `POST /agripulse/simulation/advance` or `/agripulse/evaluate` inserts/evaluates `rainfall_observations`, fires once-per-season `demand_triggers` (`forecast_warning` / `crossed`), enables `RainfallUrgency` boost on matching pending bookings in `FairQueue`, creates `activity_events`, and surfaces alerts in `/agripulse`, Dashboard Rain Watch, and `GET /agripulse/my-alerts`.

### 6.2 Backend Modules (16) & Database Tables (58)
- **Modules (`app/modules/`):** `activity`, `agripulse`, `auth`, `billing`, `bookings`, `fairqueue`, `fieldproof`, `fleet`, `geo`, `intake`, `jobs`, `master`, `money`, `notifications`, `reports`, `tools`.
- **Tables (`Base.metadata.tables`):**
  - *Core/Master:* `users` (staff/operator/farmer accounts), `villages` (7 villages + `is_depot` yard & `bigha_to_acre`), `farmer_groups` (Sarpanch collectives), `group_rates` (per-service group pricing), `farmers` (profiles & village/group links), `fields` (acres + original entered unit/value), `services` (5 services & rates), `service_requirements` (machine types per service).
  - *Intake/Bookings:* `inbound_requests` (call/WhatsApp inbox), `bookings` (requests & snapshots), `booking_allocations` (`tstzrange` + `EXCLUDE USING gist` + `village_id`).
  - *GeoRoute:* `depots` (Dharti Yard), `village_roads` (undirected weighted edges w/ `condition_factor`), `speed_profiles` (per machine type km/h), `geo_settings` (`rain_multiplier`, `road_type_factors`), `travel_times` (precomputed all-pairs shortest-path matrix & path JSONB).
  - *FairQueue:* `crop_windows` (crop+service deadline days), `fairqueue_config` (versioned weights/params), `queue_overrides` (owner `pin_top`/`demote`), `fairqueue_decisions` (allocation audit snapshots).
  - *Fleet/Jobs/Tools:* `machines` (25 fleet items + `current_village_id`), `operators` (skills, shifts, `home_village_id`), `operator_leaves`, `tool_items` (sprayers/pumps), `tool_rentals` (₹1,000 deposit, late/damage), `jobs`, `job_downtime`, `fuel_logs`, `breakdowns`, `service_logs`, `spare_parts`, `service_log_parts`.
  - *FieldProof:* `evidence_files` (immutable + SHA-256), `job_records` (immutable versioned hash chain), `job_events` (immutable per-job event hash chain), `fieldproof_anchors` (immutable daily Merkle roots), `fieldproof_settings` (flag tolerances).
  - *AgriPulse:* `rainfall_observations`, `rainfall_forecasts`, `rainfall_scenarios`, `simulation_runs`, `agripulse_rules`, `demand_triggers`, `demand_estimates`, `agripulse_plans`, `weather_cache`, `agripulse_settings`.
  - *Money/Billing/Comms:* `invoices` (sequential `DH-YYYY-NNNNNN`, GST=0), `invoice_lines`, `payments`, `expenses`, `loans`, `loan_payments`, `subsidies`, `notifications` (Hindi templates), `audit_log` (append-only), `report_shares` (expiring tokens), `activity_events` (live EN/HI feed, 2,000-row cap).

---

## 7. Quality, Safety and DevOps

- **CI/CD Pipelines:**
  - `.github/workflows/ci.yml`: Job 1 (`lint-and-test` on Postgres 16) runs `ruff check`, `ruff format --check`, `alembic upgrade head`, pure algorithm tests with `--cov=app/algorithms --cov-fail-under=95`, full `pytest`, and `diff -u openapi.json frontend/contracts/openapi.json`. Job 2 (`e2e-real`) runs migrations + `seed --demo`, launches `uvicorn` + `vite`, and runs `npm run e2e:real`.
  - `.github/workflows/frontend-ci.yml`: runs `npm ci`, `check:contract`, `i18n:check`, `lint`, `typecheck`, `npm test`, `build:mock`, `playwright install`, and `npm run test:e2e`.
- **Verification Results Observed Locally:**
  - Backend: `ruff check` & `ruff format --check` passed (`161` files); `38/38` non-DB tests passed; `app/algorithms/` coverage = **`96%`** (`1,372` statements). DB-backed tests (`39` functions in `tests/`) = `UNKNOWN` locally (TCP `5432` timeout).
  - Frontend: `check:contract` (`171` paths), `i18n:check` (`523` EN/HI keys), `lint` (`0` warnings), `typecheck`, `vite build` (`869.33 kB` main / `237.44 kB` gzip), Vitest `33/33`, Playwright MSW `12/12` + `@axe-core/playwright` (`0` critical/serious violations on 8 pages).
- **Database Safeguards:** `0001_initial` `EXCLUDE USING gist (resource_id WITH =, during WITH &&) WHERE (status = 'active')`; `0003_enable_rls` + module migrations enable RLS with zero anon/authenticated policies (blocking Supabase REST API); `0004_fk_indexes` + `0010` add FK and query indexes; `0008_fieldproof` creates Postgres `BEFORE UPDATE OR DELETE` immutability triggers on `evidence_files`, `job_records`, `job_events`, `fieldproof_anchors`; `pg_advisory_xact_lock` serializes per-resource scheduling and per-job FieldProof writes; `tests/conftest.py` blocks destructive tests against `public` schema.
- **Security & Preflight:** JWT Bearer + `require_roles` per route; `.env` gitignored and scanned by `scripts/preflight.py` + `tests/test_demo_polish_unit.py`; generic `500 INTERNAL_ERROR` envelope hides stack traces (`app/core/exceptions.py`).
- **Performance (`scripts/perf_check.py`):** Benchmarks 15 endpoints (`health`, `dashboard/summary`, `bookings/queue`, `fairqueue/queue`, `geo/villages`, `geo/fleet`, `geo/day-plan`, `availability`, `agripulse/overview`, `agripulse/plans/preview`, `agripulse/maintenance/outlook`, `fieldproof/jobs/{id}`, `invoices`, `activity`, `bookings/{id}/impact`); live p50/p95 timings are `UNKNOWN (live DB unreachable locally)`.
- **Offline/Demo Fallback:** `ServerStatusBanner` enables MSW runtime fallback (`snapshot.json` + mock handlers) when `/health` is unreachable.

---

## 8. Demo Material

- **Golden-Path Script (`docs/DEMO_SCRIPT.md` & `docs/DEMO_DAY_CHECKLIST.md`):**
  1. **0:00–0:45 Health & Dashboard:** Login as Owner (`owner@dharti.test`) → `/api/v1/health`, 7 villages + yard, Live Activity Feed (`2s` polling).
  2. **0:45–1:45 GeoRoute Map (`/map`):** `Betma → Mhow` tractor route avoids muddy `kachha` edge (`270.4 min` → `168.4 min`, **`102.0 min` saved**).
  3. **1:45–3:15 Split Screen (`/demo`) + Ramesh Booking:** Switch phone (`?frame=demo_phone`) to **Ramesh Patel** → book **12 bigha** Depalpur field (`0.30` factor = `3.60 ac`, Seed Drill `₹900/ac = ₹3,240.00`, zero GST) → animated Hindi **"What happens next"** checklist + Impact Drawer (`FLIP` displaced rows, nearest machine, AgriPulse chart).
  4. **3:15–4:15 Travel-Aware Scheduling:** Schedule Mhow booking on `TR-01` at `10:15` (after Rau `10:00` end) → `409 TRAVEL_INFEASIBLE` (`37.7 min` needed vs `15.0 min` available, earliest `10:40`) + warning in Activity Feed.
  5. **4:15–5:30 AgriPulse Monsoon:** On Day 4 (`Depalpur 98.1 mm`), click **Advance 1 Day** → Day 5 triggers `Depalpur (120.6 mm)`, `Gautampura (103.7 mm)`, `Betma (101.1 mm)` crossing `100 mm`.
  6. **5:30–6:30 FieldProof:** Switch to **Sunita Bai** to confirm job (`409 STALE_RECORD` vs verified `DH-YYYY-NNNNNN` invoice) or click **Fast-forward clean job** → verify hash chain & Merkle proof.
  7. **6:30–7:00 FairQueue Wrap-up:** `/bookings/queue` `Why this order?` + `Allocate next` dry-run preview.
- **Demo Personas (`seed_showcase.py`):** Vikram Joshi (Owner), Anita Sharma (Manager), Rakesh Yadav (Mechanic), Mohan Singh (Operator, in-progress job), Dinesh Chouhan (Operator), Ramesh Patel (0 jobs `F=1.0`, 5 bigha field), Kailash Verma (Sanwer Sarpanch, 8-member group), Sunita Bai (2 verified jobs, unconfirmed job), Bhanwar Singh (overdue dues), Meena Devi (overdue tool rental).
- **Demo Control Tools:** `DevDemoDrawer` (`Shuffle Fleet`, `Booking Burst`, `Break Machine`, `Rain Multiplier`, `Tamper Evidence`, `Run Monsoon`, `Advance Day`, `Gen Demand`, `Reset Sim`) and `/demo` (`Persona Switcher`, `Show me`/`Do it for me` checklist, `Reset Demo` requiring `"RESET"`).
- **Recorded Artifacts:** Backup video [docs/demo-backup.webm](file:///d:/oodo/docs/demo-backup.webm) (`1.67 MB`); golden-path screenshots in `docs/screens/golden-01-login.png` through `golden-08-operator-today.png` + `golden-test-finished-1.png`.
- **Q&A Cheat Sheet (`docs/QA_CHEATSHEET.md`):** Modular monolith rationale, `pg_advisory_xact_lock` + `EXCLUDE USING gist`, precomputed matrix vs runtime OSRM, `IndexedMaxHeap` vs `heapq`, starvation guard/overrides, FieldProof threat model, AgriPulse honesty rules, zero GST, offline resilience.

---

## 9. Problem-Statement Coverage

| Scene / Requirement | Solving Feature | Where to See (UI & API) | Status |
|---|---|---|---|
| **Calls before the monsoon** (lost missed calls/WhatsApp) | `intake` inbox + convert-to-booking | `/inbox`, `POST /inbound-requests/{id}/convert` | **DONE** |
| **Fair dispatch without favoritism** | `FairQueue` (`U,W,F,G,D` + starvation guard + overrides) | `/bookings/queue`, `/fairqueue/config`, `/queue` | **DONE** |
| **Double-booking prevention & village travel gaps** | `GeoRoute` + `pg_advisory_xact_lock` + `EXCLUDE USING gist` | `/schedule`, `/map`, `/bookings/{id}/schedule` | **DONE** |
| **After the 100 mm rain** (demand surge & pre-positioning) | `AgriPulse` triggers, demand vs capacity, greedy moves | `/agripulse`, `/agripulse/plans/:id`, `/farmer/home` | **DONE** |
| **Stuck in the black soil** (unbillable downtime & meter proof) | `FieldProof` `job_downtime(billable=false)` + hash chain | `/operator/jobs/:id`, `/jobs/:id?tab=evidence` | **DONE** |
| **Whitefly in August** (sprayers, ₹1,000 deposit, ₹300/day late fee) | `tools` rental checkout/return + damage deduction | `/tools`, `/farmer/tools`, `POST /tool-rentals/*` | **DONE** |
| **The wheat harvest in March** (combine → auto straw reaper) | Stubble-burning rule + calendar window rule | `jobs/service.py`, `agripulse_rules`, `/bookings` | **DONE** |
| **The owner, after the wheat is sold** (no GST, FIFO dues, EMIs) | `billing` (`tax=0.00`, FIFO) + `money` (loans/subsidies) | `/billing`, `/dues`, `/finance`, `/farmer/bills` | **DONE** |
| **Farmer profile/field delete directly by Farmer role** | Admin-guarded `PATCH/DELETE` vs Farmer self-service | `/farmer/more` (MSW works; live backend `403`/`NOT BUILT`) | **PARTIAL** |

---

## 10. Facts and Gaps

**Top 10 Verifiable Facts:**
1. **`58` PostgreSQL tables** across `10` Alembic migrations (`0001`–`0010`) with RLS enabled and zero anon REST policies (`alembic/versions/`, `app/models.py`).
2. **`171` OpenAPI paths (`210` HTTP operations)** verified in exact contract sync between backend [openapi.json](file:///d:/oodo/openapi.json) and [frontend/contracts/openapi.json](file:///d:/oodo/frontend/contracts/openapi.json) (`npm run check:contract`).
3. **`96%` statement coverage** (`1,372` statements) across `18` pure-Python algorithm modules in `app/algorithms/` with zero DB/web dependencies (`pytest --noconftest --cov=app/algorithms`).
4. **DB-level double-booking impossibility** enforced by `EXCLUDE USING gist (resource_id WITH =, during WITH &&) WHERE (status = 'active')` (`0001_initial.py`) plus sorted `pg_advisory_xact_lock` checks (`app/modules/geo/service.py`).
5. **GeoRoute saves `102.0 min` on `Betma → Mhow`** by avoiding the monsoon-damaged `kachha` edge (`270.4 min`) via `Betma → Yard → Rau → Mhow` (`168.4 min`), verified in `test_georoute_algorithms.py` and `test_demo_polish_unit.py`.
6. **GeoRoute simulation benchmark** cuts late arrivals from `175` (`12.5%` promise-keeping) to `0` (`100.0%`) and cuts total travel from `23,479.8 min` (blind) to `6,395.3 min` (nearest) (`docs/georoute_benchmark.md`).
7. **Database-enforced immutability** via `BEFORE UPDATE OR DELETE` triggers on `evidence_files`, `job_records`, `job_events`, and `fieldproof_anchors`, backed by per-job SHA-256 chains and daily Merkle roots (`0008_fieldproof.py`, `app/algorithms/merkle.py`).
8. **Zero-GST Decimal billing (`ROUND_HALF_UP`)** verified across hourly, acreage, group-rate, and tool-rental flows (`app/algorithms/billing_rules.py`).
9. **`523` bilingual EN/HI translation keys** (`100%` parity verified by `npm run i18n:check`) with Devanagari webfont + `?frame=` session isolation for the `/demo` split screen.
10. **Zero critical/serious `@axe-core/playwright` violations** across 8 key staff, farmer, and operator routes and `12/12` passing Playwright E2E specs (`npm run test:e2e`), plus a `1.67 MB` recorded backup walkthrough ([docs/demo-backup.webm](file:///d:/oodo/docs/demo-backup.webm)).

**Known Limitations & Judge Questions:**
- **Simulated vs real weather & GPS:** AgriPulse defaults to `simulated` (`data_source` always labelled; Open-Meteo is opt-in and non-ML), and FieldProof flags suspicious GPS/photo hashes rather than proving physical anti-spoofing on rooted devices (`docs/AGRIPULSE.md`, `docs/FIELDPROOF.md`).
- **Benchmark trade-offs:** FairQueue has slightly lower wait Jain index (`0.7931` vs FIFO `0.8043`) when prioritizing urgent deadlines (`docs/fairqueue_benchmark.md`); GeoRoute `nearest` increases idle minutes (`9,929.7` vs `2,655.4`) while halving travel time (`docs/georoute_benchmark.md`).
- **Farmer self-service field delete:** `DELETE /fields/{id}` is not built on the backend and `PATCH /farmers/{id}`/`PATCH /fields/{id}` require staff roles; farmer UI handles `403`/`404`/`405` gracefully (`frontend/README.md`).

**Could Not Verify Locally (Blocked by Outbound TCP `5432` Timeout to Supabase & No Local Postgres):**
- Live execution of `make showcase`, `make demo-facts`, `make preflight`, `scripts/perf_check.py` (actual `p50`/`p95` numbers are `UNKNOWN` locally), DB-backed `pytest` integration tests (`39` functions), `npm run e2e:real`, and Lighthouse scores (`UNKNOWN`).
