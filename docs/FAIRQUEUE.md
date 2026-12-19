# FairQueue — Transparent & Explainable Booking Prioritisation

FairQueue ranks pending bookings (`status = 'requested'`) using a deterministic, normalised weighted score so managers, owners, and farmers can see exactly **why** every booking holds its position.

## Formula

```text
P = wU * U + wW * W + wF * F + wG * G + wD * D
```

Default weights (all non-negative, must sum to `1.0` within `1e-9` tolerance):

| Factor | Name | Default Weight | Normalisation Formula | Default Parameters |
|--------|------|----------------|-----------------------|--------------------|
| `U` | Urgency (laxity-based) | `0.30` | `1 - clamp(laxity_hours / L_max, 0, 1)` where `laxity = (deadline - now) - est_duration`. `laxity <= 0` ⇒ `U = 1.0`, `at_risk = true`. No deadline ⇒ `U = 0.0`. | `l_max_hours = 168` (7 days) |
| `W` | Waiting time | `0.25` | `clamp((now - created_at) / W_max, 0, 1)` | `w_max_hours = 72` (3 days) |
| `F` | Farmer fairness | `0.20` | `1 / (1 + served_jobs)` where `served_jobs` counts verified jobs in the current season (`monsoon` 1 Jun–31 Oct, `winter` 1 Nov–31 Mar) | configurable month/day bounds |
| `G` | Group priority | `0.15` | `clamp(count / G_ref, 0, 1)` if `group_id` set AND pending group bookings for the same service `>= G_min_size`; else `0` | `g_min_size = 5`, `g_ref = 20` |
| `D` | Distance suitability | `0.10` | `1 - clamp(t_nearest / D_max, 0, 1)` where `t_nearest` is min travel minutes to depot or any other pending/scheduled booking of the same service on the same date. Fixed provider ⇒ `0.5` for all. | `d_max_minutes = 90` |

Every factor is normalised to `[0, 1]`, so `P ∈ [0, 1]`.

**Deterministic tie-break order:** higher `P` → earlier `created_at` → lexicographically smaller `booking_id`.

## Why an Indexed Max-Heap + O(n) Per-Request Rebuild (and Why Stale Heap Keys Fail)

Two factors (`U` and `W`) depend directly on wall-clock `now`, and `G` / `D` depend on the live set of sibling pending/scheduled bookings. If bookings sat in a long-lived heap in memory:

1. **Stale keys:** As time passes, an older booking's `W` and an approaching deadline's `U` silently grow — leaving cached heap keys out of order relative to `now` (and producing different answers across workers).
2. **Dynamic group/distance shifts:** When a booking is cancelled or scheduled, sibling `G` counts and `D` nearest-neighbour travel times change immediately.

Instead, FairQueue holds **no global mutable queue state**: on each request it loads live DB inputs, computes fresh scores, builds an `IndexedMaxHeap` via **Floyd's bottom-up `heapify_from` in `O(n)`**, and extracts the top `k` entries in **`O(k log n)`** without mutating the heap. That guarantees exact, reproducible, multi-worker-safe rankings while remaining well under 1 second for 5,000 entries.

### Complexity Table (`app/algorithms/indexed_heap.py`)

| Operation | Time Complexity | Space Complexity |
|-----------|-----------------|------------------|
| `push(id, key)` | `O(log n)` | `O(1)` |
| `peek()` | `O(1)` | `O(1)` |
| `pop()` | `O(log n)` | `O(1)` |
| `update_key(id, key)` | `O(log n)` | `O(1)` |
| `remove(id)` | `O(log n)` | `O(1)` |
| `contains(id)` | `O(1)` avg | `O(1)` |
| `heapify_from(items)` | `O(n)` | `O(n)` |
| `top_k(k)` (non-mutating) | `O(k log k) ≤ O(k log n)` | `O(k)` |
| Full `rank_queue` rebuild | `O(n log n)` (heap pop all) | `O(n)` |

## Starvation Guard & Manual Overrides

- **Tier order:**
  1. Active `pin_top` overrides (owner-only)
  2. `starvation_guard` bookings (`wait_hours > starvation_hours`, default `96 h`), ordered **oldest first**
  3. Normal scored bookings ordered by `IndexedMaxHeap`
  4. Active `demote` overrides (owner-only)
