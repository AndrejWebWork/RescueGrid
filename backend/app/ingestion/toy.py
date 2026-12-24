"""Small directed graph with known answers. Not a city."""

from __future__ import annotations

from app.domain.models import (
    VEHICLE_MPS,
    Network,
    Node,
    RoadEdge,
    TransportMode,
)
from app.domain.traversal import haversine_m
from app.ingestion.validate import validate_network

# 10 m/s vehicle speed: 600 m is exactly one 60 s tick.
METER_PER_TICK = VEHICLE_MPS * 60.0

MODES = [TransportMode.vehicle, TransportMode.accessible_vehicle]


def _edge(
    edge_id: str,
    name: str,
    start: Node,
    end: Node,
    meters: float,
    domain: str,
    *,
    bridge: bool = False,
    cap: int = 500,
) -> RoadEdge:
    return RoadEdge(
        id=edge_id,
        name=name,
        from_node=start.id,
        to_node=end.id,
        geometry=[(start.lon, start.lat), (end.lon, end.lat)],
        modes=list(MODES),
        length_m=meters,
        capacity_per_min=cap,
        failure_domain=domain,
        estimated=True,
        bridge=bridge,
        oneway=True,
        base_exposure=0.2 if bridge else 0.0,
    )


def build_toy_network() -> Network:
    nodes = [
        Node(id="O", name="Origin", lon=21.4300, lat=41.9900, kind="demand"),
        Node(id="A", name="Bridge approach", lon=21.4320, lat=41.9930, kind="junction"),
        Node(id="B", name="South junction", lon=21.4280, lat=41.9930, kind="junction"),
        Node(id="S1", name="North shelter node", lon=21.4320, lat=41.9980, kind="shelter"),
        Node(id="S2", name="South shelter node", lon=21.4240, lat=41.9960, kind="shelter"),
        Node(id="Z", name="Isolated node", lon=21.4500, lat=42.0100, kind="demand"),
    ]
    by_id = {node.id: node for node in nodes}
    edges = [
        _edge("e_oa", "Origin to bridge approach", by_id["O"], by_id["A"], METER_PER_TICK, "link_oa"),
        _edge(
            "e_as",
            "North bridge",
            by_id["A"],
            by_id["S1"],
            3 * METER_PER_TICK,
            "stone_bridge",
            bridge=True,
        ),
        _edge("e_ob", "Origin to south", by_id["O"], by_id["B"], METER_PER_TICK, "link_ob"),
        _edge(
            "e_bs",
            "South road",
            by_id["B"],
            by_id["S2"],
            5 * METER_PER_TICK,
            "south_road",
        ),
        _edge(
            "e_as_alt",
            "North bridge parallel span",
            by_id["A"],
            by_id["S1"],
            4 * METER_PER_TICK,
            "stone_bridge",
            bridge=True,
            cap=500,
        ),
    ]
    # Parallel spans share a failure domain. Give the alternate a distinct geometry bump.
    alt = edges[-1]
    edges[-1] = alt.model_copy(
        update={
            "geometry": [
                (by_id["A"].lon, by_id["A"].lat),
                (by_id["A"].lon + 0.001, by_id["A"].lat + 0.002),
                (by_id["S1"].lon, by_id["S1"].lat),
            ]
        }
    )
    lons = [node.lon for node in nodes]
    lats = [node.lat for node in nodes]
    network = Network(
        id="toy-grid",
        name="Toy directed grid",
        city="Synthetic",
        country="",
        source_manifest="data/manifest.yaml#toy-grid",
        bbox=[min(lons) - 0.01, min(lats) - 0.01, max(lons) + 0.01, max(lats) + 0.01],
        graph_version="toy-1",
        distance_method="explicit lengths; 600 m = 1 vehicle-minute at 10 m/s",
        nodes=nodes,
        edges=edges,
        limitations=[
            "Hand-built directed graph for known-answer tests.",
            "Node Z has no incident edges, so a group placed there has no route.",
            "The parallel bridge span shares failure domain stone_bridge.",
            "Capacities and travel times are exact by construction, not estimated from a city.",
        ],
    )
    validate_network(network)
    # Guard the timing contract used by the tests.
    for edge, ticks in (("e_oa", 1), ("e_as", 3), ("e_ob", 1), ("e_bs", 5)):
        seconds = next(item.length_m for item in edges if item.id == edge) / VEHICLE_MPS
        assert abs(seconds / 60 - ticks) < 1e-9, edge
    _ = haversine_m  # available for audits; toy lengths are explicit
    return network


def build_access_network() -> Network:
    """Two shelters, one of them without accessible places. Used for H4."""
    nodes = [
        Node(id="O", name="Origin", lon=21.43, lat=41.99, kind="demand"),
        Node(id="SG", name="General shelter node", lon=21.435, lat=41.993, kind="shelter"),
        Node(id="SA", name="Accessible shelter node", lon=21.42, lat=41.998, kind="shelter"),
    ]
    by_id = {node.id: node for node in nodes}
    edges = [
        _edge("e_sg", "Short road", by_id["O"], by_id["SG"], METER_PER_TICK, "short_road"),
        _edge("e_sa", "Long road", by_id["O"], by_id["SA"], 5 * METER_PER_TICK, "long_road"),
    ]
    network = Network(
        id="access-grid",
        name="Accessibility toy",
        city="Synthetic",
        country="",
        source_manifest="data/manifest.yaml#access-grid",
        bbox=[21.41, 41.98, 21.45, 42.01],
        graph_version="access-1",
        distance_method="explicit lengths; 600 m = 1 vehicle-minute at 10 m/s",
        nodes=nodes,
        edges=edges,
        limitations=[
            "Exists to test accessible-capacity constraints.",
            "The short shelter has zero accessible places by scenario design.",
        ],
    )
    validate_network(network)
    return network
