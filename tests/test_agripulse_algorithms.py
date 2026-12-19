"""Pure unit and Hypothesis property tests for AgriPulse algorithms."""

from __future__ import annotations

from datetime import date

import pytest
from app.algorithms.agripulse import (
    IdleMachineCandidate,
    VillageDemandTarget,
    compute_daily_capacity,
    compute_follow_up_demand,
    cumulative,
    detect_crossing,
    detect_shortages,
    estimate_demand,
    first_crossing_index,
    generate_forecast_series,
    generate_recommendations,
    generate_scenario_series,
    greedy_preposition_machines,
    hours_to_service,
    mtbf,
    project_crossing,
    projected_crossing_date,
    risk_level,
    rolling_sum,
)
from hypothesis import given, settings
from hypothesis import strategies as st


@given(
    daily=st.lists(
        st.floats(min_value=0.0, max_value=120.0, allow_nan=False, allow_infinity=False),
        min_size=1,
        max_size=60,
    ),
    threshold=st.floats(min_value=0.1, max_value=1000.0, allow_nan=False, allow_infinity=False),
)
@settings(max_examples=120)
def test_cumulative_monotonic_and_binary_search_matches_brute_force(
    daily: list[float], threshold: float
) -> None:
    cum = cumulative(daily)
    assert len(cum) == len(daily)
    for i in range(1, len(cum)):
        assert cum[i] >= cum[i - 1]

    expected = next((i for i, v in enumerate(cum) if v >= threshold), None)
    assert first_crossing_index(cum, threshold) == expected


@given(
    cum_now=st.floats(min_value=0.0, max_value=200.0, allow_nan=False, allow_infinity=False),
    forecast=st.lists(
        st.floats(min_value=0.0, max_value=80.0, allow_nan=False, allow_infinity=False),
        min_size=0,
        max_size=14,
    ),
    threshold=st.floats(min_value=1.0, max_value=300.0, allow_nan=False, allow_infinity=False),
)
@settings(max_examples=120)
def test_project_crossing_matches_day_by_day_simulation(
    cum_now: float, forecast: list[float], threshold: float
) -> None:
    got = project_crossing(cum_now, forecast, threshold)
    if cum_now >= threshold:
        assert got == 0
    else:
        running = cum_now
        expected: int | None = None
        for day_idx, mm in enumerate(forecast, start=1):
            running += mm
            if running >= threshold:
                expected = day_idx
                break
        assert got == expected


@given(
    series=st.lists(
        st.floats(min_value=0.0, max_value=100.0, allow_nan=False, allow_infinity=False),
        min_size=1,
        max_size=40,
    ),
    window=st.integers(min_value=1, max_value=15),
)
@settings(max_examples=100)
def test_rolling_sum_matches_naive_window(series: list[float], window: int) -> None:
    got = rolling_sum(series, window)
    expected = [round(sum(series[max(0, i - window + 1) : i + 1]), 4) for i in range(len(series))]
    for a, b in zip(got, expected, strict=True):
        assert a == pytest.approx(b, abs=1e-3)


@given(
    daily=st.lists(
        st.floats(min_value=0.0, max_value=80.0, allow_nan=False, allow_infinity=False),
        min_size=2,
        max_size=30,
    ),
    threshold=st.floats(min_value=0.1, max_value=500.0, allow_nan=False, allow_infinity=False),
)
@settings(max_examples=100)
def test_detect_crossing_fires_at_most_once(daily: list[float], threshold: float) -> None:
    cum = cumulative(daily)
    fires = 0
    prev = 0.0
    for c in cum:
        if detect_crossing(prev, c, threshold):
            fires += 1
        prev = c
    assert fires <= 1
    assert (fires == 1) == (cum[-1] >= threshold)


def test_demand_worked_example_and_profile_validation() -> None:
    res = estimate_demand(
        field_areas=[40.0, 35.0, 25.0],
        served_acres=10.0,
        booked_acres=15.0,
        adoption_rate=0.6,
        daily_profile=[0.30, 0.30, 0.20, 0.12, 0.08],
        window_start=date(2026, 6, 20),
        known_by_day={date(2026, 6, 20): 10.0, date(2026, 6, 21): 5.0},
    )
    assert res.registered_acres == 100.0
    assert res.potential_acres == 75.0
    assert res.expected_total_acres == 45.0
    assert res.daily[0].known_acres == 10.0
    assert res.daily[0].expected_additional_acres == pytest.approx(13.5)
    assert res.daily[0].total_demand_acres == pytest.approx(23.5)
    assert sum(d.expected_additional_acres for d in res.daily) == pytest.approx(45.0)

    fu = compute_follow_up_demand(
        primary_daily=res.daily,
        follow_up_area_pct=0.8,
        lag_days=2,
    )
    assert fu[date(2026, 6, 22)] == pytest.approx(23.5 * 0.8)

    with pytest.raises(ValueError):
        estimate_demand(
            field_areas=[10.0],
            served_acres=0.0,
            booked_acres=0.0,
            adoption_rate=0.5,
            daily_profile=[0.5, 0.6],
            window_start=date(2026, 6, 20),
        )


