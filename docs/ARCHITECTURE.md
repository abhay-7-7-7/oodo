# Dharti Agri Rentals — Backend Architecture

> Modular monolith built with Python 3.12, FastAPI, SQLAlchemy 2.0 (sync, psycopg3), Alembic, Pydantic v2, and PostgreSQL 16 (`btree_gist`). All timestamps are `timestamptz` stored in UTC and evaluated in `Asia/Kolkata` (`IST`). All money uses `NUMERIC(12,2)` (`Decimal`) serialized as 2-decimal strings (`"3240.00"`), with zero GST on agricultural machine hire.

## 1. High-Level System Architecture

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

## 2. End-to-End Request & Event Flow

```mermaid
sequenceDiagram
    participant Staff as Manager / Owner
    participant API as FastAPI + Impact/Bookings
    participant FQ as FairQueue (IndexedMaxHeap)
    participant Geo as GeoRoute (O(1) Matrix + Bisect)
    participant PG as Postgres (Advisory Lock + GIST)
    participant FP as FieldProof (Hash Chain + Merkle)
    participant Ev as ActivityEventPublisher

    Staff->>API: POST /bookings (e.g. Ramesh 12 bigha Depalpur)
    API->>PG: Convert bigha -> acres (0.30 factor = 3.60 ac)
    API->>FQ: Rank pending queue + compute displacement
    API->>Ev: Emit bilingual EN/HI activity_events (bookings + fairqueue)

    Staff->>API: POST /bookings/{id}/schedule
    API->>PG: pg_advisory_xact_lock(resource_id)
    API->>Geo: Check prev/next allocations + machine current_village_id
    Geo-->>API: Feasible OR 409 TRAVEL_INFEASIBLE + alternatives
    API->>PG: INSERT booking_allocations (EXCLUDE USING gist prevents overlap)

    Note over Staff,FP: Operator starts, uploads SHA-256 evidence, completes
    API->>FP: Append job_records v1 + job_events (per-job SHA-256 chain)
    FP-->>API: Anomaly flags + Decimal bill preview
    Note over Staff,FP: Farmer confirms bound record_hash -> Invoice DH-YYYY-NNNNNN
    API->>Ev: Publish verified + invoice_generated events
```

## 3. Isolated DSA & Complexity Reference (`app/algorithms/`)

Every algorithmic data structure lives in pure Python under `app/algorithms/` with zero FastAPI, SQLAlchemy, or database imports so it can be unit-tested and benchmarked in isolation.

| Module | File | Data Structure / Algorithm | Time Complexity | Space Complexity | Role in Dharti |
|---|---|---|---|---|---|
| **GeoRoute** | `app/algorithms/graph.py` | Adjacency dict-of-dicts `WeightedGraph` | `O(1)` edge insert/lookup | `O(V + E)` | Static 8-node (7 villages + depot) road network |
| **GeoRoute** | `app/algorithms/dijkstra.py` | Binary min-heap (`heapq`) with lazy deletion + all-pairs matrix | `O((V + E) log V)` per source; `O(V (V + E) log V)` all-pairs | `O(V^2)` matrix | Shortest travel minutes avoiding slow/muddy `kachha` edges |
| **GeoRoute** | `app/algorithms/feasibility.py` | Binary search (`bisect`) on sorted allocations | `O(log n)` per insertion check; `O(k + log n)` earliest start | `O(n)` | Verifies `E + travel(Vp->V) <= start` & `end + travel(V->Vn) <= Sn` |
| **FairQueue** | `app/algorithms/indexed_heap.py` | `IndexedMaxHeap` (array + `item_id -> index` dict) | `O(n)` `heapify_from` (Floyd); `O(log n)` push/pop/update/remove; `O(k log n)` `top_k` | `O(n)` | Deterministic priority ranking `(score, -created_at, -id)` |
| **FairQueue** | `app/algorithms/fairqueue_scoring.py` | Multi-factor linear scoring + starvation guard | `O(n log n)` full rank | `O(n)` | Transparent `U, W, F, G, D` breakdown & overrides |
| **FairQueue** | `app/algorithms/fairness_metrics.py` | Jain fairness index + percentiles | `O(n)` mean/Jain; `O(n log n)` percentiles | `O(n)` | Season fairness evaluation across farmers |
| **FieldProof** | `app/algorithms/hashchain.py` | Canonical JSON + SHA-256 per-job hash chain | `O(m)` verify chain of `m` records/events | `O(m)` | Tamper-evident append-only job records & events |
| **FieldProof** | `app/algorithms/merkle.py` | Binary SHA-256 Merkle tree (odd leaf duplication) | `O(n)` build; `O(log n)` proof & verify | `O(n)` | Daily `fieldproof_anchors` root commitment |
| **FieldProof** | `app/algorithms/polygon.py` | Equirectangular projection + Shoelace + `O(n^2)` segment intersection | `O(n)` area; `O(n^2)` simplicity check (`n <= 300`) | `O(n)` | Boundary-trace area in acres & bowtie rejection |
| **FieldProof** | `app/algorithms/billing_rules.py` | Exact `Decimal` half-up billing rule calculator | `O(1)` | `O(1)` | Zero-GST itemized lines & indicative/final totals |
| **FieldProof** | `app/algorithms/evidence_flags.py` | Deterministic anomaly rule evaluator | `O(k)` over `k` evidence files | `O(k)` | Detects `METER_GAP`, `PHOTO_DUPLICATE`, `GPS_OUTSIDE_FIELD`, etc. |
| **AgriPulse** | `app/algorithms/agripulse/rainfall.py` | Prefix sums + `bisect` threshold search + sliding-window rolling sum | `O(n)` prefix/rolling; `O(log n)` first crossing | `O(n)` | Exact once-per-season crossing & forecast warning |
| **AgriPulse** | `app/algorithms/agripulse/demand.py` | Per-day adoption & profile allocation | `O(f + d)` (`f` fields, `d` window days) | `O(d)` | Separates known booked vs `is_assumption` expected demand |
| **AgriPulse** | `app/algorithms/agripulse/capacity.py` | Pool bottleneck minimum (`machines`, `tractors`, `operators`) | `O(d * s)` | `O(d)` | Daily remaining acres & bottleneck identification |
| **AgriPulse** | `app/algorithms/agripulse/planner.py` | Greedy nearest idle pre-positioning heuristic | `O(v * m)` | `O(v + m)` | Ranked relocation recommendations (explicitly heuristic) |
| **AgriPulse** | `app/algorithms/agripulse/maintenance.py` | Rule-based MTBF & interval projection | `O(b)` (`b` breakdowns) | `O(1)` | `confidence="rule_based"` maintenance risk classification |

