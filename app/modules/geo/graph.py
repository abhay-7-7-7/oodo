"""Pure-Python weighted graph, Dijkstra (heapq), and in-memory travel matrix cache.

No external graph library is used in application code.
"""

from __future__ import annotations

import heapq
import math
import threading
import time
from dataclasses import dataclass, field
from decimal import Decimal
from typing import Any
from uuid import UUID

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

BASE_SPEED_KMPH = 18.0
ROAD_TYPES = ("state_highway", "district_road", "village_road", "kachha")
DEFAULT_SPEED_PROFILES: dict[str, tuple[float, str]] = {
    "tractor": (18.0, "Standard tractor road speed"),
    "combine_harvester": (12.0, "Heavy combine harvester road speed"),
    "rotavator": (18.0, "Carried by tractor"),
    "seed_drill": (18.0, "Carried by tractor"),
    "straw_reaper": (18.0, "Carried by tractor"),
    "service_vehicle": (35.0, "Mechanic utility/service vehicle"),
}
DEFAULT_ROAD_TYPE_FACTORS: dict[str, float] = {
    "kachha": 1.5,
    "village_road": 1.2,
    "district_road": 1.0,
    "state_highway": 0.8,
}
DEFAULT_RAIN_MULTIPLIER = 1.0


def canonical_pair(a: UUID, b: UUID) -> tuple[UUID, UUID]:
    """Return undirected village pair in canonical ascending order."""
    return (a, b) if a < b else (b, a)


def haversine_km(lat1: float, lng1: float, lat2: float, lng2: float) -> float:
    """Great-circle distance between two lat/lng points in kilometres."""
    r = 6371.0
    p1 = math.radians(lat1)
    p2 = math.radians(lat2)
    dp = math.radians(lat2 - lat1)
    dl = math.radians(lng2 - lng1)
    a = math.sin(dp / 2.0) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2.0) ** 2
    return 2.0 * r * math.atan2(math.sqrt(a), math.sqrt(max(0.0, 1.0 - a)))


def compute_edge_minutes(
    distance_km: float,
    speed_kmph: float,
    road_type: str,
    road_type_factors: dict[str, float],
    rain_multiplier: float,
) -> float:
    """Compute edge travel time in minutes."""
    if distance_km <= 0.0:
        return 0.0
    factor = float(road_type_factors.get(road_type, 1.0))
    speed = max(0.1, float(speed_kmph))
    return (distance_km / speed) * 60.0 * factor * float(rain_multiplier)


@dataclass(frozen=True)
class GraphEdge:
    to: Any
    weight: float
    distance_km: float = 0.0
    road_type: str = "district_road"


