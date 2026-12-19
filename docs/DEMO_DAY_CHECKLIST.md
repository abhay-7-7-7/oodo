# Dharti Agri Rentals — Demo Day Checklist (7-Minute Judge Runbook)

> Run this checklist **15 minutes before going on stage**. Never display `.env` or database credentials on screen.

---

## 1. Pre-Demo Commands (Run in Order)

### Step 1 — Verify Postgres Port 5432 Reachability
Corporate/campus Wi-Fi often blocks outbound TCP `5432`. Check connectivity first:
```powershell
Test-NetConnection aws-1-eu-west-1.pooler.supabase.com -Port 5432
```
- **Expected:** `TcpTestSucceeded : True`.
- **If `False`:** Switch to a mobile hotspot (or click **Use offline demo data** in the UI; see Section 3).

### Step 2 — Ensure Schema Is at Head & Seed Showcase (`seed=7`, IST-relative)
```powershell
cd d:\oodo
.\.venv\Scripts\python.exe -m alembic upgrade head
.\.venv\Scripts\python.exe -m scripts.seed_showcase
```
- **Expected output:**
  - `alembic current`: single head `0010_demo_polish_activity_and_indexes (head)`
  - `seed_showcase` completes in `< 60 s` and prints the login credential table (`owner@dharti.test`, `manager@dharti.test`, `mechanic@dharti.test`, `+919826000001`, `+919826100001`–`+919826100003`).

### Step 3 — Print Live Demo Facts
```powershell
.\.venv\Scripts\python.exe -m scripts.demo_facts
```
- **Expected output:** JSON summary confirming `villages = 7`, `has_depot = true`, `farmers = 70`, `machines = 25`, `operators = 10`, `pending_bookings = 19`, Ramesh Patel's live FairQueue rank & estimated ₹3,240.00 bill, tomorrow's `TR-01` Rau -> Mhow `TRAVEL_INFEASIBLE` gap (`37.7 min` needed vs `15.0 min` available), and Monsoon Onset Day 4 -> Day 5 crossing (`Depalpur`, `Gautampura`, `Betma`).

### Step 4 — Preflight Readiness Gate
```powershell
.\.venv\Scripts\python.exe -m scripts.preflight
```
- **Expected output:** Every check prints **`GREEN`** (DB connectivity, Alembic head, Showcase version, Activity feed, 8×8 Geo matrix = 64 rows, FairQueue, AgriPulse, FieldProof, OpenAPI contract drift = 171 paths, `.env` untracked, `DEMO_TOOLS=true`), exit code `0`.

### Step 5 — Latency Check (< 400 ms p95 target)
```powershell
.\.venv\Scripts\python.exe -m scripts.perf_check
```
- **Expected output:** `p50` / `p95` latency table across core endpoints, all passing `< 400 ms` p95.

### Step 6 — Start Backend & Frontend
Terminal 1 (Backend on `:8000`):
```powershell
cd d:\oodo
.\.venv\Scripts\uvicorn.exe app.main:app --host 0.0.0.0 --port 8000
```
Terminal 2 (Frontend on `:3000`, `VITE_USE_MOCKS=false`, `VITE_DEMO_TOOLS=true`):
```powershell
cd d:\oodo\frontend
npm run dev
```
- **Quick browser check:** Open `http://localhost:3000/login` -> Sign in as **Owner** (`owner@dharti.test` / `Passw0rd!`) -> Confirm `/api/v1/health` returns `demo_tools: true` and **Demo Split Screen** (`/demo`) appears in the left sidebar.

---

## 2. Two-Browser vs Split-Screen Setup

- **Recommended (Single Window):** Open **`http://localhost:3000/demo`** as **Owner**.
  - Left pane embeds a `390×800` mobile preview frame using `?frame=demo_phone`. Storage keys (`dharti_access_token__demo_phone`, `dharti_user__demo_phone`, `dharti_lang__demo_phone`) are automatically namespaced so switching between **Ramesh**, **Sunita**, **Kailash**, and **Operator Mohan** NEVER logs out the staff session!
- **Optional (Two Physical Devices / Windows):** Open Staff in Chrome normal profile on `:3000`, and Farmer/Operator in a separate Incognito window (or phone on same LAN) so sessions stay independent.

---

