import math
import random
from datetime import UTC, datetime, timedelta

import networkx as nx
import pytest
from app.algorithms import (
    Stop,
    WeightedGraph,
    dijkstra,
    earliest_feasible_start,
    find_neighbors,
    insertion_feasible,
    shortest_path,
    validate_day_plan,
)
from app.modules.geo.static_loader import build_static_weighted_graph, load_static_geo
from hypothesis import given, settings
from hypothesis import strategies as st


def _floyd_warshall(nodes, adj_weights):
    dist = {(u, v): (0.0 if u == v else math.inf) for u in nodes for v in nodes}
    for (u, v), w in adj_weights.items():
        if w < dist[(u, v)]:
            dist[(u, v)] = w
    for k in nodes:
        for i in nodes:
            for j in nodes:
                nd = dist[(i, k)] + dist[(k, j)]
                if nd < dist[(i, j)]:
                    dist[(i, j)] = nd
    return dist


def test_dijkstra_matches_networkx_200_random_graphs():
    rng = random.Random(202612)
    for _ in range(200):
        n = rng.randint(2, 25)
        p = rng.uniform(0.08, 0.45)
        wg = WeightedGraph()
        ng = nx.Graph()
        for i in range(n):
            wg.add_node(i)
            ng.add_node(i)
        for u in range(n):
            for v in range(u + 1, n):
                if rng.random() < p:
                    w = round(rng.uniform(0.1, 50.0), 3)
                    wg.add_edge(u, v, w, undirected=True)
                    ng.add_edge(u, v, weight=w)

        src = rng.randrange(n)
        dist, _prev = dijkstra(wg, src)
        nx_dist = nx.single_source_dijkstra_path_length(ng, src, weight="weight")
        for node in range(n):
            if node in nx_dist:
                assert math.isclose(dist[node], nx_dist[node], rel_tol=1e-9, abs_tol=1e-9)
            else:
                assert math.isinf(dist[node])

        tgt = rng.randrange(n)
        sp = shortest_path(wg, src, tgt)
        if tgt in nx_dist:
            assert sp is not None
            cost, path = sp
            assert path[0] == src and path[-1] == tgt
            assert math.isclose(cost, nx_dist[tgt], rel_tol=1e-9, abs_tol=1e-9)
        else:
            assert sp is None


def test_dijkstra_edge_cases_and_equal_cost_determinism():
    g = WeightedGraph()
    g.add_node("only")
    assert shortest_path(g, "only", "only") == (0.0, ["only"])
    assert shortest_path(g, "only", "missing") is None

    # Disconnected
    g.add_edge("a", "b", 5.0)
    assert shortest_path(g, "only", "a") is None
    assert math.isinf(dijkstra(g, "only")[0]["a"])

    # Negative weight rejected
    with pytest.raises(ValueError, match="Negative"):
        g.add_edge("a", "c", -1.0)

    # Equal-cost diamond path deterministic
    d_graph = WeightedGraph()
    d_graph.add_edge("s", "m1", 5.0)
    d_graph.add_edge("m1", "t", 5.0)
    d_graph.add_edge("s", "m2", 5.0)
    d_graph.add_edge("m2", "t", 5.0)
    c1, p1 = shortest_path(d_graph, "s", "t")
    c2, p2 = shortest_path(d_graph, "s", "t")
    assert c1 == c2 == 10.0
    assert p1 == p2 == ["s", "m1", "t"]


def test_static_geo_validation_floyd_warshall_and_betma_mhow_avoids_kachha():
    data = load_static_geo()
    assert data.depot.is_depot is True
    assert len(data.villages) == 7
    expected_names = {"Sanwer", "Hatod", "Gautampura", "Depalpur", "Betma", "Rau", "Mhow"}
    assert {v.name for v in data.villages} == expected_names
    assert len(data.roads) == 11

    g, matrix, paths = build_static_weighted_graph(data, speed_kmph=18.0, rain_multiplier=1.0)
    nodes = [n.code for n in data.all_nodes]
    assert len(nodes) == 8

    # Brute-force Floyd-Warshall comparison
    edge_map = {}
    for r in data.roads:
        w = g.get_edge(r.from_code, r.to_code).weight
        edge_map[(r.from_code, r.to_code)] = w
        edge_map[(r.to_code, r.from_code)] = w
    fw = _floyd_warshall(nodes, edge_map)
    for u in nodes:
        for v in nodes:
            assert math.isclose(matrix[(u, v)], fw[(u, v)], rel_tol=1e-9, abs_tol=1e-9)
            assert math.isclose(matrix[(u, v)], matrix[(v, u)], rel_tol=1e-9, abs_tol=1e-9)

    # Betma -> Mhow avoids direct kachha edge and routes via depot & rau
    direct_kachha_mins = g.get_edge("betma", "mhow").weight
    chosen_mins = matrix[("betma", "mhow")]
    chosen_path = paths[("betma", "mhow")]
    assert chosen_path == ["betma", "depot", "rau", "mhow"], chosen_path
    assert chosen_mins < direct_kachha_mins

    # Verify demo times: Rau -> Mhow (~37 min @ 18 km/h)
    rau_mhow = matrix[("rau", "mhow")]
    print(
        f"\nBetma->Mhow chosen={chosen_mins:.2f}m ({chosen_path}) vs kachha={direct_kachha_mins:.2f}m"
    )
    print(f"Rau->Mhow={rau_mhow:.2f}m, Max pair={max(matrix.values()):.2f}m")