class WeightedGraph:
    """Adjacency-list weighted graph with pure-Python Dijkstra via heapq."""

    def __init__(self) -> None:
        self.adj: dict[Any, list[GraphEdge]] = {}

    def add_node(self, node: Any) -> None:
        self.adj.setdefault(node, [])

    def add_edge(
        self,
        u: Any,
        v: Any,
        weight: float,
        *,
        distance_km: float = 0.0,
        road_type: str = "district_road",
        undirected: bool = True,
    ) -> None:
        if weight < 0:
            raise ValueError("Dijkstra requires non-negative edge weights")
        self.add_node(u)
        self.add_node(v)
        self.adj[u].append(
            GraphEdge(to=v, weight=weight, distance_km=distance_km, road_type=road_type)
        )
        if undirected:
            self.adj[v].append(
                GraphEdge(to=u, weight=weight, distance_km=distance_km, road_type=road_type)
            )

    def nodes(self) -> list[Any]:
        return list(self.adj.keys())

    def dijkstra(self, source: Any) -> tuple[dict[Any, float], dict[Any, Any]]:
        """Run Dijkstra from source. Returns (distances, predecessors)."""
        if source not in self.adj:
            return {}, {}
        dist: dict[Any, float] = {source: 0.0}
        prev: dict[Any, Any] = {}
        heap: list[tuple[float, Any]] = [(0.0, source)]

        while heap:
            d, u = heapq.heappop(heap)
            if d > dist.get(u, math.inf):
                continue
            for edge in self.adj[u]:
                nd = d + edge.weight
                if nd < dist.get(edge.to, math.inf):
                    dist[edge.to] = nd
                    prev[edge.to] = u
                    heapq.heappush(heap, (nd, edge.to))
        return dist, prev

    def shortest_path(self, source: Any, target: Any) -> tuple[float, list[Any]] | None:
        if source not in self.adj or target not in self.adj:
            return None
        if source == target:
            return 0.0, [source]
        dist, prev = self.dijkstra(source)
        if target not in dist:
            return None
        path: list[Any] = []
        cur: Any = target
        while cur != source:
            path.append(cur)
            cur = prev[cur]
        path.append(source)
        path.reverse()
        return dist[target], path

    def all_pairs(self) -> dict[tuple[Any, Any], tuple[float, list[Any]]]:
        """Compute all-pairs shortest paths by running Dijkstra from every node."""
        results: dict[tuple[Any, Any], tuple[float, list[Any]]] = {}
        for src in self.adj:
            dist, prev = self.dijkstra(src)
            for dst, d in dist.items():
                if dst == src:
                    results[(src, dst)] = (0.0, [src])
                    continue
                path: list[Any] = []
                cur: Any = dst
                while cur != src:
                    path.append(cur)
                    cur = prev[cur]
                path.append(src)
                path.reverse()
                results[(src, dst)] = (d, path)
        return results

    def connected_components(self) -> list[list[Any]]:
        """Return connected components of the graph."""
        visited: set[Any] = set()
        comps: list[list[Any]] = []
        for node in self.adj:
            if node in visited:
                continue
            stack = [node]
            comp: list[Any] = []
            visited.add(node)
            while stack:
                cur = stack.pop()
                comp.append(cur)
                for edge in self.adj[cur]:
                    if edge.to not in visited:
                        visited.add(edge.to)
                        stack.append(edge.to)
            comps.append(comp)
        return comps


@dataclass
class NodeMeta:
    id: UUID
    name: str
    lat: float
    lng: float
    is_depot: bool = False


@dataclass
class EdgeMeta:
    distance_km: float
    road_type: str
    base_minutes: float


@dataclass
class MatrixEntry:
    distance_km: float
    base_minutes: float
    path: list[UUID]


@dataclass
class TravelMatrixSnapshot:
    version: int = 0
    depot_id: UUID | None = None
    nodes: dict[UUID, NodeMeta] = field(default_factory=dict)
    edges: dict[tuple[UUID, UUID], EdgeMeta] = field(default_factory=dict)
    entries: dict[tuple[UUID, UUID], MatrixEntry] = field(default_factory=dict)
    speeds: dict[str, float] = field(
        default_factory=lambda: {k: v[0] for k, v in DEFAULT_SPEED_PROFILES.items()}
    )
    road_type_factors: dict[str, float] = field(
        default_factory=lambda: dict(DEFAULT_ROAD_TYPE_FACTORS)
    )
    rain_multiplier: float = DEFAULT_RAIN_MULTIPLIER
    loaded: bool = False

    def speed_for(self, machine_type: str | None) -> float:
        if not machine_type:
            return BASE_SPEED_KMPH
        return float(self.speeds.get(machine_type, BASE_SPEED_KMPH))

    def minutes_between(
        self,
        from_id: UUID,
        to_id: UUID,
        machine_type: str | None = None,
    ) -> float | None:
        if from_id == to_id:
            return 0.0
        entry = self.entries.get((from_id, to_id))
        if entry is None:
            return None
        speed = self.speed_for(machine_type)
        return entry.base_minutes * (BASE_SPEED_KMPH / max(0.1, speed))

    def route_between(
        self,
        from_id: UUID,
        to_id: UUID,
        machine_type: str | None = None,
    ) -> tuple[float, float, list[UUID]] | None:
        if from_id == to_id:
            return 0.0, 0.0, [from_id]
        entry = self.entries.get((from_id, to_id))
        if entry is None:
            return None
        speed = self.speed_for(machine_type)
        mins = entry.base_minutes * (BASE_SPEED_KMPH / max(0.1, speed))
        return entry.distance_km, mins, list(entry.path)


