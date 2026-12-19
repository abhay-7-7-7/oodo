# GeoRoute — Static 7-Village Graph & Travel-Aware Scheduling

GeoRoute keeps geography small, deterministic, and demo-friendly (**7 Indore villages + 1 depot** in [data/geo_static.json](../data/geo_static.json)), while isolating all graph, shortest-path, and feasibility algorithms inside pure-Python modules under `app/algorithms/` (zero FastAPI/SQLAlchemy/DB imports, zero external graph libraries).

## Static Nodes (`data/geo_static.json`)

> **Disclaimer:** Coordinates are **approximate** and `bigha_to_acre` values are **illustrative**. Existing database `bigha_to_acre` values are preserved on idempotent re-seeds.

| Code | Name (EN) | Name (HI) | Lat | Lng | `bigha_to_acre` | Role / Demo Farmers | Season Share |
|------|-----------|-----------|----:|----:|----------------:|--------------------:|-------------:|
| `depot` | Dharti Yard, Indore | धरती यार्ड, इंदौर | 22.7179 | 75.8333 | 0.40 | Depot (`is_depot=true`) | — |
| `sanwer` | Sanwer | सांवेर | 22.9763 | 75.8276 | 0.40 | 8 (Sanwer Kisan Samuh) | 20% |
| `hatod` | Hatod | हातोद | 22.7941 | 75.7399 | 0.35 | 4 | 15% |
| `gautampura` | Gautampura | गौतमपुरा | 22.9863 | 75.5196 | 0.30 | 3 | 14% |
| `depalpur` | Depalpur | देपालपुर | 22.8518 | 75.5424 | 0.30 | 6 (Depalpur Krishak Mandal) | 18% |
| `betma` | Betma | बेटमा | 22.6862 | 75.6149 | 0.35 | 3 | 12% |
| `rau` | Rau | राऊ | 22.6364 | 75.8107 | 0.45 | 2 | 11% |
| `mhow` | Mhow | महू | 22.5524 | 75.7565 | 0.50 | 2 | 10% |

## 8-Node Road Graph (Tractor 18 km/h, `rain_multiplier = 1.0`)

```mermaid
graph LR
  depot["Dharti Yard (Depot)"]
  sanwer["Sanwer"]
  hatod["Hatod"]
  gautampura["Gautampura"]
  depalpur["Depalpur"]
  betma["Betma"]
  rau["Rau"]
  mhow["Mhow"]

  depot ---|"99.6 min (SH)"| sanwer
  depot ---|"55.4 min (DR)"| hatod
  depot ---|"98.3 min (DR)"| betma
  depot ---|"32.4 min (SH)"| rau
  rau ---|"37.7 min (SH)"| mhow
  hatod ---|"92.0 min (DR)"| depalpur
  depalpur ---|"65.6 min (DR)"| gautampura
  betma ---|"103.3 min (VR)"| depalpur
  sanwer ---|"115.2 min (VR)"| hatod
  sanwer ---|"164.1 min (VR)"| gautampura
  betma -.-|"270.4 min (kachha x2.0)"| mhow
```

Road types: `SH` = `state_highway` (`0.8`), `DR` = `district_road` (`1.0`), `VR` = `village_road` (`1.2`), `kachha` (`1.5`).

**Avoided edge demo (`Betma → Mhow`):**
- Direct `kachha` track (`condition_factor = 2.0`, *"monsoon-damaged track: short but slow"*): `27.04 km` → **`270.4 min`**.
- Chosen Dijkstra path (`Betma → Dharti Yard → Rau → Mhow`): `55.77 km` → **`168.4 min`** (saves **`102.0 min`**).
- `GET /api/v1/geo/route` reports this in `avoided_edges`.

## Edge Weight Formula

```text
distance_km = haversine_km(a, b) * 1.3                 (computed at load time, never hard-coded)
minutes     = (distance_km / speed_kmph) * 60
              * road_type_factor
              * condition_factor
              * rain_multiplier
```

Speed profiles: `tractor`, `rotavator`, `seed_drill`, `straw_reaper` = `18 km/h`; `combine_harvester` = `12 km/h`; `service_vehicle` = `35 km/h`.

## Why a Static Graph?

1. **Instant clarity in demos:** Every team member can trace `Betma → Mhow` and `Rau → Mhow` on a whiteboard and verify every minute by hand.
2. **Deterministic validation:** `data/geo_static.json` is validated on every seed load (Indore bbox `22.4–23.1 N, 75.4–76.0 E`, no self/duplicate edges, connected, known road types).
3. **Zero external runtime dependency:** No PostGIS, no tile server, no live OSRM calls. The legacy kNN generator stays available behind `python -m scripts.seed_geo --generate`.

## Pure Algorithms & Complexity (`app/algorithms/`)

