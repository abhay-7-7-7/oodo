# Dharti Agri Rentals — Frontend

Clean, calm, tactile agricultural rental management platform built with **React 18**, **TypeScript (strict)**, **Tailwind CSS v3**, **gisketch-neumorphism v2**, **TanStack Query v5**, **Leaflet**, **Recharts**, **react-i18next (English + Hindi)**, and **MSW** mock mode.

## Quick Start

```bash
cd frontend
npm install

# Run against MSW mock API (zero backend needed)
npm run dev:mock

# Run against the live FastAPI backend
npm run dev
```

Open `http://localhost:3000`.

### Demo Credentials (Mock & Seeded Backend)

| Role | Login | Credential |
|---|---|---|
| Owner | `owner@dharti.test` | `Passw0rd!` |
| Manager | `manager@dharti.test` | `Passw0rd!` |
| Mechanic | `mechanic@dharti.test` | `Passw0rd!` |
| Operator (OTP) | `+919826000001` | `123456` |
| Farmer (OTP) | `+919826100001` | `123456` |

## Mock vs Real Backend Switch

Controlled by a single environment variable in `.env` / `.env.mock`:

```env
VITE_API_URL=http://localhost:8000/api/v1
VITE_USE_MOCKS=true   # false to call the real backend
VITE_UPI_VPA=dhartiagri@upi
VITE_UPI_PAYEE_NAME=Dharti Agri Rentals
VITE_DEV_OTP=123456
```

## Scripts

- `npm run dev:mock` — Vite dev server with MSW browser worker
- `npm run dev` — Vite dev server against real `VITE_API_URL`
- `npm run gen:api` — Regenerate `src/lib/api/schema.d.ts` from `contracts/openapi.json`
- `npm run lint` — ESLint (`--max-warnings 0`)
- `npm run typecheck` — `tsc --noEmit`
- `npm test` — Vitest + Testing Library unit tests
- `npm run test:e2e` — Playwright E2E suite against MSW
- `npm run build` / `npm run build:mock` — Production build

## Key Routes

- `/login` — Staff email/password & Farmer/Operator OTP login
- `/` — Operations Dashboard with hero map card, KPIs, alerts & dues chart
- `/map` — Full interactive coverage map (Demand, Dues, Fleet, Roads, Reachability, Route ETA, Day Replay)
- `/inbox` — Missed call / WhatsApp / walk-in intake inbox with convert-to-booking
- `/bookings`, `/bookings/new`, `/bookings/queue`, `/bookings/:id` — Full booking lifecycle
- `/schedule` — Day-view dispatch scheduler with drag-and-drop, feasibility check & `TRAVEL_INFEASIBLE` conflict resolution dialog
- `/jobs`, `/jobs/:id` — Staff job tracking, photos, downtime, dispute resolution & FieldProof `?tab=evidence` (hash chain verify, gallery w/ duplicate links, Leaflet boundary map, timeline/diffs, JSON/print evidence pack, local Merkle proof verifier)
- `/evidence/review` — FieldProof Review Queue for `needs_review` and `disputed` jobs (Approve / Adjust / Reject w/ audit reason & billing consequence dialog)
- `/farmers`, `/farmers/:id`, `/groups`, `/villages`, `/operators` — Master data
- `/fleet/machines`, `/fleet/machines/:id`, `/fleet/breakdowns`, `/fleet/spare-parts`, `/fleet/fuel` — Fleet & Mechanic workspace
- `/tools` — Small tools (sprayers/pumps) checkout & return with live deposit/late-fee preview
- `/billing`, `/billing/invoices/:id`, `/dues` — GST-free invoicing, print/PDF, WhatsApp share, FIFO payments & ageing dues
- `/finance` — Expenses, loans/EMI & subsidies (40% claim stepper)
- `/reports` — Charts & CSV exports
- `/notifications`, `/audit-log`, `/geo-settings`, `/services`, `/settings` — System administration
- `/operator/*` — Mobile-first Operator app (Hindi default)
- `/farmer/*` — Mobile-first Farmer app (Hindi default)
- `/r/:token` — Public read-only shared report page (try `/r/demo-report-2026` in mock mode)
- `/__kit` — Neumorphic UI component kitchen sink (light & dark)