- **Override policy:**
  - Owner role only (`403` for managers/operators/farmers).
  - Required `reason` (minimum 10 characters), optional `expires_at`.
  - Daily cap of `max_overrides_per_day` (default `3`, returns `409 OVERRIDE_LIMIT_EXCEEDED`).
  - Overrides **never alter stored scores** and are always visibly flagged in both staff and public queue responses.
  - Revocation requires a reason and every action writes an `audit_log` entry.

## Worked 5-Booking Example (default weights)

Assume `L_max = 168 h`, `W_max = 72 h`, `G_min = 5`, `G_ref = 20`, `D_max = 90 min`, `starvation = 96 h`:

| Booking | Laxity (h) | U | Wait (h) | W | Served | F | Grp cnt | G | t_near (m) | D | Score `P` | Tier / Rank |
|---------|-----------:|--:|---------:|--:|-------:|--:|--------:|--:|-----------:|--:|----------:|-------------|
| **B1** | 12 | 0.9286 | 24 | 0.3333 | 0 | 1.0000 | 0 | 0.0000 | 0 | 1.0000 | `0.6619` | Normal #2 |
| **B2** | -2 | 1.0000 | 12 | 0.1667 | 1 | 0.5000 | 10 | 0.5000 | 15 | 0.8333 | `0.6000` | Normal #3 (`at_risk`) |
| **B3** | 140 | 0.1667 | 102 | 1.0000 | 3 | 0.2500 | 0 | 0.0000 | 60 | 0.3333 | `0.3833` | **Starved #1** |
| **B4** | 96 | 0.4286 | 48 | 0.6667 | 0 | 1.0000 | 4 | 0.0000 | 30 | 0.6667 | `0.5619` | Normal #4 |
| **B5** | 168 | 0.0000 | 6 | 0.0833 | 2 | 0.3333 | 0 | 0.0000 | 90 | 0.0000 | `0.0875` | Normal #5 |

Notice **B3** has a lower numeric score (`0.3833`) than B1 (`0.6619`), yet ranks **#1** because its 102 h wait exceeds the 96 h starvation threshold. **B4** has 4 group bookings (`< G_min = 5`), so `G = 0.0000`.

Check B1's arithmetic:
`0.30 * 0.9286 + 0.25 * 0.3333 + 0.20 * 1.0000 + 0.15 * 0.0000 + 0.10 * 1.0000 = 0.2786 + 0.0833 + 0.2000 + 0.0000 + 0.1000 = 0.6619`.

## Assumptions

1. **Season boundaries:** Monsoon runs 1 Jun–31 Oct and Winter runs 1 Nov–31 Mar (in `Asia/Kolkata`, configurable inside `fairqueue_config.params`). Dates in April–May fall into the winter window ending Mar 31 of the same year / prior winter.
2. **UrgencyProvider seam:** Default `CropWindowUrgency` sets `deadline` to `requested_date + window_days` at business-day end (`20:00 Asia/Kolkata`). A future rainfall module can swap this seam without changing scoring.
3. **Config versioning:** `fairqueue_config` is append-only; a partial unique index guarantees at most one row has `is_active = true`. If unseeded, an in-memory default (`version = 0`) is used safely.
4. **Switching strategy:** Set `QUEUE_STRATEGY=fifo` in `.env` to restore pure FIFO ordering on `GET /api/v1/bookings/queue`.
5. **Public queue privacy:** `GET /api/v1/public/queue` returns only short booking codes (`BK-XXXXXX`), village, service, requested date, rank, approximate wait hours, one-line reason, and boolean flags — zero names, phones, or amounts.

## Running the Demo & Benchmark

```bash
make fairqueue-demo    # python -m scripts.fairqueue_demo (20 bookings, dry run + real allocation)
make fairqueue-bench   # python -m scripts.fairqueue_benchmark (FIFO vs FairQueue simulator)
```

Measured benchmark results are saved to [fairqueue_benchmark.md](fairqueue_benchmark.md) and [benchmark.json](../benchmark.json).
