import math
from decimal import Decimal
from uuid import uuid4

from app.algorithms import WeightedGraph, all_pairs
from app.modules.geo.graph import (
    BASE_SPEED_KMPH,
    DEFAULT_ROAD_TYPE_FACTORS,
    compute_edge_minutes,
)
from app.modules.geo.static_loader import load_static_geo
from app.modules.master.models import Village
from scripts.seed_geo import generate_knn_connected_roads


def test_static_geo_loader_and_knn_generator_connected_and_symmetric():
    geo = load_static_geo()
    assert len(geo.villages) == 7
    assert geo.depot.is_depot is True

    # Build Village ORM instances from the 8 static nodes and check legacy --generate kNN helper
    villages = [
        Village(
            id=uuid4(),
            name=n.name,
            district=n.district,
            lat=Decimal(f"{n.lat:.6f}"),
            lng=Decimal(f"{n.lng:.6f}"),
            bigha_to_acre=Decimal(f"{n.bigha_to_acre:.4f}"),
            is_depot=n.is_depot,
        )
        for n in geo.all_nodes
    ]
    roads, _cache = generate_knn_connected_roads(villages, k=4, source="haversine")
    assert len(roads) >= len(villages) - 1

    wg = WeightedGraph()
    for v in villages:
        wg.add_node(v.id)
    for a_id, b_id, dkm, rtype in roads:
        w = compute_edge_minutes(dkm, BASE_SPEED_KMPH, rtype, DEFAULT_ROAD_TYPE_FACTORS, 1.0)
        wg.add_edge(a_id, b_id, w, distance_km=dkm, road_type=rtype, undirected=True)

    assert len(wg.connected_components()) == 1
    matrix, _paths = all_pairs(wg)
    for u in villages:
        assert math.isclose(matrix[(u.id, u.id)], 0.0, abs_tol=1e-9)
        for v in villages:
            assert math.isclose(
                matrix[(u.id, v.id)], matrix[(v.id, u.id)], rel_tol=1e-9, abs_tol=1e-9
            )
