"""Time, distance and entry-load conventions.

The validator and the planners both call these functions. Neither side
trusts the other's arrival annotations.
"""

from __future__ import annotations

import math
from collections import defaultdict

from app.domain.models import (
    VEHICLE_MPS,
    WALK_MPS,
    Assignment,
    Network,
    ReplannableUnit,
    RoadEdge,
    Snapshot,
    TransportMode,
)


def haversine_m(lon1: float, lat1: float, lon2: float, lat2: float) -> float:
    radius = 6_371_000.0
    phi1, phi2 = math.radians(lat1), math.radians(lat2)
    dphi = math.radians(lat2 - lat1)
    dlmb = math.radians(lon2 - lon1)
    a = math.sin(dphi / 2) ** 2 + math.cos(phi1) * math.cos(phi2) * math.sin(dlmb / 2) ** 2
    return 2 * radius * math.asin(min(1.0, math.sqrt(a)))


class NetworkIndex:
    def __init__(self, network: Network):
        self.network = network
        self.nodes = {node.id: node for node in network.nodes}
        self.edges = {edge.id: edge for edge in network.edges}
        self.outgoing: dict[str, list[RoadEdge]] = defaultdict(list)
        for edge in network.edges:
            self.outgoing[edge.from_node].append(edge)

    def edge(self, edge_id: str) -> RoadEdge:
        return self.edges[edge_id]


def speed_mps(mode: TransportMode | str) -> float:
    if TransportMode(mode) == TransportMode.walk:
        return WALK_MPS
    return VEHICLE_MPS


def travel_seconds(edge: RoadEdge, mode: TransportMode | str) -> float:
    return edge.length_m / speed_mps(mode)


def travel_ticks(edge: RoadEdge, mode: TransportMode | str, tick_s: int, extra_s: float = 0.0) -> int:
    """Discrete link time. A link always takes at least one tick."""
    return max(1, int(round((travel_seconds(edge, mode) + extra_s) / tick_s)))


def entry_capacity(edge: RoadEdge, tick_s: int, factor: float = 1.0) -> int:
    per_tick = edge.capacity_per_min * (tick_s / 60.0) * factor
    if per_tick <= 0:
        return 0
    return max(0, int(math.floor(per_tick + 1e-9)))


def path_nodes(index: NetworkIndex, origin: str, edge_ids: list[str]) -> list[str]:
    nodes = [origin]
    for edge_id in edge_ids:
        edge = index.edges.get(edge_id)
        if edge is None or edge.from_node != nodes[-1]:
            raise ValueError(f"route breaks at {edge_id}")
        nodes.append(edge.to_node)
    return nodes


def route_travel_ticks(
    index: NetworkIndex, edge_ids: list[str], mode: TransportMode | str, tick_s: int
) -> int:
    return sum(travel_ticks(index.edge(edge_id), mode, tick_s) for edge_id in edge_ids)


def failure_domains(index: NetworkIndex, edge_ids: list[str]) -> list[str]:
    seen: list[str] = []
    for edge_id in edge_ids:
        domain = index.edge(edge_id).failure_domain
        if domain not in seen:
            seen.append(domain)
    return seen


def jaccard(left: list[str], right: list[str]) -> float:
    a, b = set(left), set(right)
    if not a and not b:
        return 0.0
    return len(a & b) / len(a | b)


def assignment_entries(
    index: NetworkIndex, assignment: Assignment, tick_s: int
) -> list[tuple[str, int]]:
    tick = assignment.departure_tick
    entries: list[tuple[str, int]] = []
    for edge_id in assignment.route_edge_ids:
        entries.append((edge_id, tick))
        tick += travel_ticks(index.edge(edge_id), assignment.mode, tick_s)
    return entries


def forecast_moving_entries(
    index: NetworkIndex,
    *,
    route: list[str],
    edge_index: int,
    remaining_ticks: int,
    mode: TransportMode | str,
    now_tick: int,
    count: int,
    snapshot: Snapshot,
    tick_s: int,
) -> list[tuple[str, int, int]]:
    """Future entries of a cohort already on the network. Current edge is excluded."""
    if edge_index >= len(route):
        return []
    tick = now_tick + remaining_ticks
    node = index.edge(route[edge_index]).to_node
    forecast: list[tuple[str, int, int]] = []
    for edge_id in route[edge_index + 1 :]:
        edge = index.edges.get(edge_id)
        if edge is None or edge.from_node != node or edge_id in snapshot.closed_edges:
            break
        forecast.append((edge_id, tick, count))
        tick += travel_ticks(edge, mode, tick_s)
        node = edge.to_node
    return forecast


def moving_shelter_reservation(
    index: NetworkIndex,
    *,
    route: list[str],
    edge_index: int,
    remaining_ticks: int,
    mode: TransportMode | str,
    now_tick: int,
    shelter_id: str | None,
    snapshot: Snapshot,
    tick_s: int,
    horizon_tick: int,
) -> int | None:
    """Tick at which a moving cohort arrives, if the rest of the route is open."""
    if not shelter_id:
        return None
    tick = now_tick + remaining_ticks
    if edge_index >= len(route) - 1:
        return tick if tick <= horizon_tick else None
    node = index.edge(route[edge_index]).to_node
    for edge_id in route[edge_index + 1 :]:
        edge = index.edges.get(edge_id)
        if edge is None or edge.from_node != node or edge_id in snapshot.closed_edges:
            return None
        tick += travel_ticks(edge, mode, tick_s)
        node = edge.to_node
    if tick <= horizon_tick and node == index.edge(route[-1]).to_node:
        return tick
    return None


def fixed_entry_load(
    moving: list[tuple[str, int, int]],
) -> dict[tuple[str, int], int]:
    load: dict[tuple[str, int], int] = defaultdict(int)
    for edge_id, tick, count in moving:
        load[(edge_id, tick)] += count
    return dict(load)


def edge_is_usable(
    edge: RoadEdge,
    mode: TransportMode | str,
    snapshot: Snapshot,
) -> bool:
    if edge.id in snapshot.closed_edges:
        return False
    return TransportMode(mode) in edge.modes


def unit_route_blocked(unit: ReplannableUnit, snapshot: Snapshot, uncertainty_threshold: float = 0.5) -> bool:
    if not unit.previous_route or not unit.previous_shelter:
        return True
    if unit.previous_shelter in snapshot.shelter_closed:
        return True
    for edge_id in unit.previous_route:
        if edge_id in snapshot.closed_edges:
            return True
        if snapshot.uncertainty.get(edge_id, 0.0) >= uncertainty_threshold:
            return True
        factor = snapshot.capacity_factors.get(edge_id, 1.0)
        if factor <= 0:
            return True
    return False
