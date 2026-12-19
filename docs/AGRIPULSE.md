# AgriPulse — Weather-Triggered Demand & Capacity Intelligence

## 1. What AgriPulse Is (and Is Not)

**AgriPulse** monitors village-level rainfall accumulation and forecasts (or calendar crop windows), translates threshold crossings into transparent demand estimates across registered fields, compares that demand against real fleet/operator capacity, and surfaces **manager-approved** operational actions (machine pre-positioning, maintenance warnings, farmer outreach, and FairQueue-ordered scheduling).

**AgriPulse does NOT:**
- Train ML models or produce statistical/black-box forecasts.
- Predict crop yields, pest outbreaks, or commodity prices.
- Use paid weather APIs, satellite imagery, or real SMS gateways.
- Auto-commit plans or schedule jobs without explicit manager/owner approval.

---

## 2. Honesty & Transparency Rules

Every AgriPulse response enforces three strict provenance rules:
1. **`data_source` everywhere:** Every rainfall observation, forecast, trigger, plan, and `/geo/villages` rain summary carries `data_source` (`simulated | manual | open_meteo | open_meteo_archive`). When simulation mode is active, all responses report `data_source: "simulated"` so the frontend always renders a clear `SIMULATED` banner.
2. **Configurable assumptions flagged (`is_assumption = true`):** Parameters representing behavioral heuristics (such as `default_adoption_rate = 0.60`, `utilisation_factor = 0.70`, `default_daily_profile`, `travel_adjust_per_100mm`) are flagged `is_assumption: true` and are never presented as empirically validated predictions.
3. **Rule-based maintenance outlook:** Every maintenance risk classification returns `confidence: "rule_based"`, explicitly labels `mtbf_hours = null` with `insufficient_data: true` when fewer than 3 breakdown readings exist, and exposes its threshold rationale.

---

## 3. Formulas & Worked Examples

### 3.1 Rainfall Accumulation & Crossing
- **Cumulative:** `cum_mm(v, d) = sum(obs_mm from season_start to d)` (`O(n)` prefix sum, `O(log n)` binary search `first_crossing_index` for `cum >= threshold_mm`).
- **Crossing trigger (`crossed`):** Fires **at most once** per `(rule, village, season_key, sim_run_id)` on the first day `cum_before < threshold_mm <= cum_after`. Window: `[crossing_date, crossing_date + demand_window_days)`.
- **Forecast warning (`forecast_warning`):** When `cum_now < threshold_mm` and `project_crossing(cum_now, forecast_daily, threshold_mm)` returns an offset `1..forecast_lookahead_days`, a warning trigger is raised with `expected_cross_date = ref_today + offset`.

### 3.2 Demand Estimation (Worked Example)
Given Depalpur has **100.0 acres** of registered `soybean` fields (`field_areas = [40, 35, 25]`), **10.0 acres** already served this season (`verified` jobs), and **15.0 acres** in open bookings (`10.0` requested for Day 0, `5.0` requested for Day 1):

$$\text{potential\_acres} = \max(0, 100.0 - 10.0 - 15.0) = 75.0\text{ acres}$$

With default `adoption_rate = 0.60` (`is_assumption = true`) and `daily_profile = [0.30, 0.30, 0.20, 0.12, 0.08]`:

$$\text{expected\_total} = 75.0 \times 0.60 = 45.0\text{ acres}$$

| Day | Offset | Known Booked | Expected Additional (`45.0 × profile[d]`) | Total Demand |
|---|---:|---:|---:|---:|
| Day 0 | 0 | 10.0 | `45.0 × 0.30 = 13.5` | **23.5 ac** |
| Day 1 | 1 | 5.0 | `45.0 × 0.30 = 13.5` | **18.5 ac** |
| Day 2 | 2 | 0.0 | `45.0 × 0.20 = 9.0` | **9.0 ac** |
| Day 3 | 3 | 0.0 | `45.0 × 0.12 = 5.4` | **5.4 ac** |
| Day 4 | 4 | 0.0 | `45.0 × 0.08 = 3.6` | **3.6 ac** |

For follow-up rules (e.g. `combine_harvester -> straw_reaper` at `follow_up_area_pct = 0.80`), follow-up demand is lagged by `1..7` days (`day + lag_days`).

### 3.3 Pool-Based Capacity & Shortage
$$\text{units} = \min(\text{available implements}, \text{available tractors (if needed)}, \text{eligible operators})$$
$$\text{effective\_minutes} = \text{shift\_hours} \times 60 \times \text{utilisation\_factor}$$
$$\text{efficiency} = \frac{\text{avg\_job\_minutes}}{\text{avg\_job\_minutes} + \text{travel\_overhead\_minutes}}$$
$$\text{capacity\_acres\_day} = \text{units} \times \text{effective\_minutes} \times \frac{\text{throughput\_acres\_per\_hour}}{60} \times \text{efficiency}$$
$$\text{remaining\_capacity} = \max(0, \text{capacity\_acres\_day} - \text{committed\_acres})$$
$$\text{shortage\_day} = \max(0, \text{demand\_by\_day} - \text{remaining\_capacity})$$