@given(
    pools=st.dictionaries(
        keys=st.sampled_from(["tractors", "implements", "operators"]),
        values=st.integers(min_value=0, max_value=20),
        min_size=1,
        max_size=3,
    ),
    demand=st.floats(min_value=0.0, max_value=200.0, allow_nan=False, allow_infinity=False),
    committed=st.floats(min_value=0.0, max_value=50.0, allow_nan=False, allow_infinity=False),
)
@settings(max_examples=100)
def test_capacity_bottleneck_and_non_negative_shortage(
    pools: dict[str, int], demand: float, committed: float
) -> None:
    cap = compute_daily_capacity(
        pool_sizes=pools,
        shift_hours=14.0,
        utilisation_factor=0.7,
        throughput_acres_per_hour=1.5,
        avg_job_minutes=90.0,
        travel_overhead_minutes=30.0,
        committed_acres=committed,
    )
    assert cap.units == min(pools.values())
    assert pools[cap.bottleneck_pool] == cap.units  # type: ignore[index]
    shortages = detect_shortages(
        [
            (
                date(2026, 6, 21),
                "svc-1",
                "Seed Drill",
                demand,
                cap.remaining_capacity_acres,
                cap.bottleneck_pool,
            )
        ]
    )
    assert len(shortages) == 1
    assert shortages[0].shortage_acres >= 0.0


def test_planner_determinism_and_preposition_never_increases_travel() -> None:
    distances = {
        ("depot", "v_high"): 45.0,
        ("depot", "v_mid"): 20.0,
        ("v_mid", "v_high"): 15.0,
        ("v_high", "v_mid"): 15.0,
    }

    def travel(u: str, v: str, _mt: str) -> float:
        if u == v:
            return 0.0
        return distances.get((u, v), 50.0)

    targets = [
        VillageDemandTarget("v_high", "Depalpur", "tractor", 30.0, estimated_jobs=3),
        VillageDemandTarget("v_mid", "Betma", "tractor", 10.0, estimated_jobs=1),
    ]
    idle = [
        IdleMachineCandidate("m1", "TR-01", "tractor", "depot", "Dharti Yard"),
        IdleMachineCandidate("m2", "TR-02", "tractor", "v_mid", "Betma"),
    ]

    m_a = greedy_preposition_machines(
        demand_targets=targets,
        idle_machines=idle,
        travel_minutes_fn=travel,
        depot_village_id="depot",
    )
    m_b = greedy_preposition_machines(
        demand_targets=list(reversed(targets)),
        idle_machines=list(reversed(idle)),
        travel_minutes_fn=travel,
        depot_village_id="depot",
    )
    assert m_a == m_b
    for mv in m_a:
        # Moving to v_high once (one_way) <= baseline doing nothing (repeated trips / remote depot)
        assert mv.one_way_travel_minutes <= mv.baseline_travel_minutes
        assert mv.travel_saved_minutes > 0

    recs = generate_recommendations(
        moves=m_a,
        pre_service_machines=[{"code": "TR-03", "hours_remaining": 12.0}],
        in_service_machines=[{"code": "TR-08", "type": "tractor", "status": "in_service"}],
        operators_on_leave_or_bottleneck=[{"rationale": "1 operator on leave", "reason": "leave"}],
        shift_end_hour=18,
        travel_overhead_minutes=30.0,
        adjacent_clusters=[{"pair": "Depalpur <-> Gautampura", "minutes": 18.0}],
        low_spare_parts=[
            {"sku": "FIL-01", "name": "Oil Filter", "qty_on_hand": 1, "reorder_level": 3}
        ],
        expected_additional_acres=25.0,
        shortage_total_acres=12.0,
    )
    types = {r.type for r in recs}
    assert {
        "MOVE_MACHINE",
        "PRE_SEASON_SERVICE",
        "BRING_BACK_MACHINE",
        "OPERATOR_COVER",
        "EXTEND_SHIFT",
        "CLUSTER_VILLAGES",
        "SPARES_LOW",
        "FARMER_OUTREACH",
    }.issubset(types)


