"""From-scratch Dijkstra shortest paths using heapq with lazy deletion.

Zero FastAPI, SQLAlchemy, or database imports.
"""

from __future__ import annotations

import heapq
import math
from typing import Any

from app.algorithms.graph import WeightedGraph


def dijkstra(
    graph: WeightedGraph,
    source: Any,
    *,
    target: Any | None = None,
) -> tuple[dict[Any, float], dict[Any, Any]]:
    """Run Dijkstra from ``source`` using a binary min-heap (``heapq``) with lazy deletion.

    Complexity:
      - Time:  O((V + E) log V) per source.
      - Space: O(V).

    Unreachable nodes have distance ``math.inf``.
    Equal-cost ties break deterministically by stringified node ID.
    """
    nodes = graph.nodes()
    dist: dict[Any, float] = {n: math.inf for n in nodes}
    prev: dict[Any, Any] = {}
    if source not in dist:
        return dist, prev

    dist[source] = 0.0
    heap: list[tuple[float, str, Any]] = [(0.0, str(source), source)]

    while heap:
        d, _key, u = heapq.heappop(heap)
        if d > dist[u]:
            continue  # lazy deletion of stale entry
        if target is not None and u == target:
            break  # early exit when target is settled
        for v, edge in graph.neighbours(u).items():
            nd = d + edge.weight
            if nd < dist[v] or (nd == dist[v] and v in prev and str(u) < str(prev[v])):
                dist[v] = nd
                prev[v] = u
                heapq.heappush(heap, (nd, str(v), v))
    return dist, prev


def _reconstruct_path(prev: dict[Any, Any], source: Any, target: Any) -> list[Any]:
    path: list[Any] = []
    cur: Any = target
    while cur != source:
        path.append(cur)
        cur = prev[cur]
    path.append(source)
    path.reverse()
    return path


def shortest_path(
    graph: WeightedGraph,
    source: Any,
    target: Any,
) -> tuple[float, list[Any]] | None:
    """Return ``(cost, path)`` between ``source`` and ``target`` with early exit.

    Complexity: O((V + E) log V) time, O(V) space.
    Returns ``None`` if either node is missing or unreachable.
    """
    node_set = set(graph.nodes())
    if source not in node_set or target not in node_set:
        return None
    if source == target:
        return 0.0, [source]
    dist, prev = dijkstra(graph, source, target=target)
    if math.isinf(dist[target]):
        return None
    return dist[target], _reconstruct_path(prev, source, target)


def all_pairs(
    graph: WeightedGraph,
) -> tuple[dict[tuple[Any, Any], float], dict[tuple[Any, Any], list[Any]]]:
    """Compute all-pairs shortest-path minutes matrix and path table via Dijkstra.

    Complexity:
      - Time:  O(V * (V + E) log V).
      - Space: O(V^2).

    Unreachable pairs have cost ``math.inf`` and are omitted from ``paths``.
    """
    nodes = graph.nodes()
    matrix: dict[tuple[Any, Any], float] = {}
    paths: dict[tuple[Any, Any], list[Any]] = {}
    for src in nodes:
        dist, prev = dijkstra(graph, src)
        for dst in nodes:
            d = dist[dst]
            matrix[(src, dst)] = d
            if dst == src:
                paths[(src, dst)] = [src]
            elif not math.isinf(d):
                paths[(src, dst)] = _reconstruct_path(prev, src, dst)
    return matrix, paths
