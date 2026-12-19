"""Pure-Python weighted graph (adjacency dict of dicts).

Zero FastAPI, SQLAlchemy, or database imports.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any


@dataclass(frozen=True)
class EdgeData:
    weight: float
    distance_km: float = 0.0
    road_type: str = "district_road"
    condition_factor: float = 1.0
    note: str | None = None


class WeightedGraph:
    """Undirected or directed weighted graph stored as an adjacency dict of dicts."""

    def __init__(self) -> None:
        self._adj: dict[Any, dict[Any, EdgeData]] = {}

    def add_node(self, node: Any) -> None:
        """Ensure ``node`` exists in the graph. Time: O(1)."""
        self._adj.setdefault(node, {})

    def add_edge(
        self,
        u: Any,
        v: Any,
        weight: float,
        *,
        distance_km: float = 0.0,
        road_type: str = "district_road",
        condition_factor: float = 1.0,
        note: str | None = None,
        undirected: bool = True,
    ) -> None:
        """Add an edge ``u -> v`` (and ``v -> u`` when undirected). Time: O(1).

        Raises ``ValueError`` if ``weight < 0`` (required for Dijkstra correctness).
        """
        if weight < 0.0:
            raise ValueError(f"Negative edge weight rejected for Dijkstra: {weight}")
        self.add_node(u)
        self.add_node(v)
        data = EdgeData(
            weight=float(weight),
            distance_km=float(distance_km),
            road_type=road_type,
            condition_factor=float(condition_factor),
            note=note,
        )
        self._adj[u][v] = data
        if undirected:
            self._adj[v][u] = data

    def nodes(self) -> list[Any]:
        """Return all graph nodes. Time: O(V)."""
        return list(self._adj.keys())

    def neighbours(self, node: Any) -> dict[Any, EdgeData]:
        """Return adjacency dict ``{neighbour: EdgeData}`` for ``node``. Time: O(1)."""
        return self._adj.get(node, {})

    def get_edge(self, u: Any, v: Any) -> EdgeData | None:
        """Return edge metadata for ``(u, v)`` if present, else ``None``. Time: O(1)."""
        return self._adj.get(u, {}).get(v)

    def connected_components(self) -> list[list[Any]]:
        """Return all connected components via iterative DFS. Time: O(V + E)."""
        visited: set[Any] = set()
        comps: list[list[Any]] = []
        for node in self._adj:
            if node in visited:
                continue
            stack = [node]
            comp: list[Any] = []
            visited.add(node)
            while stack:
                cur = stack.pop()
                comp.append(cur)
                for nbr in self._adj[cur]:
                    if nbr not in visited:
                        visited.add(nbr)
                        stack.append(nbr)
            comps.append(comp)
        return comps
