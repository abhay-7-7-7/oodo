"""Loader and strict validator for the static 7-village + depot geography JSON."""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from app.algorithms.dijkstra import all_pairs
from app.algorithms.graph import WeightedGraph

DEFAULT_STATIC_GEO_PATH = Path("data/geo_static.json")
KNOWN_ROAD_TYPES = ("state_highway", "district_road", "village_road", "kachha")
INDORE_BBOX = (22.4, 23.1, 75.4, 76.0)  # south, north, west, east


@dataclass(frozen=True)
class StaticNode:
    code: str
    name: str
    name_hi: str
    district: str
    lat: float
    lng: float
    bigha_to_acre: float
    is_depot: bool = False
    demo_farmers: int = 0
    season_pct: int = 0


@dataclass(frozen=True)
class StaticRoad:
    from_code: str
    to_code: str
    distance_km: float
    road_type: str
    condition_factor: float = 1.0
    note: str | None = None


@dataclass(frozen=True)
class StaticGeoData:
    depot: StaticNode
    villages: list[StaticNode]
    roads: list[StaticRoad]
    winding_factor: float
    bbox: dict[str, float]
    default_zoom: int
    disclaimer: str

    @property
    def all_nodes(self) -> list[StaticNode]:
        return [self.depot, *self.villages]

    @property
    def nodes_by_code(self) -> dict[str, StaticNode]:
        return {n.code: n for n in self.all_nodes}


def _check_bbox(lat: float, lng: float, label: str, bbox: dict[str, float]) -> None:
    if not (bbox["south"] <= lat <= bbox["north"] and bbox["west"] <= lng <= bbox["east"]):
        raise ValueError(
            f"Node '{label}' ({lat}, {lng}) is outside Indore bbox "
            f"[{bbox['south']}..{bbox['north']} N, {bbox['west']}..{bbox['east']} E]"
        )