# --- Hypothesis property tests for feasibility.py ---
def _brute_force_neighbors(stops: list[Stop], cand_start: datetime):
    prev_s = None
    next_s = None
    for s in stops:
        if s.start <= cand_start:
            prev_s = s
        elif next_s is None:
            next_s = s
    return prev_s, next_s


@settings(max_examples=100, deadline=None)
@given(
    gaps=st.lists(st.integers(min_value=0, max_value=120), min_size=0, max_size=8),
    cand_offset=st.integers(min_value=0, max_value=900),
    cand_dur=st.integers(min_value=15, max_value=120),
)
def test_insertion_feasible_matches_bruteforce_and_bisect(gaps, cand_offset, cand_dur):
    base = datetime(2026, 12, 22, 6, 0, tzinfo=UTC)
    stops: list[Stop] = []
    cur = base + timedelta(minutes=30)
    for idx, gap in enumerate(gaps):
        cur = cur + timedelta(minutes=gap)
        dur = 45
        stops.append(
            Stop(
                village_id=idx % 4,
                start=cur,
                end=cur + timedelta(minutes=dur),
                booking_id=f"s{idx}",
            )
        )
        cur = cur + timedelta(minutes=dur)

    def travel(a, b):
        return 0.0 if a == b else 20.0

    cand = Stop(
        village_id=2,
        start=base + timedelta(minutes=cand_offset),
        end=base + timedelta(minutes=cand_offset + cand_dur),
        booking_id="cand",
    )
    # Binary search neighbor lookup matches linear scan
    assert find_neighbors(stops, cand.start) == _brute_force_neighbors(stops, cand.start)

    res = insertion_feasible(stops, cand, travel)
    # Brute-force validation on all stops with candidate inserted
    brute_violations = validate_day_plan([*stops, cand], travel)
    # If existing plan had no violations, insertion_feasible matches brute_violations == []
    if not validate_day_plan(stops, travel):
        assert res.feasible == (len(brute_violations) == 0)


@settings(max_examples=60, deadline=None)
@given(
    stop_count=st.integers(min_value=0, max_value=4),
    not_before_offset=st.integers(min_value=0, max_value=300),
    dur_mins=st.sampled_from([30, 60, 90]),
)
def test_earliest_feasible_start_is_true_minimum(stop_count, not_before_offset, dur_mins):
    shift_start = datetime(2026, 12, 22, 0, 30, tzinfo=UTC)
    shift_end = shift_start + timedelta(hours=14)
    stops: list[Stop] = []
    cur = shift_start + timedelta(hours=1)
    for idx in range(stop_count):
        stops.append(
            Stop(
                village_id=idx % 3, start=cur, end=cur + timedelta(minutes=60), booking_id=f"s{idx}"
            )
        )
        cur = cur + timedelta(minutes=120)

    def travel(a, b):
        return 0.0 if a == b else 25.0

    not_before = shift_start + timedelta(minutes=not_before_offset)
    dur = timedelta(minutes=dur_mins)
    got = earliest_feasible_start(
        stops, dur, 2, travel, not_before, shift_end, depot_id=99, shift_start=shift_start
    )

    # Brute-force scan every 5-min boundary from round_up(not_before)
    rem = int(not_before.timestamp()) % 300
    probe = not_before if rem == 0 else not_before + timedelta(seconds=300 - rem)
    probe = probe.replace(second=0, microsecond=0)
    expected = None
    while probe + dur <= shift_end:
        if insertion_feasible(
            stops,
            Stop(village_id=2, start=probe, end=probe + dur),
            travel,
            depot_id=99,
            shift_start=shift_start,
        ).feasible:
            expected = probe
            break
        probe += timedelta(minutes=5)

    assert got == expected
