import heapq
import math
import random
import time
from datetime import UTC, datetime, timedelta

import pytest
from app.algorithms import (
    BookingInputs,
    FairQueueParams,
    FairQueueWeights,
    IndexedMaxHeap,
    OverrideInfo,
    PriorityKey,
    clamp,
    explain_entry,
    jain_index,
    normalise_distance,
    normalise_fairness,
    normalise_group,
    normalise_urgency,
    normalise_waiting,
    percentile,
    rank_queue,
    score_booking,
    validate_weights,
)
from hypothesis import given, settings
from hypothesis import strategies as st


def _assert_heap_invariant(heap: IndexedMaxHeap) -> None:
    n = len(heap._heap)
    assert len(heap._index) == n
    for i in range(n):
        key_i, id_i = heap._heap[i]
        assert heap._index[id_i] == i
        if i > 0:
            parent_key, _ = heap._heap[(i - 1) // 2]
            assert parent_key >= key_i


# --- IndexedMaxHeap property tests ---
@settings(max_examples=100, deadline=None)
@given(
    ops=st.lists(
        st.one_of(
            st.tuples(
                st.just("push"),
                st.integers(min_value=0, max_value=40).map(lambda x: f"id-{x}"),
                st.floats(min_value=-100.0, max_value=100.0, allow_nan=False, allow_infinity=False),
                st.floats(min_value=0.0, max_value=1e6, allow_nan=False, allow_infinity=False),
            ),
            st.tuples(
                st.just("update"),
                st.integers(min_value=0, max_value=40).map(lambda x: f"id-{x}"),
                st.floats(min_value=-100.0, max_value=100.0, allow_nan=False, allow_infinity=False),
                st.floats(min_value=0.0, max_value=1e6, allow_nan=False, allow_infinity=False),
            ),
            st.tuples(
                st.just("remove"),
                st.integers(min_value=0, max_value=40).map(lambda x: f"id-{x}"),
            ),
            st.tuples(st.just("pop")),
        ),
        min_size=1,
        max_size=80,
    )
)
def test_indexed_max_heap_matches_oracle(ops):
    heap = IndexedMaxHeap()
    oracle: dict[str, PriorityKey] = {}

    for op in ops:
        kind = op[0]
        if kind == "push":
            _, iid, score, ts = op
            key = PriorityKey.make(score, ts, iid)
            heap.push(iid, key)
            oracle[iid] = key
        elif kind == "update":
            _, iid, score, ts = op
            key = PriorityKey.make(score, ts, iid)
            if iid in oracle:
                heap.update_key(iid, key)
                oracle[iid] = key
            else:
                with pytest.raises(KeyError):
                    heap.update_key(iid, key)
        elif kind == "remove":
            _, iid = op
            if iid in oracle:
                removed = heap.remove(iid)
                assert removed == oracle.pop(iid)
            else:
                with pytest.raises(KeyError):
                    heap.remove(iid)
        elif kind == "pop":
            if oracle:
                expected_id, expected_key = max(oracle.items(), key=lambda kv: kv[1])
                got_id, got_key = heap.pop()
                assert got_id == expected_id
                assert got_key == expected_key
                del oracle[expected_id]
            else:
                with pytest.raises(IndexError):
                    heap.pop()

        assert len(heap) == len(oracle)
        assert bool(heap) == bool(oracle)
        _assert_heap_invariant(heap)
        if oracle:
            peek_id, peek_key = heap.peek()
            exp_id, exp_key = max(oracle.items(), key=lambda kv: kv[1])
            assert peek_id == exp_id and peek_key == exp_key
            assert heap.contains(peek_id)

    # Check top_k does NOT mutate heap
    before_len = len(heap)
    before_ids = list(heap._heap)
    k = min(5, before_len)
    tk = heap.top_k(k)
    assert len(heap) == before_len
    assert heap._heap == before_ids
    expected_sorted = sorted(oracle.items(), key=lambda kv: kv[1], reverse=True)
    assert tk == expected_sorted[:k]

    # Drain heap and compare full order against heapq oracle (negated/reversed)
    drained = []
    while heap:
        drained.append(heap.pop())
    assert drained == expected_sorted
    # Check using heapq as independent reference on scores
    score_oracle = [
        -x for x in heapq.nsmallest(len(expected_sorted), [-k.score for _, k in expected_sorted])
    ]
    assert [k.score for _, k in drained] == score_oracle


def test_heapify_from_equals_repeated_push_and_edge_cases():
    items = [
        (f"item-{i}", PriorityKey.make((i * 17) % 10, float(i * 3), f"item-{i}")) for i in range(50)
    ]
    # Add duplicate id to test overwrite behavior
    items.append(("item-5", PriorityKey.make(99.0, 1.0, "item-5")))

    h_push = IndexedMaxHeap()
    for iid, key in items:
        h_push.push(iid, key)

    h_floyd = IndexedMaxHeap()
    h_floyd.heapify_from(items)
    _assert_heap_invariant(h_floyd)

    assert h_floyd.top_k(0) == []
    assert [h_floyd.pop() for _ in range(len(h_floyd))] == [
        h_push.pop() for _ in range(len(h_push))
    ]

    empty = IndexedMaxHeap()
    assert empty.top_k(5) == []
    assert not empty.contains("missing")
    with pytest.raises(IndexError):
        empty.peek()


# --- Scoring property tests ---
@settings(max_examples=120, deadline=None)
@given(
    wait_hours=st.floats(min_value=0.0, max_value=300.0, allow_nan=False, allow_infinity=False),
    deadline_offset_hours=st.one_of(
        st.none(),
        st.floats(min_value=-48.0, max_value=500.0, allow_nan=False, allow_infinity=False),
    ),
    est_minutes=st.integers(min_value=15, max_value=600),
    served_jobs=st.integers(min_value=0, max_value=50),
    has_group=st.booleans(),
    group_count=st.integers(min_value=0, max_value=50),
    travel_minutes=st.one_of(
        st.none(),
        st.floats(min_value=0.0, max_value=300.0, allow_nan=False, allow_infinity=False),
    ),
)
def test_scoring_bounds_in_unit_interval(
    wait_hours,
    deadline_offset_hours,
    est_minutes,
    served_jobs,
    has_group,
    group_count,
    travel_minutes,
):
    now = datetime(2026, 12, 19, 12, 0, tzinfo=UTC)
    created = now - timedelta(hours=wait_hours)
    deadline = (
        now + timedelta(hours=deadline_offset_hours) if deadline_offset_hours is not None else None
    )
    params = FairQueueParams()
    weights = FairQueueWeights()
    inp = BookingInputs(
        booking_id="b-1",
        created_at=created,
        est_duration_minutes=est_minutes,
        deadline=deadline,
        served_jobs_this_season=served_jobs,
        has_group=has_group,
        pending_group_count=group_count,
        nearest_travel_minutes=travel_minutes,
    )
    total, breakdown, _flags, _wh, _lh = score_booking(inp, params, weights, now)
    assert 0.0 <= total <= 1.0
    for fd in breakdown.values():
        assert 0.0 <= fd.normalised <= 1.0
        assert 0.0 <= fd.contribution <= 1.0


def test_weights_validation_and_monotonicity_properties():
    validate_weights(FairQueueWeights())
    with pytest.raises(ValueError, match="sum to 1"):
        validate_weights(FairQueueWeights(U=0.5, W=0.5, F=0.5, G=0.0, D=0.0))
    with pytest.raises(ValueError, match="non-negative"):
        validate_weights(FairQueueWeights(U=-0.1, W=0.4, F=0.3, G=0.2, D=0.2))

    now = datetime(2026, 12, 19, 12, 0, tzinfo=UTC)

    # U non-decreasing as deadline nears; no deadline => U=0; laxity<=0 => U=1 & at_risk
    assert normalise_urgency(None, now, 60, 168.0) == (None, 0.0, False)
    _, u_far, r_far = normalise_urgency(now + timedelta(days=10), now, 60, 168.0)
    _, u_mid, r_mid = normalise_urgency(now + timedelta(days=3), now, 60, 168.0)
    _, u_past, r_past = normalise_urgency(now + timedelta(minutes=30), now, 60, 168.0)
    assert u_far <= u_mid <= u_past == 1.0
    assert not r_far and not r_mid and r_past

    # W non-decreasing with waiting
    _, w1 = normalise_waiting(now - timedelta(hours=1), now, 72.0)
    _, w2 = normalise_waiting(now - timedelta(hours=36), now, 72.0)
    _, w3 = normalise_waiting(now - timedelta(hours=200), now, 72.0)
    assert w1 <= w2 <= w3 == 1.0

    # F strictly decreasing in served_jobs
    assert normalise_fairness(0)[1] == 1.0
    assert normalise_fairness(1)[1] == 0.5
    assert normalise_fairness(3)[1] == 0.25
    assert normalise_fairness(0)[1] > normalise_fairness(1)[1] > normalise_fairness(3)[1]

    # G zero below G_min_size
    assert normalise_group(True, 4, 5, 20)[1] == 0.0
    assert normalise_group(False, 20, 5, 20)[1] == 0.0
    assert normalise_group(True, 10, 5, 20)[1] == 0.5
    assert normalise_group(True, 50, 5, 20)[1] == 1.0

    # D neutral 0.5 when fixed provider active
    assert normalise_distance(10.0, 90.0, fixed_provider=True)[1] == 0.5
    assert normalise_distance(None, 90.0, fixed_provider=False)[1] == 0.5
    assert normalise_distance(0.0, 90.0, fixed_provider=False)[1] == 1.0
    assert normalise_distance(120.0, 90.0, fixed_provider=False)[1] == 0.0

    # Zero-range parameter edge cases & clamp
    assert clamp(-5.0) == 0.0 and clamp(5.0) == 1.0 and clamp(0.4) == 0.4
    assert normalise_urgency(now + timedelta(hours=5), now, 60, 0.0)[1] == 1.0
    assert normalise_waiting(now - timedelta(hours=5), now, 0.0)[1] == 1.0
    assert normalise_group(True, 5, 5, 0)[1] == 1.0
    assert normalise_distance(10.0, 0.0)[1] == 0.0


def test_determinism_starvation_guard_and_overrides_never_change_scores():
    now = datetime(2026, 12, 19, 12, 0, tzinfo=UTC)
    params = FairQueueParams()
    weights = FairQueueWeights()

    e_high = BookingInputs(
        "b-2", now - timedelta(hours=5), 60, now + timedelta(hours=6), 0, True, 10, 0.0
    )
    e_low = BookingInputs("b-1", now - timedelta(hours=2), 60, None, 5, False, 0, 80.0)
    e_starved = BookingInputs("b-3", now - timedelta(hours=100), 60, None, 5, False, 0, 80.0)
    e_tie_a = BookingInputs("tie-a", now - timedelta(hours=10), 60, None, 1, False, 0, 45.0)
    e_tie_b = BookingInputs("tie-b", now - timedelta(hours=10), 60, None, 1, False, 0, 45.0)

    # Without overrides: starved first, then high, ties broken deterministically (tie-a before tie-b)
    r1 = rank_queue([e_low, e_tie_b, e_high, e_tie_a, e_starved], params, weights, now)
    r2 = rank_queue([e_tie_a, e_starved, e_low, e_high, e_tie_b], params, weights, now)
    assert [x.booking_id for x in r1] == [x.booking_id for x in r2]
    assert r1[0].booking_id == "b-3"
    assert r1[0].flags["starvation_guard"] is True
    assert r1[1].booking_id == "b-2"
    pos_a = next(i for i, x in enumerate(r1) if x.booking_id == "tie-a")
    pos_b = next(i for i, x in enumerate(r1) if x.booking_id == "tie-b")
    assert pos_a < pos_b

    base_scores = {x.booking_id: x.score for x in r1}

    # Pin e_low to top and demote e_high -> scores stay identical!
    overrides = {
        "b-1": OverrideInfo(
            "o1", "pin_top", "Urgent sarpanch call", "owner", now - timedelta(minutes=5)
        ),
        "b-2": OverrideInfo(
            "o2", "demote", "Farmer requested later", "owner", now - timedelta(minutes=3)
        ),
        "tie-a": OverrideInfo(
            "o3",
            "pin_top",
            "Expired override",
            "owner",
            now - timedelta(hours=2),
            expires_at=now - timedelta(hours=1),
        ),
    }
    r_ov = rank_queue([e_low, e_tie_b, e_high, e_tie_a, e_starved], params, weights, now, overrides)
    assert r_ov[0].booking_id == "b-1"
    assert r_ov[0].flags["override"] == "pin_top"
    assert r_ov[-1].booking_id == "b-2"
    assert r_ov[-1].flags["override"] == "demote"
    for entry in r_ov:
        assert math.isclose(entry.score, base_scores[entry.booking_id], abs_tol=1e-12)

    en, hi = explain_entry(
        rank=1,
        wait_hours=100,
        laxity_hours=24,
        urgency_norm=0.8,
        served_jobs=0,
        at_risk=False,
        starvation_guard=True,
        override=overrides["b-1"],
    )
    assert "Rank 1:" in en and "रैंक 1:" in hi


def test_fairness_metrics():
    assert jain_index([]) == 1.0
    assert jain_index([0.0, 0.0, 0.0]) == 1.0
    assert math.isclose(jain_index([10.0, 10.0, 10.0]), 1.0, abs_tol=1e-9)
    assert math.isclose(jain_index([10.0, 0.0]), 0.5, abs_tol=1e-9)
    assert percentile([], 95) == 0.0
    assert percentile([42.0], 95) == 42.0
    assert math.isclose(percentile([0, 10, 20, 30, 40], 50), 20.0, abs_tol=1e-9)
    assert percentile([0, 10, 20, 30, 40], 0) == 0.0
    assert percentile([0, 10, 20, 30, 40], 100) == 40.0


def test_complexity_1k_5k_20k_and_5k_under_1s():
    rng = random.Random(7)
    now = datetime(2026, 12, 19, 12, 0, tzinfo=UTC)
    params = FairQueueParams()
    weights = FairQueueWeights()
    timings = {}

    for n in (1000, 5000, 20000):
        entries = [
            BookingInputs(
                booking_id=f"b-{i:06d}",
                created_at=now - timedelta(hours=rng.uniform(0, 90)),
                est_duration_minutes=rng.choice([60, 90, 120, 180]),
                deadline=now + timedelta(hours=rng.uniform(-5, 200)),
                served_jobs_this_season=rng.randint(0, 5),
                has_group=(i % 3 == 0),
                pending_group_count=rng.randint(1, 25),
                nearest_travel_minutes=rng.uniform(0, 90),
            )
            for i in range(n)
        ]
        t0 = time.perf_counter()
        ranked = rank_queue(entries, params, weights, now)
        # Also test heapify_from + top_k(50)
        h = IndexedMaxHeap()
        h.heapify_from(
            [
                (r.booking_id, PriorityKey.make(r.score, r.created_at.timestamp(), r.booking_id))
                for r in ranked
            ]
        )
        top50 = h.top_k(50)
        elapsed = time.perf_counter() - t0
        timings[n] = elapsed
        assert len(top50) == 50

    print(
        f"\nFairQueue complexity timings: "
        f"1k={timings[1000]:.4f}s, 5k={timings[5000]:.4f}s, 20k={timings[20000]:.4f}s"
    )
    assert timings[5000] < 1.0
    # Roughly n log n growth (20k should not be grossly worse than linear*log; allow generous CI slack)
    assert timings[20000] < max(timings[1000] * 60.0, 2.0)
