# Dharti Agri Rentals — Live Judge Demo Script

> **Pre-stage checklist (run 10 minutes before demo):**
> 1. `make showcase` (resets and seeds the deterministic `seed=7` showcase DB relative to today in IST)
> 2. `make preflight` (verify every check prints **GREEN** and exit code is `0`)
> 3. `make demo-facts` (prints live IDs, Ramesh's exact queue rank, nearest machines, and timings from your database)

## Stable Demo Credentials

| Role | Name | Login / Identifier | Credential / OTP | Demo Purpose |
|---|---|---|---|---|
| **Owner** | Vikram Joshi | `owner@dharti.test` | `Passw0rd!` | Full admin, FairQueue overrides, demo helpers |
| **Manager** | Anita Sharma | `manager@dharti.test` | `Passw0rd!` | Scheduling, Impact View, AgriPulse plans, FieldProof review |
| **Mechanic** | Rakesh Yadav | `mechanic@dharti.test` | `Passw0rd!` | Breakdowns, service logs, spare parts alerts |
| **Operator** | Mohan Singh | `+919826000001` | `123456` | Active in-progress job & FieldProof completion |
| **Farmer** | Ramesh Patel | `+919826100001` | `123456` | Depalpur farmer (`0` jobs this season -> `F = 1.0`) |
| **Farmer** | Kailash Verma | `+919826100002` | `123456` | Sarpanch of *Sanwer Kisan Samuh* (8-member group) |
| **Farmer** | Sunita Bai | `+919826100003` | `123456` | Gautampura repeat farmer (`2` verified jobs, unconfirmed job awaiting her confirmation) |

---

## Act 1 — Health & Geography Overview (2 min)

1. Hit `GET /api/v1/health` -> point out live `db_latency_ms`, `alembic_head`, `showcase_version`, `seeded_at`, and `demo_tools`.
2. Show the 7 Indore villages + Dharti Yard depot on `/geo/meta`, `/geo/villages`, `/geo/fleet`:
   - 25 machines (`8` tractors with `3` in Dharti Yard and `5` deployed, `1` broken `RT-08`, `2` `in_service`).
   - Show `GET /api/v1/geo/route?from=<Betma>&to=<Mhow>&machine_type=tractor`:
     - Direct muddy `kachha` edge (`condition_factor=2.0`, `27.04 km`) takes **`270.4 min`**.
     - Dijkstra avoids the muddy edge via `Betma -> Dharti Yard -> Rau -> Mhow` in **`168.4 min`** (saving **`102.0 min`**, listed in `avoided_edges`).

## Act 2 — Farmer Intake, FairQueue & Impact View (3 min)

1. Log in as **Ramesh Patel** (`+919826100001`, OTP `123456`) or act on his behalf as **Anita Sharma**.
2. Add Ramesh's new **12-bigha** Depalpur field (`POST /api/v1/fields`):
   - Depalpur uses `bigha_to_acre = 0.30` -> stored cleanly as **`3.60 acres`**, preserving `entered_value=12`, `entered_unit="bigha"`.
3. Create a Seed Drill booking (`Rs 900.00/acre`, estimated bill **`Rs 3,240.00`**, `tax = "0.00"`, `108 min` at `2.00 ac/hr`).
4. Open `GET /api/v1/bookings/{id}/impact` for Ramesh's booking:
   - **FairQueue:** `F = 1.0` (`0` prior jobs this season) boosts Ramesh near the top ahead of repeat farmers; `displaced` lists the top 5 pending bookings that shifted down.
   - **GeoRoute:** Top 3 nearest feasible machines and travel overhead from their current parked village.
   - **AgriPulse:** Before/after village demand (`+3.60` known acres) and shortage impact.
   - **Live Activity Feed (`GET /api/v1/activity`):** Show the Hindi + English booking and FairQueue rank-shift events automatically emitted.

## Act 3 — Travel-Aware Scheduling & `409 TRAVEL_INFEASIBLE` (2 min)

1. Attempt to schedule the pending **Mhow** booking starting at **`10:15`** tomorrow onto Tractor **`TR-01`** (which finishes a **Rau** job at **`10:00`** tomorrow):
   - Rau -> Mhow along the State Highway (`14.13 km`) requires **`37.7 min`**, while only **`15.0 min`** are available.
   - API returns **`409 TRAVEL_INFEASIBLE`** with `needed_minutes`, `available_minutes`, `earliest_feasible_start` (~`10:38` / `10:40`), and up to 3 feasible alternatives.
   - Check `GET /api/v1/activity` — even the rejected scheduling attempt appears as a warning event (`separate_tx=True`).
2. Schedule using one of the returned alternatives (or after `10:40`) -> succeeds cleanly and is guarded by Postgres `pg_advisory_xact_lock` + `EXCLUDE USING gist`.

## Act 4 — AgriPulse Monsoon Trigger (2 min)

1. Show `GET /api/v1/agripulse/overview`:
   - `data_source = "simulated"`, `simulation.sim_today = Day 4`.
   - On **Day 4**, all 7 villages are still `< 100 mm` (`Depalpur 98.1 mm`, `Gautampura 83.8 mm`, `Betma 81.7 mm`), with forecast warnings visible.
2. Click **Advance 1 Day** (`POST /api/v1/agripulse/simulation/advance {"days": 1}`):
   - On **Day 5**, **`Depalpur` (`120.6 mm`)**, **`Gautampura` (`103.7 mm`)**, and **`Betma` (`101.1 mm`)** cross the `100 mm` threshold simultaneously, firing open `DemandTrigger` alerts and activity feed notifications.
3. Open `POST /api/v1/agripulse/plans/preview`:
   - Show known vs `is_assumption=true` expected acres, bottlenecks, and greedy `MOVE_MACHINE` pre-positioning suggestions.

## Act 5 — FieldProof Tamper-Evident Completion & Billing (3 min)

1. Show the seeded FieldProof variety in `GET /api/v1/fieldproof/review-queue`:
   - `PHOTO_DUPLICATE` (critical flag blocking auto-verify), `METER_GAP`, an amended v2 record with `stale` confirmation, and a disputed job.
2. Demonstrate **Sunita Bai's** unconfirmed completed job (`POST /api/v1/jobs/{id}/confirm`):
   - Submitting an outdated `record_hash` returns **`409 STALE_RECORD`**.
   - Confirming the current `record_hash` auto-verifies and generates a **zero-GST** invoice (`DH-YYYY-NNNNNN`) strictly from the verified record's `calc_breakdown`.
   - Check `GET /api/v1/fieldproof/jobs/{id}/verify-chain` (`valid = true`) and daily Merkle proof (`/proof`).
3. Optional 1-click fast-forward (`DEMO_TOOLS=true`, owner only):
   - `POST /api/v1/dev/demo/fast-forward-job` drives Ramesh's booking end-to-end through real scheduling, job start, SHA-256 photo upload, completion, and confirmation with a verified hash chain.
4. Reset cleanly before the next judge group if needed:
   - `POST /api/v1/dev/demo/reset-showcase` with `{"confirm": "RESET"}` (or `make showcase`).
