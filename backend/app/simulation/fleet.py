"""Synthetic police, fire and ambulance units. Separate from evacuee cohorts."""

from __future__ import annotations

from dataclasses import dataclass, field

from app.domain.models import Network, RescueUnitSpec, RescueUnitState, TransportMode
from app.domain.traversal import NetworkIndex, travel_ticks
from app.planners.ahea.candidate_paths import shortest_edges


@dataclass
class FleetUnit:
    spec: RescueUnitSpec
    node: str
    phase: str = "idle"
    held_by_instructor: bool = False
    route: list[str] = field(default_factory=list)
    route_index: int = 0
    edge_id: str | None = None
    remaining_ticks: int = 0
    cordon_edge_ids: list[str] = field(default_factory=list)


def seed_city_units(network: Network) -> list[RescueUnitSpec]:
    by_name = {node.name: node.id for node in network.nodes}
    chairs = by_name.get("Cair") or by_name.get("Chair")
    karpos = by_name.get("Karpos")
    hospital = next((node.id for node in network.nodes if node.kind == "shelter"), None)
    if hospital is None and network.nodes:
        hospital = network.nodes[len(network.nodes) // 2].id
    rows: list[RescueUnitSpec] = []
    if chairs:
        rows.append(
            RescueUnitSpec(
                id="syn-police-1",
                kind="police",
                label_en="Police P1 (synthetic)",
                label_mk="Полиција П1 (синтетичка)",
                base_node=chairs,
            )
        )
        rows.append(
            RescueUnitSpec(
                id="syn-police-2",
                kind="police",
                label_en="Police P2 (synthetic)",
                label_mk="Полиција П2 (синтетичка)",
                base_node=chairs,
            )
        )
    if karpos:
        rows.append(
            RescueUnitSpec(
                id="syn-fire-1",
                kind="fire",
                label_en="Fire F1 (synthetic)",
                label_mk="Противпожарна Ф1 (синтетичка)",
                base_node=karpos,
            )
        )
        rows.append(
            RescueUnitSpec(
                id="syn-fire-2",
                kind="fire",
                label_en="Fire F2 (synthetic)",
                label_mk="Противпожарна Ф2 (синтетичка)",
                base_node=karpos,
            )
        )
    if hospital:
        rows.append(
            RescueUnitSpec(
                id="syn-amb-1",
                kind="ambulance",
                label_en="Ambulance A1 (synthetic)",
                label_mk="Брза помош А1 (синтетичка)",
                base_node=hospital,
            )
        )
        rows.append(
            RescueUnitSpec(
                id="syn-amb-2",
                kind="ambulance",
                label_en="Ambulance A2 (synthetic)",
                label_mk="Брза помош А2 (синтетичка)",
                base_node=hospital,
            )
        )
    return rows


def spawn(specs: list[RescueUnitSpec]) -> list[FleetUnit]:
    return [FleetUnit(spec=item, node=item.base_node) for item in specs]


def _xy(index: NetworkIndex, node_id: str) -> tuple[float, float]:
    node = index.nodes[node_id]
    return node.lon, node.lat


def state_of(unit: FleetUnit, index: NetworkIndex) -> RescueUnitState:
    lon, lat = _xy(index, unit.node)
    if unit.edge_id and unit.edge_id in index.edges:
        geom = index.edges[unit.edge_id].geometry
        lon, lat = geom[0]
    return RescueUnitState(
        id=unit.spec.id,
        kind=unit.spec.kind,
        label_en=unit.spec.label_en,
        label_mk=unit.spec.label_mk,
        node=unit.node,
        lon=lon,
        lat=lat,
        phase=unit.phase,
        held_by_instructor=unit.held_by_instructor,
        edge_id=unit.edge_id,
        cordon_edge_ids=list(unit.cordon_edge_ids),
    )


def route_to(index: NetworkIndex, origin: str, target: str, closed: set[str]) -> list[str]:
    def cost_of(edge):
        if edge.id in closed:
            return None
        if TransportMode.vehicle not in edge.modes:
            return None
        return edge.length_m

    found = shortest_edges(index, origin, target, cost_of)
    return list(found) if found else []


def assign_route(unit: FleetUnit, edges: list[str], phase: str) -> None:
    unit.route = list(edges)
    unit.route_index = 0
    unit.edge_id = None
    unit.remaining_ticks = 0
    unit.phase = phase if edges or phase == "idle" else "idle"
    if not edges and phase != "cordon":
        unit.phase = "idle"


def step_units(
    units: list[FleetUnit],
    index: NetworkIndex,
    closed: set[str],
    tick_s: int,
    extra_delay,
) -> None:
    for unit in units:
        if unit.phase not in {"enroute"} or not unit.route:
            continue
        if unit.edge_id is None:
            edge_id = unit.route[unit.route_index]
            if edge_id in closed:
                unit.phase = "idle"
                unit.route = []
                continue
            edge = index.edges.get(edge_id)
            if edge is None or edge.from_node != unit.node:
                unit.phase = "idle"
                unit.route = []
                continue
            unit.edge_id = edge_id
            extra = extra_delay(edge)
            unit.remaining_ticks = travel_ticks(edge, TransportMode.vehicle, tick_s, extra)
            continue
        unit.remaining_ticks -= 1
        if unit.remaining_ticks > 0:
            continue
        edge = index.edges[unit.edge_id]
        unit.node = edge.to_node
        unit.edge_id = None
        if unit.route_index >= len(unit.route) - 1:
            unit.route = []
            unit.phase = "holding" if unit.held_by_instructor else "idle"
            unit.route_index = 0
        else:
            unit.route_index += 1
