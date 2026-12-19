"""Idempotent deterministic geo seeder for Dharti Agri Rentals.

Usage:
    python -m scripts.seed_geo                 # haversine * 1.3 winding factor
    python -m scripts.seed_geo --source osrm   # optional OSRM with local cache & fallback
"""

from __future__ import annotations

import argparse
import hashlib
import json
import logging
from decimal import Decimal
from pathlib import Path
from uuid import UUID

import app.models  # noqa: F401
from app.core.database import SessionLocal
from app.modules.geo.graph import (
    DEFAULT_RAIN_MULTIPLIER,
    DEFAULT_ROAD_TYPE_FACTORS,
    DEFAULT_SPEED_PROFILES,
    WeightedGraph,
    canonical_pair,
    get_matrix_cache,
    haversine_km,
)
from app.modules.geo.models import Depot, GeoSetting, SpeedProfile, VillageRoad
from app.modules.master.models import Village
from sqlalchemy import select
from sqlalchemy.orm import Session

logger = logging.getLogger("dharti.seed_geo")

INDORE_DEPOT_NAME = "Dharti Main Yard (Indore)"
INDORE_DEPOT_LAT = Decimal("22.719600")
INDORE_DEPOT_LNG = Decimal("75.857700")
OSRM_CACHE_PATH = Path("data/osrm_cache.json")
WINDING_FACTOR = 1.3
KNN_K = 4


def _deterministic_road_type(a: Village, b: Village, distance_km: float) -> str:
    """Assign road type deterministically from distance and pair hash."""
    if distance_km >= 22.0:
        return "state_highway"
    key = f"{min(a.name, b.name)}|{max(a.name, b.name)}".encode()
    bucket = int(hashlib.sha256(key).hexdigest()[:8], 16) % 10
    if bucket <= 1:
        return "state_highway"
    if bucket <= 5:
        return "district_road"
    if bucket <= 8:
        return "village_road"
    return "kachha"


def _load_osrm_cache() -> dict[str, float]:
    if OSRM_CACHE_PATH.exists():
        try:
            data = json.loads(OSRM_CACHE_PATH.read_text(encoding="utf-8"))
            if isinstance(data, dict):
                return {str(k): float(v) for k, v in data.items()}
        except Exception:
            return {}
    return {}


def _save_osrm_cache(cache: dict[str, float]) -> None:
    OSRM_CACHE_PATH.parent.mkdir(parents=True, exist_ok=True)
    OSRM_CACHE_PATH.write_text(json.dumps(cache, indent=2, sort_keys=True), encoding="utf-8")


def _fetch_osrm_distance_km(a: Village, b: Village, cache: dict[str, float]) -> float | None:
    import urllib.request

    cache_key = f"{min(a.name, b.name)}|{max(a.name, b.name)}"
    if cache_key in cache:
        return cache[cache_key]
    url = (
        "https://router.project-osrm.org/route/v1/driving/"
        f"{a.lng},{a.lat};{b.lng},{b.lat}?overview=false"
    )
    try:
        with urllib.request.urlopen(url, timeout=5) as resp:
            payload = json.loads(resp.read().decode("utf-8"))
        if payload.get("code") == "Ok" and payload.get("routes"):
            dist_km = round(float(payload["routes"][0]["distance"]) / 1000.0, 3)
            if dist_km > 0:
                cache[cache_key] = dist_km
                return dist_km
    except Exception as exc:
        logger.warning("OSRM lookup failed for %s (%s); falling back to haversine", cache_key, exc)
    return None


def _compute_distance_km(
    a: Village,
    b: Village,
    source: str,
    osrm_cache: dict[str, float],
) -> float:
    if source == "osrm":
        osrm_dist = _fetch_osrm_distance_km(a, b, osrm_cache)
        if osrm_dist is not None:
            return osrm_dist
    raw = haversine_km(float(a.lat), float(a.lng), float(b.lat), float(b.lng))
    return round(max(0.5, raw * WINDING_FACTOR), 3)


