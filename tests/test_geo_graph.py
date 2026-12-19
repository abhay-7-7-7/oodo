import math
import random
from decimal import Decimal
from uuid import uuid4

import networkx as nx
import pytest
from app.modules.geo.graph import (
    BASE_SPEED_KMPH,
    DEFAULT_ROAD_TYPE_FACTORS,
    WeightedGraph,
    compute_edge_minutes,
)
from app.modules.master.models import Village
from scripts.seed import INDORE_VILLAGES
from scripts.seed_geo import generate_knn_connected_roads


def test_dijkstra_matches_networkx_on_200_random_graphs():
    rng = random.Random(2026)
    for _trial in range(200):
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
        my_dist, _prev = wg.dijkstra(src)
        nx_dist = nx.single_source_dijkstra_path_length(ng, src, weight="weight")

        assert set(my_dist.keys()) == set(nx_dist.keys())
        for node, expected in nx_dist.items():
            assert math.isclose(my_dist[node], expected, rel_tol=1e-9, abs_tol=1e-9)

        # Verify shortest path reconstruction validity and total cost
        target = rng.randrange(n)
        res = wg.shortest_path(src, target)
        if target in nx_dist:
            assert res is not None
            cost, path = res
            assert path[0] == src and path[-1] == target
            assert math.isclose(cost, nx_dist[target], rel_tol=1e-9, abs_tol=1e-9)
            recomputed = sum(ng[path[i]][path[i + 1]]["weight"] for i in range(len(path) - 1))
            assert math.isclose(recomputed, cost, rel_tol=1e-9, abs_tol=1e-9)
        else:
            assert res is None


def test_dijkstra_edge_cases():
    # Single node
    g1 = WeightedGraph()
    g1.add_node("only")
    assert g1.shortest_path("only", "only") == (0.0, ["only"])
    assert g1.shortest_path("only", "missing") is None

    # Disconnected components
    g2 = WeightedGraph()
    g2.add_edge("a", "b", 5.0)
    g2.add_edge("c", "d", 3.0)
    assert g2.shortest_path("a", "c") is None
    assert len(g2.connected_components()) == 2

    # Zero-weight edges
    g3 = WeightedGraph()
    g3.add_edge("a", "b", 0.0)
    g3.add_edge("b", "c", 0.0)
    g3.add_edge("a", "c", 10.0)
    cost, path = g3.shortest_path("a", "c")
    assert cost == 0.0
    assert path == ["a", "b", "c"]

    # Negative weights rejected
    with pytest.raises(ValueError, match="non-negative"):
        g3.add_edge("x", "y", -1.0)


def test_seeded_knn_graph_connected_and_symmetric():
    villages = [
        Village(
            id=uuid4(),
            name=name,
            district=district,
            lat=Decimal(lat),
            lng=Decimal(lng),
            bigha_to_acre=Decimal(factor),
        )
        for name, district, lat, lng, factor in INDORE_VILLAGES
    ]
    roads, _cache = generate_knn_connected_roads(villages, k=4, source="haversine")
    assert len(roads) >= len(villages) - 1

    wg = WeightedGraph()
    for v in villages:
        wg.add_node(v.id)
    for a_id, b_id, dkm, rtype in roads:
        w = compute_edge_minutes(dkm, BASE_SPEED_KMPH, rtype, DEFAULT_ROAD_TYPE_FACTORS, 1.0)
        wg.add_edge(a_id, b_id, w, distance_km=dkm, road_type=rtype, undirected=True)

    # Connected
    assert len(wg.connected_components()) == 1

    # All-pairs symmetric within tolerance
    ap = wg.all_pairs()
    assert len(ap) == len(villages) * len(villages)
    for u in villages:
        assert math.isclose(ap[(u.id, u.id)][0], 0.0, abs_tol=1e-9)
        for v in villages:
            duv = ap[(u.id, v.id)][0]
            dvu = ap[(v.id, u.id)][0]
            assert math.isclose(duv, dvu, rel_tol=1e-9, abs_tol=1e-9)