## 4. Extensibility Seams (`app/core/strategies.py`)

Services interact with pluggable protocols rather than concrete implementations:
1. `QueueStrategy`: `FairQueueStrategy` (`QUEUE_STRATEGY=fairqueue`) or `FIFOQueueStrategy` (`fifo`)
2. `AllocationStrategy`: `GeoAllocationStrategy` (`ALLOCATION_STRATEGY=nearest`) or `FirstAvailableAllocationStrategy` (`first`)
3. `TravelTimeProvider`: `GraphTravelTimeProvider` (`TRAVEL_PROVIDER=graph`) or `FixedBufferTravelTimeProvider` (`fixed`)
4. `UrgencyProvider`: `RainfallUrgencyProvider` / `CropWindowUrgencyProvider`
5. `DurationEstimator`: `ThroughputDurationEstimator`
6. `EventPublisher`: `ActivityEventPublisher` (persists bilingual rows to `activity_events` with 2,000-row retention and `separate_tx` support so rejected `409 TRAVEL_INFEASIBLE` attempts still show up in the live feed)
7. `StorageBackend`: `LocalDiskStorageBackend` (`/media/...`)
8. `NotificationSender`: `MockNotificationSender` (writes Hindi/English rows to `notifications`)

## 5. Demo Polish Assumptions Log

1. **Activity feed retention:** `record_activity_event` retains the newest `2,000` rows in `activity_events` (pruned by `id` whenever rows exceed 2,000).
2. **Failed travel attempts in feed:** `TRAVEL_INFEASIBLE` (`409`) events are written via `separate_tx=True` (an independent session commit) so the rolled-back scheduling transaction never hides the conflict event from the live feed.
3. **Showcase version tracking:** `scripts/seed_showcase.py` records `showcase_version` (`2026.12.showcase.1`) and `showcase_seeded_at` inside `agripulse_settings` so `GET /api/v1/health` reports showcase readiness without adding another table.
4. **Impact endpoint read-only guarantee:** `GET /api/v1/bookings/{id}/impact` evaluates FairQueue `displaced` bookings by passing `exclude_booking_ids={booking_id}` to `rank_queue_entries`, and AgriPulse before/after demand/shortage by passing `exclude_booking_ids={booking_id}` to `preview_plan` — both read-only with zero DB mutations.
5. **Relative IST showcase timing:** All timestamps in `scripts/seed_showcase.py` are anchored to `today_business()` (`Asia/Kolkata`) so tomorrow's `10:00` Rau finish / `10:15` Mhow conflict, overdue invoices, and overdue tool rentals remain fresh regardless of the demo date.
6. **Showcase Monsoon seed:** `MONSOON_SHOWCASE_SCENARIO_SEED = 1` with `sim_day = 4` is asserted to stay below `100 mm` on Day 4 (`Depalpur 98.1 mm`, `Gautampura 83.8 mm`, `Betma 81.7 mm`) and cross `100 mm` strictly on Day 5 (`Depalpur 120.6 mm`, `Gautampura 103.7 mm`, `Betma 101.1 mm`).
7. **Demo helpers gating:** `POST /api/v1/dev/demo/fast-forward-job` and `POST /api/v1/dev/demo/reset-showcase` require both `DEMO_TOOLS=true` and `owner` role, and drive the real scheduling, job, FieldProof, and billing services so audit logs and hash chains remain genuine.
8. **HTTP caching & observability:** Read-heavy `/geo/meta`, `/geo/roads`, `/geo/matrix-table`, and `/geo/travel-matrix` responses support `ETag` (`W/"geo-v{graph_version}-..."`) and `304 Not Modified` backed by an in-memory cache keyed on `graph_version`. Every HTTP request receives an `X-Request-ID` response header and structured duration log.
