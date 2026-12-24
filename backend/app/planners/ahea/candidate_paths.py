"""K loopless routes on the directed graph. Costs come from the risk model."""

from __future__ import annotations

import heapq

from app.domain.models import TransportMode
from app.domain.traversal import NetworkIndex


def shortest_edges(
    index: NetworkIndex,
    source: str,
    target: str,
    cost_of,
) -> tuple[str, ...] | None:
    if source == target:
        return tuple()
    heap: list[tuple[float, str]] = [(0.0, source)]
    best: dict[str, float] = {source: 0.0}
    previous: dict[str, tuple[str, str]] = {}
    visited: set[str] = set()
    while heap:
        cost, node = heapq.heappop(heap)
        if node in visited:
            continue
        visited.add(node)
        if node == target:
            edges: list[str] = []
            cursor = node
            while cursor != source:
                parent, edge_id = previous[cursor]
                edges.append(edge_id)
                cursor = parent
            edges.reverse()
            return tuple(edges)
        for edge in index.outgoing.get(node, []):
            step = cost_of(edge)
            if step is None:
                continue
            nxt = edge.to_node
            if nxt in visited:
                continue
            nxt_cost = cost + step
            if nxt_cost + 1e-9 < best.get(nxt, 1e18):
                best[nxt] = nxt_cost
                previous[nxt] = (node, edge.id)
                heapq.heappush(heap, (nxt_cost, nxt))
    return None


def k_shortest(
    index: NetworkIndex,
    source: str,
    target: str,
    k: int,
    cost_of,
) -> list[tuple[str, ...]]:
    if k < 1:
        return []
    first = shortest_edges(index, source, target, cost_of)
    if first is None:
        return []
    accepted: list[tuple[str, ...]] = [first]
    for _ in range(1, k):
        pool: list[tuple[str, ...]] = []
        previous = accepted[-1]
        spur_at = list(range(len(previous)))
        if len(previous) > 48:
            stride = max(1, len(previous) // 16)
            spur_at = sorted(set(list(range(0, len(previous), stride)) + [len(previous) - 1]))
        for i in spur_at:
            # i is the number of root edges. An empty first path has no spur.
            if len(previous) == 0:
                break
            root = previous[:i]
            root_nodes = _nodes(index, source, root)
            banned: set[str] = set()
            for known in accepted:
                if known[:i] == root and len(known) > i:
                    banned.add(known[i])

            def spur_cost(edge, banned=banned, root_nodes=root_nodes):
                if edge.id in banned or edge.to_node in set(root_nodes[:-1]):
                    return None
                return cost_of(edge)

            spur_from = root_nodes[-1]
            spur = shortest_edges(index, spur_from, target, spur_cost)
            if spur is None:
                continue
            candidate = root + spur
            if candidate not in accepted and candidate not in pool and _loopless(index, source, candidate):
                pool.append(candidate)
        if not pool:
            break
        pool.sort(key=lambda path: _path_cost(index, path, cost_of))
        accepted.append(pool[0])
    return accepted


def _nodes(index: NetworkIndex, source: str, edges: tuple[str, ...]) -> list[str]:
    nodes = [source]
    for edge_id in edges:
        nodes.append(index.edge(edge_id).to_node)
    return nodes


def _loopless(index: NetworkIndex, source: str, edges: tuple[str, ...]) -> bool:
    nodes = _nodes(index, source, edges)
    return len(nodes) == len(set(nodes))


def _path_cost(index: NetworkIndex, edges: tuple[str, ...], cost_of) -> float:
    total = 0.0
    for edge_id in edges:
        step = cost_of(index.edge(edge_id))
        if step is None:
            return 1e18
        total += step
    return total


def modes_of(mode: TransportMode | str) -> TransportMode:
    return TransportMode(mode)