## Assumptions

1. **Authoritative Contract:** `contracts/openapi.json` and `contracts/API_CONTRACT.md` were copied directly from the backend repository in this workspace, and `src/lib/api/schema.d.ts` was generated via `openapi-typescript`.
2. **gisketch-neumorphism v2 Tokens:** The published npm package `gisketch-neumorphism@2.0.0` uses space-separated HSL channels (`--shadow-light: 42 48% 99%`). Our `src/styles/index.css` overrides those tokens with the warm cream / forest green light palette and deep charcoal-green dark palette while preserving WCAG AA contrast, `1px` input borders, visible focus rings, and `prefers-reduced-motion`.
3. **Money & Decimal Handling:** All monetary calculations and rupee formatting (`₹1,23,456.50`) use `big.js` with decimal strings and Indian digit grouping; floating-point arithmetic is avoided for currency.
4. **Timezone & Coordinates:** Dates/times display in `Asia/Kolkata` (12h IST for times, `dd MMM yyyy` for dates). All `/geo/*` endpoints transmit GeoJSON `[lng, lat]` order and are converted once in `src/lib/geo.ts` before passing `[lat, lng]` to Leaflet.
5. **Authentication Storage:** JWT and user profile are stored in `sessionStorage` so page refreshes keep the user signed in during the tab session while avoiding indefinite persistence; any HTTP `401` clears session and redirects to `/login` with a toast.
6. **MSW Seeded Data:** Deterministic Mulberry32 PRNG seeds all 40 Indore-area villages (matching `scripts/seed.py`), a connected kNN road graph (with Sanwer↔Depalpur set to 35 min to demonstrate `TRAVEL_INFEASIBLE` when scheduling `TR-01` at 10:15 right after its 09:00–10:00 Sanwer job), 60 Hindi-named farmers, 25 machines, 10 operators, 30 sprayers, 10 pumps, invoices, dues, overdue rentals, and Hindi notifications.
7. **Placeholder Job Photos:** Mock photo uploads and seeded field photos use crisp inline SVG data URIs so mock mode works cleanly without external image hosts.
8. **Extensibility Seams (Inactive):** Reserved UI/code slots exist for future features without implementing their logic: disabled "Why this order?" panel on queue rows, dev-only Demo Controls drawer ("Simulate rainfall", "Break a machine"), Operator top bar "Online" status chip, and the centralized `mutate()` hook inside `src/lib/api/client.ts`.
9. **UPI Manual Verification:** Farmer bills open a `upi://pay` deeplink using `VITE_UPI_VPA` and display a note clarifying that Dharti staff verify and record payments manually.
10. **Map Tiles:** Uses free CARTO Voyager (light) and Dark Matter (dark) basemap tiles with visible `"© OpenStreetMap contributors © CARTO"` attribution.

## Screenshots Checklist

- `login-light.png` / `login-dark.png` — Login (Staff & OTP tabs)
- `dashboard-light.png` / `dashboard-dark.png` — Hero map card, KPIs, alerts, dues chart
- `map-reach.png` — Full `/map` with Reachability mode & Day Replay bar
- `scheduler-conflict.png` — Scheduler showing `TRAVEL_INFEASIBLE` dialog with alternatives
- `operator-mobile.png` — Operator job execution stepper (Hindi)
- `farmer-mobile.png` — Farmer home with job confirmation & UPI bills (Hindi)
- `ui-kit.png` — `/__kit` kitchen sink

## FieldProof (Evidence-Based Job Completion & Billing)