## 3. Recovery Playbook (If Anything Breaks Live)

| Failure Scenario | Immediate 10-Second Recovery |
|---|---|
| **Dirty data from rehearsal / mid-demo** | Click **Reset Demo** in `/demo` (type `RESET`) -> calls `POST /api/v1/dev/demo/reset-showcase`, OR run `.\.venv\Scripts\python.exe -m scripts.seed_showcase`. |
| **Network blocks Supabase TCP 5432 / Server unreachable** | Click **"Use offline demo data"** on the top red banner (`ServerStatusBanner`). Starts MSW at runtime using `frontend/src/mocks/snapshot.json` + Golden Path handlers and displays a clear `"Demo data (offline snapshot active)"` ribbon. |
| **Supabase project paused (`INACTIVE`)** | Open Supabase Dashboard -> **Restore / Resume** project `dharti` (`gwhycgveblqctpsbidag`), wait ~60s until `ACTIVE_HEALTHY`, then click **Reconnect live backend** on the ribbon. |
| **Browser / laptop freeze** | Play the pre-recorded backup walkthrough video at [docs/demo-backup.webm](file:///d:/oodo/docs/demo-backup.webm) (screenshots in [docs/screens/](file:///d:/oodo/docs/screens/)). |

---

## 4. 7-Minute Script Timing & Who Clicks What

| Time | Presenter / Role | Screen & Clicks | Key Judge Takeaway |
|---|---|---|---|
| **0:00 – 0:45** | **Owner (Vikram)** | Login (`/login`) -> Dashboard (`/`) | Farmland branding (`"Smarter Resources. Fairer Access. Better Farming."`), live KPIs, 7 Indore villages + Dharti Yard hero map, Live Activity Feed (`2s` polling). |
| **0:45 – 1:45** | **Owner -> GeoRoute Map** | `/map` -> Route `Betma -> Mhow` (`tractor`) | Direct `kachha` mud track (`27.04 km`, `270.4 min`) avoided via `Betma -> Yard -> Rau -> Mhow` (`168.4 min`, **`102.0 min` saved**). Pure Python Dijkstra + bisect feasibility. |
| **1:45 – 3:15** | **Split Screen (`/demo`) — Ramesh (Phone) + Staff (Right)** | Click **Ramesh Patel** in Left Persona Switcher -> **Book Machine** -> add **12 bigha** Depalpur field (`0.30` factor = `3.60 ac`) -> Seed Drill (`₹900/ac`) -> Submit | Phone shows animated **"What happens next"** checklist in Hindi (`₹3,240.00`, zero GST). Right side flashes booking toast -> **Impact Drawer** opens automatically: FLIP displaced rows, nearest machine, AgriPulse demand bar chart, GST-free bill. |
| **3:15 – 4:15** | **Manager (Right Tab -> Queue / Scheduler)** | Open **FairQueue** tab -> Attempt `TR-01` Mhow booking at `10:15` (after Rau job ending `10:00`) | Returns **`409 TRAVEL_INFEASIBLE`** (`37.7 min` needed vs `15.0 min` available, earliest feasible `10:40`) + 3 alternatives + warning logged in Live Activity Feed. |
| **4:15 – 5:30** | **Owner -> AgriPulse Tab** | Open **AgriPulse** tab (Day 4: `Depalpur 98.1 mm`) -> Click **Advance 1 Day** | Day 5 triggers `Depalpur (120.6 mm)`, `Gautampura (103.7 mm)`, `Betma (101.1 mm)` crossing `100 mm` simultaneously; transparent `SIMULATED` + `Assumption` badges. |
| **5:30 – 6:30** | **Sunita / Staff -> FieldProof** | Click **Sunita Bai** -> confirm pending job; OR click **Fast-forward clean job** -> `/jobs/:id?tab=evidence` | Stale hash returns `409 STALE_RECORD`; current hash auto-verifies & generates GST-free `DH-YYYY-NNNNNN` invoice; SHA-256 chain & daily Merkle proof verify intact. |
| **6:30 – 7:00** | **Owner (Wrap-up)** | Show `/bookings/queue` (`Why this order?` + `Allocate next` dry run) & Q&A | Highlight `EXCLUDE USING gist` double-booking impossibility, `IndexedMaxHeap`, and honest FieldProof / AgriPulse guardrails. |