| Module / Function | Data Structure / Algorithm | Time Complexity | Space Complexity |
|-------------------|----------------------------|-----------------|------------------|
| `graph.WeightedGraph` | Adjacency dict of dicts | `O(1)` add/lookup | `O(V + E)` |
| `dijkstra.dijkstra(g, s)` | Binary min-heap (`heapq`) + lazy deletion | `O((V + E) log V)` | `O(V)` |
| `dijkstra.shortest_path(g, s, t)` | Dijkstra with early exit | `O((V + E) log V)` | `O(V)` |
| `dijkstra.all_pairs(g)` | Dijkstra from every node | `O(V (V + E) log V)` | `O(V^2)` |
| `feasibility.find_neighbors` | Binary search (`bisect_right`) | `O(log n)` | `O(1)` |
| `feasibility.insertion_feasible` | Bisect neighbors + both leg checks | `O(log n)` | `O(1)` |
| `feasibility.earliest_feasible_start` | Gap jump rounded up to 5 min | `O(n log n)` | `O(1)` |
| `feasibility.validate_day_plan` | Sort + single linear scan | `O(n log n)` | `O(n)` |
| In-memory matrix lookup | Hash-map snapshot (`TravelMatrixCache`) | `O(1)` | `O(V^2)` |

## Feasibility Rule & Worked Example

For a resource executing `[(Vp, Sp, Ep), (Vn, Sn, En)]`, inserting `(V, S, E)` is feasible iff:
1. No overlap: `Ep <= S` and `E <= Sn`
2. Incoming leg: `Ep + travel(Vp → V) <= S` (if no prior stop that day, `Vp = depot`, `Ep = shift_start`)
3. Outgoing leg: `E + travel(V → Vn) <= Sn`

**Worked example (`Rau 10:00 → Mhow 10:15`):**
- Tractor `TR-01` finishes in `Rau` at `10:00 IST`.
- Next booking in `Mhow` requests `10:15 IST` (`available = 15 min`).
- `travel(Rau → Mhow, tractor) = 14.13 / 18 * 60 * 0.8 * 1.0 * 1.0 = 37.69 min`.
- Since `15.0 < 37.69`, the API returns `409 TRAVEL_INFEASIBLE` with `needed_minutes: 37.69`, `available_minutes: 15.0`, `earliest_feasible_start: 10:38 IST` (5-min demo slot `10:40 IST` succeeds!), and feasible `alternatives` (e.g., `TR-02` starting from the depot).

## Allocation Strategies (`ALLOCATION_STRATEGY`)

- `ALLOCATION_STRATEGY=nearest` (**default**): `GeoAllocationStrategy` picks among travel-feasible eligible resources the one with the **smallest incoming travel time**, breaking ties by lighter day load, then resource code/name.
- `ALLOCATION_STRATEGY=first`: legacy `FirstAvailableAllocationStrategy`.

## How to Add a Village

1. Edit [data/geo_static.json](../data/geo_static.json) — add the village entry (coordinates inside Indore bbox) and at least one connecting road.
2. Run `make geo-seed` (`python -m scripts.seed_geo`).
3. Call `POST /api/v1/geo/rebuild-matrix` (or restart the API).

## Benchmark Summary (Real Run, Seed `20261219`, 5 days, 8 tractors, 200 bookings)

See full details in [georoute_benchmark.md](georoute_benchmark.md) and [benchmark_geo.json](../benchmark_geo.json):

| Metric | (A) Travel-Blind | (B) GeoRoute (`first`) | (C) GeoRoute (`nearest`) |
|--------|-----------------:|-----------------------:|-------------------------:|
| Jobs scheduled | 200 | 183 | 184 |
| Late arrivals | 175 | **0** | **0** |
| Total delay (min) | 61,737.0 | **0.0** | **0.0** |
| Total travel (min) | 23,479.8 | 12,764.6 | **6,395.3** |
| Promise-keeping rate (%) | 12.5 | **100.0** | **100.0** |

## Assumptions

1. **FairQueue `D_max` re-tuned:** On this 8-node graph the maximum tractor pair travel time is `283.14 min` (median ~130–160 min), so `FairQueueParams.d_max_minutes` was updated from `90.0` to **`180.0`** so `D` spreads across `[0, 1]`.
2. **Depot stored as a special village row:** `villages.is_depot = true` marks `"Dharti Yard, Indore"`; it is excluded from `GET /api/v1/villages` (farmer-facing lists) and included in `GET /api/v1/geo/villages` with `is_depot: true`. It is also mirrored in `depots` for backward compatibility.
3. **Reset safety:** `scripts/reset_demo_data.py` refuses to run without `--yes`, prints every table first, refuses non-development `ENVIRONMENT` values, and never truncates `alembic_version`.
4. **Demo & Season Commands:**
   ```bash
   make reset-demo      # truncate domain tables & re-seed 7 villages + 28 farmers
   make georoute-demo   # run scenarios (a)-(d)
   make georoute-bench  # regenerate docs/georoute_benchmark.md & benchmark_geo.json
   ```