### Features Implemented
- **Pure Client Crypto & Geo (`src/lib/fieldproof.ts`):** Browser SHA-256 hashing (`crypto.subtle` + sync `sha256Sync`), hash-chain verifier (`verifyChainSync`), Merkle inclusion proof verifier (`verifyMerkleProofSync`), local equirectangular projection + Shoelace polygon area (`computePolygonAreaAcres`), self-intersection check (`isSimplePolygon`), client image resize (`max 1600px`, JPEG `0.8`), and exact `big.js` billing math.
- **Operator App (`/operator/jobs/:id`):** GPS accuracy chip (`<20m`, `<50m`, `>50m`), retry GPS, meter photo upload, 4-step FieldProof completion stepper (`End Meter` → `Area & Boundary` with live `watchPosition` + dev `Simulate trace` → `Field Evidence` with live SHA-256 badge → `Review & Bill` with indicative ₹ breakdown & immutability warning), idempotent `client_record_id`, and within-window `"Correct this record"` amend flow.
- **Farmer App (`/farmer/home`, `/farmer/bills`):** Swipeable evidence gallery with lightbox, work GPS vs field mini-map, hash-bound confirmation (`You are confirming record vX, code abcd`), Dispute dialog with EN/HI reason chips, stale record banner (`409 STALE_RECORD` auto-refetch + `/diff` highlights), and `"How was this calculated?"` bill breakdown accordion with `"View evidence"`.
- **Staff App (`/jobs/:id?tab=evidence`, `/evidence/review`, Dashboard, Settings, Billing):** Immutable event timeline, 2-version diff viewer, `"Verify now"`, Evidence Pack JSON download & print-CSS view, `"Merkle Proof"` modal verified locally in-browser, Review Queue (`approve | adjust | reject` with min-10-char reason & billing consequence confirm), Dashboard `"Evidence Integrity"` widget, Invoice `"How was this calculated?"` + `"Replaced by"` banner + owner `"Adjust billing"`, Owner FieldProof threshold settings (`/settings`), and Dev Demo `"Tamper with evidence (demo)"`.

### Mock Fixtures (`src/mocks/fieldproofHandlers.ts`)
MSW implements real SHA-256 chaining, Merkle anchor roots, and `409 STALE_RECORD` enforcement across 10 seeded FieldProof jobs:
1. `fp-job-01` — Clean verified rotavator job (invoice + anchor leaf)
2. `fp-job-02` — Verified rotavator job with 30 min non-billable `stuck` downtime (`4.4 h - 0.5 h = 3.9 h`)
3. `fp-job-03` — Completed Seed Drill job billed by acres (`8.5 ac × ₹900/ac`), awaiting farmer confirmation
4. `fp-job-04` — Completed rotavator job with GPS field boundary polygon trace
5. `fp-job-05` — Completed job with `METER_GAP` warning flag (`start_meter` vs last known meter)
6. `fp-job-06` — Verified Seed Drill original evidence photo (linked from `fp-job-07`)
7. `fp-job-07` — `needs_review` Seed Drill job flagged with critical `PHOTO_DUPLICATE` pointing to `fp-job-06`
8. `fp-job-08` — Amended `v2` rotavator job showing a stale farmer confirmation banner + `v1 → v2` diff
9. `fp-job-09` — Farmer-disputed Combine Harvester job in the review queue
10. `fp-job-10` — Throwaway demo job whose event `#2` is altered by `POST /dev/demo/tamper` so Verify Chain reports `Tampered at event 2`

### FieldProof Demo Checklist
1. Open `/login` → **Operator Demo** (`+919826000001`, OTP `123456`) → open an assigned job → start with GPS → step through End Meter, **Simulate trace** boundary, Field Photo upload, Review & Bill → complete and verify post-submit hash & amend option.
2. Open `/login` → **Farmer Demo** (`+919826100001`, OTP `123456`) → verify stale banner on `fp-job-08` → confirm `fp-job-03` → switch to Operator, amend `fp-job-03`, return as Farmer to see the stale banner & re-confirm → check `/farmer/bills` **"How was this calculated?"**.
3. Open `/login` → **Owner** → inspect Dashboard **Evidence Integrity** widget → click **Review queue** (`/evidence/review`) → approve `fp-job-07` (`PHOTO_DUPLICATE`) with reason → inspect generated invoice & Evidence tab.
4. Click **Demo Controls** → **Tamper with evidence (demo)** → observe red `Tampered at event 2` chain alert on `fp-job-10`.
5. Open `/jobs/fp-job-01?tab=evidence` → click **Merkle Proof** → confirm `"Verified locally in browser (Merkle root matches)"`.