class TravelMatrixCache:
    """Thread-safe in-memory travel matrix cache backed by Postgres travel_times."""

    def __init__(self) -> None:
        self._lock = threading.RLock()
        self._snapshot = TravelMatrixSnapshot()
        self._version_counter = 0

    def invalidate(self) -> None:
        with self._lock:
            self._snapshot = TravelMatrixSnapshot(version=self._version_counter, loaded=False)

    def get_snapshot(self, db: Session | None = None) -> TravelMatrixSnapshot:
        with self._lock:
            if self._snapshot.loaded:
                return self._snapshot
        if db is None:
            return self._snapshot
        return self.load_or_rebuild(db)

    def _load_config(self, db: Session) -> tuple[dict[str, float], dict[str, float], float]:
        from app.modules.geo.models import GeoSetting, SpeedProfile

        speeds = {k: v[0] for k, v in DEFAULT_SPEED_PROFILES.items()}
        for row in db.scalars(select(SpeedProfile)).all():
            speeds[row.machine_type] = float(row.speed_kmph)

        factors = dict(DEFAULT_ROAD_TYPE_FACTORS)
        rain = DEFAULT_RAIN_MULTIPLIER
        for setting in db.scalars(select(GeoSetting)).all():
            if setting.key == "road_type_factors" and isinstance(setting.value, dict):
                for k, v in setting.value.items():
                    factors[str(k)] = float(v)
            elif setting.key == "rain_multiplier":
                if isinstance(setting.value, dict) and "multiplier" in setting.value:
                    rain = float(setting.value["multiplier"])
                else:
                    rain = float(setting.value)
        return speeds, factors, rain

    def _build_nodes_and_edges(
        self,
        db: Session,
        factors: dict[str, float],
        rain: float,
    ) -> tuple[dict[UUID, NodeMeta], dict[tuple[UUID, UUID], EdgeMeta], UUID | None, WeightedGraph]:
        from app.modules.geo.models import Depot, VillageRoad
        from app.modules.master.models import Village

        graph = WeightedGraph()
        nodes: dict[UUID, NodeMeta] = {}
        edges: dict[tuple[UUID, UUID], EdgeMeta] = {}

        villages = list(db.scalars(select(Village).order_by(Village.name.asc())).all())
        for v in villages:
            nodes[v.id] = NodeMeta(
                id=v.id,
                name=v.name,
                lat=float(v.lat),
                lng=float(v.lng),
                is_depot=False,
            )
            graph.add_node(v.id)

        roads = list(db.scalars(select(VillageRoad).where(VillageRoad.is_active.is_(True))).all())
        for r in roads:
            if r.village_a_id not in nodes or r.village_b_id not in nodes:
                continue
            dkm = float(r.distance_km)
            mins = compute_edge_minutes(dkm, BASE_SPEED_KMPH, r.road_type, factors, rain)
            graph.add_edge(
                r.village_a_id,
                r.village_b_id,
                mins,
                distance_km=dkm,
                road_type=r.road_type,
                undirected=True,
            )
            meta = EdgeMeta(distance_km=dkm, road_type=r.road_type, base_minutes=mins)
            edges[(r.village_a_id, r.village_b_id)] = meta
            edges[(r.village_b_id, r.village_a_id)] = meta

        # Add depots as first-class graph nodes connected to linked village or 4 nearest villages
        depots = list(db.scalars(select(Depot).order_by(Depot.created_at.asc())).all())
        primary_depot_id: UUID | None = depots[0].id if depots else None
        for depot in depots:
            nodes[depot.id] = NodeMeta(
                id=depot.id,
                name=depot.name,
                lat=float(depot.lat),
                lng=float(depot.lng),
                is_depot=True,
            )
            graph.add_node(depot.id)
            if depot.village_id and depot.village_id in nodes:
                vmeta = nodes[depot.village_id]
                raw = haversine_km(float(depot.lat), float(depot.lng), vmeta.lat, vmeta.lng)
                dkm = 0.0 if raw < 0.05 else round(raw * 1.3, 3)
                mins = compute_edge_minutes(dkm, BASE_SPEED_KMPH, "district_road", factors, rain)
                graph.add_edge(
                    depot.id,
                    depot.village_id,
                    mins,
                    distance_km=dkm,
                    road_type="district_road",
                    undirected=True,
                )
                meta = EdgeMeta(distance_km=dkm, road_type="district_road", base_minutes=mins)
                edges[(depot.id, depot.village_id)] = meta
                edges[(depot.village_id, depot.id)] = meta
            elif villages:
                dists = sorted(
                    (
                        (
                            haversine_km(
                                float(depot.lat), float(depot.lng), float(v.lat), float(v.lng)
                            ),
                            v.id,
                        )
                        for v in villages
                    ),
                    key=lambda item: item[0],
                )
                for raw, vid in dists[: min(4, len(dists))]:
                    dkm = round(max(0.1, raw * 1.3), 3)
                    mins = compute_edge_minutes(
                        dkm, BASE_SPEED_KMPH, "district_road", factors, rain
                    )
                    graph.add_edge(
                        depot.id,
                        vid,
                        mins,
                        distance_km=dkm,
                        road_type="district_road",
                        undirected=True,
                    )
                    meta = EdgeMeta(distance_km=dkm, road_type="district_road", base_minutes=mins)
                    edges[(depot.id, vid)] = meta
                    edges[(vid, depot.id)] = meta

        return nodes, edges, primary_depot_id, graph

    def load_or_rebuild(self, db: Session) -> TravelMatrixSnapshot:
        from app.modules.geo.models import TravelTime

        speeds, factors, rain = self._load_config(db)
        rows = list(db.scalars(select(TravelTime)).all())
        if not rows:
            snap, _ms = self.rebuild(db, commit=True)
            return snap

        nodes, edges, depot_id, _graph = self._build_nodes_and_edges(db, factors, rain)
        version = max(r.version for r in rows)
        entries: dict[tuple[UUID, UUID], MatrixEntry] = {}
        for r in rows:
            entries[(r.from_village_id, r.to_village_id)] = MatrixEntry(
                distance_km=float(r.distance_km),
                base_minutes=float(r.base_minutes),
                path=[UUID(p) for p in (r.path or [])],
            )
        snap = TravelMatrixSnapshot(
            version=version,
            depot_id=depot_id,
            nodes=nodes,
            edges=edges,
            entries=entries,
            speeds=speeds,
            road_type_factors=factors,
            rain_multiplier=rain,
            loaded=True,
        )
        with self._lock:
            self._version_counter = max(self._version_counter, version)
            self._snapshot = snap
        return snap

    def rebuild(self, db: Session, *, commit: bool = True) -> tuple[TravelMatrixSnapshot, float]:
        from app.modules.geo.models import TravelTime

        started = time.perf_counter()
        speeds, factors, rain = self._load_config(db)
        nodes, edges, depot_id, graph = self._build_nodes_and_edges(db, factors, rain)

        # Determine next monotonic version
        db_max = db.scalar(select(TravelTime.version).order_by(TravelTime.version.desc()).limit(1))
        with self._lock:
            next_version = max(self._version_counter, int(db_max or 0)) + 1

        all_paths = graph.all_pairs()
        entries: dict[tuple[UUID, UUID], MatrixEntry] = {}
        db_rows: list[TravelTime] = []

        for (src, dst), (mins, path) in all_paths.items():
            total_km = 0.0
            for i in range(len(path) - 1):
                em = edges.get((path[i], path[i + 1]))
                if em is not None:
                    total_km += em.distance_km
            total_km = round(total_km, 3)
            rounded_mins = round(mins, 2)
            entries[(src, dst)] = MatrixEntry(
                distance_km=total_km,
                base_minutes=rounded_mins,
                path=list(path),
            )
            db_rows.append(
                TravelTime(
                    from_village_id=src,
                    to_village_id=dst,
                    distance_km=Decimal(f"{total_km:.3f}"),
                    base_minutes=Decimal(f"{rounded_mins:.2f}"),
                    path=[str(p) for p in path],
                    version=next_version,
                )
            )

        db.execute(delete(TravelTime))
        if db_rows:
            db.add_all(db_rows)
        db.flush()
        if commit:
            db.commit()

        snap = TravelMatrixSnapshot(
            version=next_version,
            depot_id=depot_id,
            nodes=nodes,
            edges=edges,
            entries=entries,
            speeds=speeds,
            road_type_factors=factors,
            rain_multiplier=rain,
            loaded=True,
        )
        with self._lock:
            self._version_counter = next_version
            self._snapshot = snap

        elapsed_ms = round((time.perf_counter() - started) * 1000.0, 2)
        return snap, elapsed_ms


_matrix_cache = TravelMatrixCache()


def get_matrix_cache() -> TravelMatrixCache:
    return _matrix_cache
