# Dharti Agri Rentals — Judge Q&A Cheat Sheet

### 1. Why a modular monolith instead of microservices?
Dharti manages ~1,200 farmers and 25 machines on a single shared relational dataset where scheduling, travel-feasibility, FairQueue displacement, FieldProof invoicing, and AgriPulse demand all share transactional invariants. A modular monolith (`app/modules/<name>/{models,schemas,service,router}.py`) gives clean domain boundaries, zero network serialization overhead inside transactions, and atomic PostgreSQL guarantees (`pg_advisory_xact_lock` + `EXCLUDE USING gist`) while keeping pure DSA isolated under `app/algorithms/`.

### 2. How do you guarantee a tractor or operator is NEVER double-booked under concurrency?
Two layers work together inside the scheduling transaction:
1. **Application advisory lock + GeoRoute gap check:** `pg_advisory_xact_lock` keyed per `resource_id` (acquired in sorted UUID order to avoid deadlocks) serializes concurrent schedulers for the same machine/operator while checking travel gaps from `machine.current_village_id` (or previous/next allocations).
2. **Database constraint:** `booking_allocations` enforces `EXCLUDE USING gist (resource_id WITH =, during WITH &&) WHERE (status = 'active')`, making double-booking impossible even if a caller bypasses the service layer.

### 3. Why doesn't GeoRoute call Google Maps or OSRM on every request?
Rural farm roads (`kachha` tracks vs `state_highway`) often behave differently by season/equipment (`condition_factor=2.0` on monsoon-damaged Betma–Mhow). Dharti precomputes an 8x8 all-pairs matrix (`travel_times`) with our pure-Python `heapq` Dijkstra (`O(V(V+E) log V)`), keeps it in memory keyed by `graph_version` (`O(1)` lookup per scheduling check), and supports offline OSRM caching (`scripts/seed_geo.py --source osrm` -> `data/osrm_cache.json`) with zero runtime dependency on external routing APIs.

### 4. Why build `IndexedMaxHeap` instead of using Python's `heapq`?
In FairQueue, bookings can change priority dynamically (admin edits deadline, owner pins/demotes, wait time grows, or a booking is scheduled/cancelled). Standard `heapq` does not support `O(log n)` arbitrary `update_key` or `remove(id)`. `IndexedMaxHeap` pairs a binary max-heap array with an `item_id -> index` dictionary (`O(n)` Floyd `heapify_from`, `O(log n)` `update_key`/`remove`, `O(k log n)` `top_k`), rebuilt statelessly per request for multi-worker correctness.

### 5. How does FairQueue prevent small or older bookings from starving forever?
1. **Fairness factor (`F = 1 / (1 + served_jobs)`):** A farmer with `0` jobs this season scores `1.0` vs `0.25` for a farmer with `3` jobs.
2. **Group anti-gaming (`G`):** Group boost activates only when pending group bookings for the same service reach `G_min_size` (default `5`), stopping individuals from piggybacking on a group.
3. **Starvation guard:** Any pending booking waiting longer than `starvation_hours` (`96h`) overrides all scored bookings (oldest first).
4. **Accountable overrides:** Only the `owner` can `pin_top`/`demote`, with a mandatory >=10-char reason, optional expiry, `max_overrides_per_day=3`, and audit logging — and overrides never alter underlying scores.

### 6. How tamper-evident is FieldProof really? (Honest threat model)
- **What it protects against:** Silent post-submission edits by operators, staff, or even raw `UPDATE`/`DELETE` SQL (`BEFORE UPDATE OR DELETE` Postgres triggers on `evidence_files`, `job_records`, `job_events`, `fieldproof_anchors`), stale-record farmer confirmations (`409 STALE_RECORD`), duplicate photo reuse across jobs (`SHA-256` check), and GPS/meter discrepancies (`12` deterministic flags).
- **What it does NOT protect against:** A superuser dropping triggers or rewriting the entire chain + recomputing daily Merkle roots simultaneously. External anchoring (publishing the daily `fieldproof_anchors.merkle_root`) closes that gap.

### 7. Does AgriPulse claim to predict crop yields or guarantee farmer adoption?
**No.** Honesty rules are built into the schema and responses:
- Every rainfall number explicitly states `data_source` (`simulated` | `manual` | `open_meteo` | `open_meteo_archive`), and Open-Meteo data carries `"Weather data by Open-Meteo.com (CC BY 4.0)"`.
- Behavioral estimates (`adoption_rate`, `daily_profile`) carry `is_assumption=true` and separate **known booked acres** from **expected additional acres**.
- Maintenance risk outlook uses deterministic breakdown counts and MTBF (`>=3` events) and is explicitly labelled `confidence="rule_based"` — never an ML failure prediction.

### 8. Why is GST always `0.00`?
Under Indian GST rules for agricultural machinery hire, farm services are GST-exempt. Every invoice enforces `tax = Decimal("0.00")` and carries `"Machine hire for farming: no GST"`.

### 9. What if internet or external weather APIs fail during a live demo?
- Open-Meteo calls have an 8-second timeout + 2 retries and fall back to cached `weather_cache` rows with `stale=true` instead of erroring.
- In demo mode (`Monsoon onset`, `seed=1`), rainfall runs deterministically from Postgres (`data_source="simulated"`), requiring zero external HTTP calls.
- GeoRoute runs from static `data/geo_static.json` + in-memory `travel_times`, and our frontend supports plain neumorphic map rendering even if OSM tiles are unavailable.