### FieldProof Frontend Assumptions
- Client-side photo compression uses `<canvas>` (`1600px` max edge, `0.8` JPEG quality) and falls back cleanly to the raw blob if a headless browser test passes a synthetic non-decodable buffer.
- `playwright.config.ts` defaults to `channel: 'chrome'` outside `CI` so local runs reuse an installed Chrome binary cleanly; CI uses Playwright's downloaded Chromium.

## AgriPulse (Weather-Triggered Demand & Capacity Planning)

### Routes & Integration Points
- `/agripulse` — Staff Command Center: persistent `SIMULATED` banner when active, scenario playback (`Monsoon onset`, `Heavy burst`, `Dry spell`), 7 circular village rain gauges with 12-day observed + dashed forecast sparklines, `<GeoMap initialLayer="rain">` with pulsing crossed rings and `MOVE_MACHINE` pre-position arrows, and open demand trigger timeline.
- `/agripulse/plans` & `/agripulse/plans/:id` — Plan workspace: `draft → approved → applied` stepper, Recharts composed Demand vs Capacity chart (known + expected-additional stacked bars, remaining capacity line, red shortage zones + accessible table), pool bottleneck card, 400 ms debounced What-If simulator (5 daily-profile sliders renormalized to 100%, `Assumption` badges, `"Preview (not saved)"` ribbon), actionable recommendations (`Apply` consequence dialog / `Dismiss` reason / `Show on map`), FairQueue proposed allocations table + `Why this order?` + `Apply allocations`, and Hindi Farmer Outreach (`Preview messages` dry run → `Send to N farmers` with 24 h cooldown notice).
- `/agripulse/maintenance` — Maintenance Outlook with permanent `"Rule-based indicators from your own records, not a validated failure prediction"` banner, hours-to-service progress bars, projected crossing date highlighting, 90-day breakdowns, MTBF / `"Insufficient data"` (< 3 breakdowns), risk badges (`icon + colour + text`), and detail drawer with 14-day projection chart & `"Schedule service"`.
- `/agripulse/rainfall`, `/agripulse/rules`, `/agripulse/settings` — Per-village rainfall observation & forecast charts, manual gauge logging, Open-Meteo sync test & CC BY 4.0 attribution, and trigger rules CRUD.
- **Cross-app integrations:** Dashboard `"Rain watch"` top-3 gauge card, FairQueue `"Rainfall trigger"` vs `"Crop calendar"` urgency chips, Farmer Home dismissible Hindi weather alerts prefilling `/farmer/book?service_id=...&requested_date=...`, and Demo Controls (`Run Monsoon`, `Advance day` / `Shift+A`, `Gen. demand`, `Reset sim`).

### Honesty & Assumptions
- Every rainfall display includes a source badge (`SIMULATED`, `MANUAL`, or `OPEN-METEO` with `"Weather data by Open-Meteo.com (CC BY 4.0)"`).
- All demand/capacity numbers carry `"Estimate"` popovers and `"Assumption"` badges on configurable rates (`adoption_rate`, `daily_profile`, `utilisation_factor`, `shift_hours`).
- No yield, price, crop outcome, or validated machine failure predictions are shown.
- MSW mock handlers (`src/mocks/agripulseHandlers.ts`) run deterministic scenario playback across the exact 7 static Indore villages (`Sanwer`, `Hatod`, `Gautampura`, `Depalpur`, `Betma`, `Rau`, `Mhow`) matching backend formulas and updating mock fleet positions in place.