def load_static_geo(path: Path = DEFAULT_STATIC_GEO_PATH) -> StaticGeoData:
    """Load and strictly validate ``data/geo_static.json``. Fails loudly on invalid data."""
    from app.modules.geo.graph import (
        BASE_SPEED_KMPH,
        DEFAULT_RAIN_MULTIPLIER,
        DEFAULT_ROAD_TYPE_FACTORS,
        compute_edge_minutes,
        haversine_km,
    )

    raw: dict[str, Any] = json.loads(path.read_text(encoding="utf-8"))
    meta = raw.get("meta", {})
    winding = float(meta.get("winding_factor", 1.3))
    bbox = {
        "south": float(meta.get("bbox", {}).get("south", INDORE_BBOX[0])),
        "north": float(meta.get("bbox", {}).get("north", INDORE_BBOX[1])),
        "west": float(meta.get("bbox", {}).get("west", INDORE_BBOX[2])),
        "east": float(meta.get("bbox", {}).get("east", INDORE_BBOX[3])),
    }
    default_zoom = int(meta.get("default_zoom", 10))
    disclaimer = str(meta.get("disclaimer", ""))

    d = raw["depot"]
    depot = StaticNode(
        code=str(d["code"]),
        name=str(d["name"]),
        name_hi=str(d.get("name_hi", d["name"])),
        district=str(d.get("district", "Indore")),
        lat=float(d["lat"]),
        lng=float(d["lng"]),
        bigha_to_acre=float(d.get("bigha_to_acre", 0.4)),
        is_depot=True,
    )
    _check_bbox(depot.lat, depot.lng, depot.name, bbox)

    villages: list[StaticNode] = []
    seen_codes: set[str] = {depot.code}
    for v in raw["villages"]:
        code = str(v["code"])
        if code in seen_codes:
            raise ValueError(f"Duplicate node code '{code}' in {path}")
        seen_codes.add(code)
        node = StaticNode(
            code=code,
            name=str(v["name"]),
            name_hi=str(v.get("name_hi", v["name"])),
            district=str(v.get("district", "Indore")),
            lat=float(v["lat"]),
            lng=float(v["lng"]),
            bigha_to_acre=float(v["bigha_to_acre"]),
            is_depot=False,
            demo_farmers=int(v.get("demo_farmers", 0)),
            season_pct=int(v.get("season_pct", 0)),
        )
        _check_bbox(node.lat, node.lng, node.name, bbox)
        villages.append(node)

    by_code = {depot.code: depot, **{v.code: v for v in villages}}
    roads: list[StaticRoad] = []
    seen_pairs: set[tuple[str, str]] = set()
    g = WeightedGraph()
    for code in by_code:
        g.add_node(code)

    for r in raw["roads"]:
        fc = str(r["from"])
        tc = str(r["to"])
        if fc == tc:
            raise ValueError(f"Self edge rejected: {fc} -> {tc}")
        if fc not in by_code or tc not in by_code:
            raise ValueError(f"Road references unknown node: {fc} - {tc}")
        pair = (fc, tc) if fc < tc else (tc, fc)
        if pair in seen_pairs:
            raise ValueError(f"Duplicate undirected road rejected: {pair}")
        seen_pairs.add(pair)
        rtype = str(r["road_type"])
        if rtype not in KNOWN_ROAD_TYPES:
            raise ValueError(f"Unknown road_type '{rtype}' on edge {fc}-{tc}")
        cond = float(r.get("condition_factor", 1.0))
        if cond < 1.0:
            raise ValueError(f"condition_factor must be >= 1.0 on edge {fc}-{tc}, got {cond}")
        a, b = by_code[fc], by_code[tc]
        dist_km = round(haversine_km(a.lat, a.lng, b.lat, b.lng) * winding, 3)
        note = r.get("note")
        roads.append(
            StaticRoad(
                from_code=fc,
                to_code=tc,
                distance_km=dist_km,
                road_type=rtype,
                condition_factor=cond,
                note=str(note) if note is not None else None,
            )
        )
        w = compute_edge_minutes(
            dist_km,
            BASE_SPEED_KMPH,
            rtype,
            DEFAULT_ROAD_TYPE_FACTORS,
            DEFAULT_RAIN_MULTIPLIER,
            condition_factor=cond,
        )
        g.add_edge(
            fc, tc, w, distance_km=dist_km, road_type=rtype, condition_factor=cond, note=note
        )

    comps = g.connected_components()
    if len(comps) != 1:
        raise ValueError(f"Static geo graph is disconnected ({len(comps)} components)")

    return StaticGeoData(
        depot=depot,
        villages=villages,
        roads=roads,
        winding_factor=winding,
        bbox=bbox,
        default_zoom=default_zoom,
        disclaimer=disclaimer,
    )


def build_static_weighted_graph(
    data: StaticGeoData,
    *,
    speed_kmph: float = 18.0,
    rain_multiplier: float = 1.0,
) -> tuple[WeightedGraph, dict[tuple[str, str], float], dict[tuple[str, str], list[str]]]:
    """Convenience builder returning the WeightedGraph, all-pairs minutes, and path table."""
    from app.modules.geo.graph import DEFAULT_ROAD_TYPE_FACTORS, compute_edge_minutes

    g = WeightedGraph()
    for n in data.all_nodes:
        g.add_node(n.code)
    for r in data.roads:
        w = compute_edge_minutes(
            r.distance_km,
            speed_kmph,
            r.road_type,
            DEFAULT_ROAD_TYPE_FACTORS,
            rain_multiplier,
            condition_factor=r.condition_factor,
        )
        g.add_edge(
            r.from_code,
            r.to_code,
            w,
            distance_km=r.distance_km,
            road_type=r.road_type,
            condition_factor=r.condition_factor,
            note=r.note,
            undirected=True,
        )
    matrix, paths = all_pairs(g)
    return g, matrix, paths