`bottleneck_pool` identifies the smallest pool (`tractors`, `seed_drill`, `operators`, etc.).

---

## 4. Assumptions & Calibration Table

| Setting Key | Default | `is_assumption` | How to Calibrate Once Past-Season Data Exists |
|---|---:|---:|---|
| `default_adoption_rate` | `0.6` | **true** | Compute `verified_acres / eligible_crop_acres` across triggered villages from prior Kharif/Rabi seasons. |
| `default_daily_profile` | `[0.30, 0.30, 0.20, 0.12, 0.08]` | **true** | Group prior bookings' `requested_date - crossing_date` offsets and normalize shares per day. |
| `utilisation_factor` | `0.7` | **true** | Divide actual job meter hours by total operator shift hours during peak season weeks. |
| `travel_adjust_per_100mm` | `0.5` | **true** | Compare FieldProof GPS route durations on rainy vs dry days across village roads. |
| `provider` | `"simulated"` | false | Switch to `"manual"` or `"open_meteo"` via `PUT /api/v1/agripulse/settings`. |
| `shift_hours` | `14` | false | Matches business operating hours (`06:00–20:00 IST`). |
| `forecast_lookahead_days` | `7` | false | Lookahead horizon for `forecast_warning` triggers. |
| `notify_cooldown_hours` | `24` | false | Minimum hours between proactive outreach messages per farmer. |
| `auto_travel_adjust` | `false` | false | Opt-in toggle for auto-updating GeoRoute `rain_multiplier` from 24h rainfall. |

---

## 5. Rainfall Providers & Attribution

- **`SimulatedRainfallProvider` (default):** Reads observations & seeded forecasts only from the active `simulation_runs` record (`sim_today` independent of wall clock).
- **`ManualRainfallProvider`:** Reads manual rain-gauge entries logged via `POST /api/v1/agripulse/rainfall` (`source="manual"`, `sim_run_id=0`).
- **`OpenMeteoProvider`:** Backend-only `httpx` client (8s timeout, 2 retries) fetching Open-Meteo `forecast` + `archive` daily `precipitation_sum`, cached in `weather_cache` with 3-hour TTL. Any upstream failure falls back cleanly to cached payloads and sets `stale: true`. Responses include attribution: `"Weather data by Open-Meteo.com (CC BY 4.0)"`.

---

## 6. Recommendation Catalog

1. **`MOVE_MACHINE`:** Greedy nearest-idle pre-positioning (`greedy_preposition_machines`, heuristic — not globally optimal) constrained so repositioning never increases total travel vs remote dispatch. One-click applicable via `PUT /machines/{id}/location`.
2. **`PRE_SEASON_SERVICE`:** Machine projected to cross its `service_interval_hours` threshold inside the demand window.
3. **`BRING_BACK_MACHINE`:** Machine currently `in_service` that would restore +1 active unit if returned before peak demand.
4. **`OPERATOR_COVER`:** Overlapping `operator_leaves` or an `operators` pool bottleneck.
5. **`EXTEND_SHIFT`:** Suggested only when shortages exist and shift ends before `20:00`.
6. **`CLUSTER_VILLAGES`:** When `travel_overhead_minutes >= 25`, highlights adjacent village pairs (`<= 35 min` apart in GeoRoute) to batch together.
7. **`SPARES_LOW`:** Any `spare_parts` SKU with `qty_on_hand <= reorder_level`.
8. **`FARMER_OUTREACH`:** High expected additional demand (`>= 15 acres`) — enables dry-run preview and cooldown-enforced Hindi farmer alerts.

---

## 7. Maintenance Outlook Thresholds

- `hours_remaining = (last_service_at_hours + service_interval_hours) - engine_hours`
- `projected_crossing_date = start_date + ceil(hours_remaining / projected_daily_hours)` (or `start_date` if `<= 0`, `None` if `projected_daily_hours <= 0`)
- `mtbf_hours`: Mean interval between consecutive `breakdowns.engine_hours_at_report` readings when `>= 3` readings exist; otherwise `null` (`insufficient_data: true`).
- Risk classification:
  - **`high`**: `hours_remaining <= 0`, OR `projected_crossing_date <= window_end`, OR `breakdowns_90d >= 2`
  - **`medium`**: `hours_remaining <= 0.25 * service_interval_hours` OR `breakdowns_90d == 1`
  - **`low`**: all other machines

---

## 8. Running the Demo & Offline Replay Prefetch

```bash
# Seed baseline + AgriPulse defaults, rules, scenarios & maintenance history
make seed-demo

# Run the Monsoon Onset day-by-day CLI demonstration & capacity plan
make agripulse-demo

# Optional (requires internet once): fetch ERA5 reanalysis archive into data/agripulse_replay.json
python -m scripts.agripulse_prefetch_replay --start-date 2024-06-15 --days 12
```
