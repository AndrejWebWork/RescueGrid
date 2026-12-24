"""Schema and topology checks used before a network or scenario is stored."""

from __future__ import annotations

from app.domain.models import Network, Scenario


class DataError(ValueError):
    pass


def validate_network(network: Network) -> None:
    nodes = {node.id for node in network.nodes}
    if len(nodes) != len(network.nodes):
        raise DataError("Duplicate node ids")
    edges = set()
    for edge in network.edges:
        if edge.id in edges:
            raise DataError(f"Duplicate edge id {edge.id}")
        edges.add(edge.id)
        if edge.from_node not in nodes or edge.to_node not in nodes:
            raise DataError(f"Edge {edge.id} references an unknown node")
        if edge.from_node == edge.to_node:
            raise DataError(f"Edge {edge.id} is a loop")
        if len(edge.geometry) < 2:
            raise DataError(f"Edge {edge.id} has incomplete geometry")
        if edge.capacity_per_min < 0 or edge.length_m <= 0:
            raise DataError(f"Edge {edge.id} has invalid length or capacity")
        if not edge.modes:
            raise DataError(f"Edge {edge.id} allows no modes")
    if len(network.bbox) != 4:
        raise DataError("BBox must be west, south, east, north")
    west, south, east, north = network.bbox
    if west >= east or south >= north:
        raise DataError("BBox is empty or inverted")


def validate_scenario(scenario: Scenario, network: Network) -> None:
    validate_network(network)
    if scenario.network_id != network.id:
        raise DataError("Scenario network id does not match")
    if scenario.horizon_s % scenario.tick_s != 0:
        raise DataError("Horizon must be a multiple of the tick")
    if scenario.horizon_s // scenario.tick_s > 120:
        raise DataError("Horizon exceeds the prototype tick limit (120)")
    nodes = {node.id for node in network.nodes}
    edge_ids = {edge.id for edge in network.edges}
    shelters = {shelter.id: shelter for shelter in scenario.shelters}
    if len(shelters) != len(scenario.shelters):
        raise DataError("Duplicate shelter ids")
    people = 0
    if len(scenario.groups) > 200:
        raise DataError("Too many demand groups for a bounded job")
    for group in scenario.groups:
        people += group.count
        if group.origin_node not in nodes:
            raise DataError(f"Group {group.id} origin is unknown")
        if group.count < 0:
            raise DataError("Negative population")
    if people > 526_502:
        raise DataError("Population exceeds the prototype bound")
    for shelter in scenario.shelters:
        if shelter.node not in nodes:
            raise DataError(f"Shelter {shelter.id} node is unknown")
        if shelter.accessible_capacity > shelter.total_capacity:
            raise DataError(f"Shelter {shelter.id} accessible capacity exceeds total")
        if shelter.occupancy > shelter.total_capacity:
            raise DataError(f"Shelter {shelter.id} occupancy exceeds capacity")
        if shelter.verification_label != "scenario_only_synthetic":
            raise DataError("Shelters in this prototype must stay labeled scenario-only")
    seen_incidents = set()
    for incident in scenario.incidents:
        if incident.id in seen_incidents:
            raise DataError(f"Duplicate incident {incident.id}")
        seen_incidents.add(incident.id)
        if not incident.simulation_only:
            raise DataError("Incidents must be simulation_only")
        if incident.report_at_s < 0 or incident.effective_at_s < 0:
            raise DataError("Negative incident time")
        for edge_id in incident.edge_ids:
            if edge_id not in edge_ids:
                raise DataError(f"Incident {incident.id} cites unknown edge {edge_id}")
        if incident.shelter_id and incident.shelter_id not in shelters:
            raise DataError(f"Incident {incident.id} cites unknown shelter")
        if incident.type.value == "capacity_reduction" and incident.capacity_factor is None:
            raise DataError("Capacity reduction requires capacity_factor")
    for edge_id, capacity in scenario.edge_capacity_per_min.items():
        if edge_id not in edge_ids:
            raise DataError(f"Capacity override for unknown edge {edge_id}")
        if capacity < 0:
            raise DataError("Negative capacity override")