@given(
    rem_a=st.floats(min_value=0.0, max_value=200.0, allow_nan=False, allow_infinity=False),
    delta=st.floats(min_value=0.0, max_value=100.0, allow_nan=False, allow_infinity=False),
    daily_h=st.floats(min_value=0.5, max_value=14.0, allow_nan=False, allow_infinity=False),
)
@settings(max_examples=100)
def test_maintenance_projected_date_monotonic_and_mtbf_rules(
    rem_a: float, delta: float, daily_h: float
) -> None:
    d1 = projected_crossing_date(
        hours_remaining=rem_a, projected_daily_hours=daily_h, start_date=date(2026, 6, 15)
    )
    d2 = projected_crossing_date(
        hours_remaining=rem_a + delta, projected_daily_hours=daily_h, start_date=date(2026, 6, 15)
    )
    assert d1 is not None and d2 is not None
    assert d2 >= d1


def test_maintenance_mtbf_and_risk_thresholds() -> None:
    assert mtbf([]) is None
    assert mtbf([100.0, 150.0]) is None
    assert mtbf([100.0, 160.0, 220.0]) == pytest.approx(60.0)
    assert hours_to_service(
        engine_hours=240.0, last_service_at_hours=200.0, service_interval_hours=50.0
    ) == pytest.approx(10.0)

    r_high, _ = risk_level(
        hours_remaining=10.0,
        service_interval_hours=200.0,
        projected_crossing=date(2026, 6, 22),
        window_end=date(2026, 6, 25),
        breakdowns_90d=0,
    )
    assert r_high == "high"

    r_med, _ = risk_level(
        hours_remaining=40.0,
        service_interval_hours=200.0,
        projected_crossing=date(2026, 7, 10),
        window_end=date(2026, 6, 25),
        breakdowns_90d=0,
    )
    assert r_med == "medium"

    r_low, _ = risk_level(
        hours_remaining=120.0,
        service_interval_hours=200.0,
        projected_crossing=None,
        window_end=date(2026, 6, 25),
        breakdowns_90d=0,
    )
    assert r_low == "low"

    # Non-positive daily hours returns None crossing
    assert (
        projected_crossing_date(
            hours_remaining=10.0, projected_daily_hours=0.0, start_date=date(2026, 6, 15)
        )
        is None
    )


def test_simulation_generators_and_edge_cases() -> None:
    defn = {
        "daily_base_mm": [10, 20, 30],
        "village_multipliers": {"depalpur": 1.2, "mhow": 0.8},
        "noise_pct": 10,
        "seed": 7,
    }
    s1 = generate_scenario_series(
        definition=defn, village_keys=["depalpur", "mhow"], start_date=date(2026, 6, 15)
    )
    s2 = generate_scenario_series(
        definition=defn, village_keys=["depalpur", "mhow"], start_date=date(2026, 6, 15), seed=7
    )
    assert s1 == s2
    assert len(s1["depalpur"]) == 3
    assert s1["depalpur"][0][0] == date(2026, 6, 15)

    # Edge cases for rainfall & capacity & replay
    assert first_crossing_index([], 10.0) is None
    assert first_crossing_index([1.0, 2.0], 10.0) is None
    with pytest.raises(ValueError):
        rolling_sum([1.0, 2.0], 0)
    with pytest.raises(ValueError):
        validate_bad_profile()
    assert generate_forecast_series(
        true_future_daily=[10.0, 20.0], seed=5
    ) == generate_forecast_series(true_future_daily=[10.0, 20.0], seed=5)

    replay = generate_scenario_series(
        definition={
            "type": "historical_replay",
            "series_by_village": {"depalpur": [{"date": "2025-06-20", "mm": 18.4}]},
        },
        village_keys=["depalpur"],
        start_date=date(2025, 6, 20),
    )
    assert replay["depalpur"] == [(date(2025, 6, 20), 18.4)]


def validate_bad_profile() -> None:
    estimate_demand(
        field_areas=[10.0],
        served_acres=0.0,
        booked_acres=0.0,
        adoption_rate=1.5,
        daily_profile=[1.0],
        window_start=date(2026, 6, 20),
    )