def generate_knn_connected_roads(
    villages: list[Village],
    *,
    k: int = KNN_K,
    source: str = "haversine",
) -> tuple[list[tuple[UUID, UUID, float, str]], dict[str, float]]:
    """Build undirected kNN roads and add shortest bridging edges until connected."""
    by_id = {v.id: v for v in villages}
    osrm_cache = _load_osrm_cache() if source == "osrm" else {}
    pairs: dict[tuple[UUID, UUID], tuple[float, str]] = {}

    if len(villages) <= 1:
        return [], osrm_cache

    graph = WeightedGraph()
    for v in villages:
        graph.add_node(v.id)

    for v in villages:
        neighbors = sorted(
            (
                (haversine_km(float(v.lat), float(v.lng), float(o.lat), float(o.lng)), o)
                for o in villages
                if o.id != v.id
            ),
            key=lambda item: (item[0], item[1].name),
        )
        for _raw, nbr in neighbors[: min(k, len(neighbors))]:
            a_id, b_id = canonical_pair(v.id, nbr.id)
            if (a_id, b_id) in pairs:
                continue
            va, vb = by_id[a_id], by_id[b_id]
            dkm = _compute_distance_km(va, vb, source, osrm_cache)
            rtype = _deterministic_road_type(va, vb, dkm)
            pairs[(a_id, b_id)] = (dkm, rtype)
            graph.add_edge(a_id, b_id, dkm, distance_km=dkm, road_type=rtype, undirected=True)

    # Guarantee graph connectivity using shortest bridging edges between components
    while True:
        comps = graph.connected_components()
        if len(comps) <= 1:
            break
        best: tuple[float, UUID, UUID] | None = None
        comp0 = comps[0]
        others = [n for c in comps[1:] for n in c]
        for u in comp0:
            vu = by_id[u]
            for v in others:
                vv = by_id[v]
                d = haversine_km(float(vu.lat), float(vu.lng), float(vv.lat), float(vv.lng))
                if best is None or d < best[0]:
                    best = (d, u, v)
        if best is None:
            break
        _d, u, v = best
        a_id, b_id = canonical_pair(u, v)
        va, vb = by_id[a_id], by_id[b_id]
        dkm = _compute_distance_km(va, vb, source, osrm_cache)
        rtype = _deterministic_road_type(va, vb, dkm)
        pairs[(a_id, b_id)] = (dkm, rtype)
        graph.add_edge(a_id, b_id, dkm, distance_km=dkm, road_type=rtype, undirected=True)

    edges = [(a_id, b_id, dkm, rtype) for (a_id, b_id), (dkm, rtype) in sorted(pairs.items())]
    return edges, osrm_cache


def seed_geo(db: Session, *, source: str = "haversine", rebuild: bool = True) -> dict[str, int]:
    # 1. Depot near Indore
    depot = db.scalar(select(Depot).where(Depot.name == INDORE_DEPOT_NAME))
    if depot is None:
        depot = Depot(
            name=INDORE_DEPOT_NAME,
            village_id=None,
            lat=INDORE_DEPOT_LAT,
            lng=INDORE_DEPOT_LNG,
        )
        db.add(depot)

    # 2. Speed profiles
    for mtype, (speed, notes) in DEFAULT_SPEED_PROFILES.items():
        if db.get(SpeedProfile, mtype) is None:
            db.add(
                SpeedProfile(
                    machine_type=mtype,
                    speed_kmph=Decimal(f"{speed:.2f}"),
                    notes=notes,
                )
            )

    # 3. Geo settings
    if db.get(GeoSetting, "rain_multiplier") is None:
        db.add(GeoSetting(key="rain_multiplier", value=DEFAULT_RAIN_MULTIPLIER))
    if db.get(GeoSetting, "road_type_factors") is None:
        db.add(GeoSetting(key="road_type_factors", value=DEFAULT_ROAD_TYPE_FACTORS))

    db.flush()

    # 4. Village roads (k=4 kNN + connectivity bridge edges)
    villages = list(db.scalars(select(Village).order_by(Village.name.asc())).all())
    existing_pairs = {
        canonical_pair(r.village_a_id, r.village_b_id)
        for r in db.scalars(select(VillageRoad)).all()
    }
    roads_to_add, osrm_cache = generate_knn_connected_roads(villages, k=KNN_K, source=source)
    if source == "osrm" and osrm_cache:
        _save_osrm_cache(osrm_cache)

    added_roads = 0
    for a_id, b_id, dkm, rtype in roads_to_add:
        if (a_id, b_id) in existing_pairs:
            continue
        db.add(
            VillageRoad(
                village_a_id=a_id,
                village_b_id=b_id,
                distance_km=Decimal(f"{dkm:.3f}"),
                road_type=rtype,
                is_active=True,
            )
        )
        added_roads += 1

    db.flush()
    version = 0
    if rebuild:
        snap, _ms = get_matrix_cache().rebuild(db, commit=False)
        version = snap.version
    db.commit()
    return {
        "villages": len(villages),
        "roads_added": added_roads,
        "total_roads": len(existing_pairs) + added_roads,
        "matrix_version": version,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="Seed GeoRoute depot, roads, and travel matrix")
    parser.add_argument(
        "--source",
        choices=["haversine", "osrm"],
        default="haversine",
        help="Distance source (default: haversine * 1.3)",
    )
    args = parser.parse_args()
    with SessionLocal() as db:
        result = seed_geo(db, source=args.source, rebuild=True)
    print(f"Geo seed complete (source={args.source}): {result}")


if __name__ == "__main__":
    main()
