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
- `/jobs`, `/jobs/:id` — Staff job tracking, photos, downtime & dispute resolution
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