### AgriPulse Demo Checklist
1. Open `/login` → **Owner** → open **AgriPulse → Command center** (`/agripulse`).
2. Verify the amber `SIMULATED DATA ACTIVE` banner and 7 village rain cards.
3. Click **Start scenario** (`Monsoon onset`) → **Advance 3 days** → **Advance 1 day** twice; watch forecast warnings appear first and Depalpur cross `100 mm` around Day 5.
4. Click **Create plan** on the trigger → verify the Demand vs Capacity chart, Bottleneck card (`operators limit Seed Drill capacity`), adjust **Adoption rate** to see the `"Preview (not saved)"` ribbon, and **Reset to defaults**.
5. Click **Apply** on `MOVE_MACHINE` (`Confirm Apply`), then **Approve Plan** → **Apply allocations** → **Confirm Schedule**.
6. Run **Preview messages** under Farmer Outreach → **Send to N farmers** → re-run **Preview messages** to verify 24 h cooldown protection.
7. Visit `/agripulse/maintenance` to inspect `"Insufficient data"` and rule-based risk rows, then switch to **Farmer Demo** (`/login`) to verify the Hindi weather alert banner and **Book now** prefill.

## Demo Polish & Ripple-Effect Layer

### Features Implemented
- **Farmer Completeness (`/farmer/*`):** Profile editor (name, read-only phone, 7-village selector, preferred language, logout), Field Add/Edit/Delete with `AreaInput` (live Bigha ↔ Acre conversion via village `bigha_to_acre`), open-booking deletion guard, Booking Wizard with service descriptions + animated **"What happens next"** checklist powered by `/fairqueue/my-position`, 10s live queue polling on **My Requests** with status timeline, and farmer-friendly `GET /activity/farmer` updates.
- **Live Activity & Booking Impact (`/activity`, Dashboard, `/bookings/:id`, Global Impact Drawer):** Bilingual EN/HI live activity feed (2s polling in demo mode, 15s otherwise, module filters, Pause/Resume, entity deep-links), automatic booking-arrival toast opening the **Impact Drawer** (`GET /bookings/:id/impact`), animated `<NumberTicker>`, `<FlipList>` queue reorder animations with `▲▼` rank deltas on `/bookings/queue`, mini GeoRoute map + `"Schedule with nearest"`, and AgriPulse before/after bar chart.
- **Judge Demo Split Screen (`/demo`, staff-only when `demo_tools=true`):** `390×800` phone iframe (`?frame=demo_phone`) with one-click OTP persona switcher (`Ramesh Patel`, `Sunita Bai`, `Kailash Verma`, `Operator Mohan`) completely isolated from the parent staff `sessionStorage`, paired with Live Activity, FairQueue, Map, Impact, and AgriPulse tabs, a collapsible **Golden Path** presenter checklist (`Show me` / `Do it for me`), elapsed timer, and `RESET`-confirmed showcase reset.
- **Runtime Offline Fallback (`ServerStatusBanner`):** If `/health` is unreachable, offers **"Use offline demo data"** to start MSW at runtime (`localStorage.dharti_offline_demo=true`) with showcase snapshot handlers and displays a persistent `"Demo data (offline)"` ribbon.
- **Polish & Tooling:** `npm run i18n:check` (zero missing/untranslated Hindi keys), `public/favicon.svg`, farmland login SVG + `"Smarter Resources. Fairer Access. Better Farming."`, sticky table headers, print CSS, route progress bar + dynamic document titles, code-splitting (`manualChunks`), `@axe-core/playwright` audit, and `npm run demo:record`.

### Demo Layer Assumptions
- **Farmer Profile/Field Mutation Permissions:** On the current backend, `PATCH /farmers/:id` and `POST/PATCH /fields` are restricted to admin roles (`owner`/`manager`), and `DELETE /fields/:id` does not exist on the backend. When a farmer edits or deletes a field in live backend mode and receives `403`/`404`/`405`, the UI handles it gracefully with a clear bilingual notice (`"Contact Dharti office..."`) while saving language preference locally; in MSW offline/mock mode, all CRUD operations and the open-booking delete guard (`409`) execute end-to-end.
- **Frame Session Isolation:** Browser storage keys (`dharti_access_token`, `dharti_user`, `dharti_lang`) are automatically scoped by `?frame=<name>` (`src/lib/storageNamespace.ts`) so the embedded `/demo` mobile iframe never overwrites the parent staff session.

