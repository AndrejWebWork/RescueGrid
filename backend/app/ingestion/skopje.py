"""Schematic Skopje district twin.

Neighborhood locations are aligned to public geography so the map is recognisable.
Geometries are straight schematic centerlines, not an OpenStreetMap extract and not
a survey. See data/README.md for the OSM import path.
"""

from __future__ import annotations

from app.domain.models import Network, Node, RoadEdge, TransportMode
from app.domain.traversal import haversine_m
from app.ingestion.validate import validate_network

ALL = [TransportMode.walk, TransportMode.vehicle, TransportMode.accessible_vehicle]
VEHICLE = [TransportMode.vehicle, TransportMode.accessible_vehicle]
WALK = [TransportMode.walk]

# id, name, lon, lat, kind
_NODE_ROWS: list[tuple[str, str, float, float, str]] = [
    ("gjorce", "Gjorce Petrov edge", 21.3598, 42.0078, "demand"),
    ("karpos3", "Karpos III", 21.3928, 42.0052, "shelter"),
    ("karpos2", "Karpos II", 21.4045, 42.0018, "demand"),
    ("taftalidze", "Taftalidze", 21.3885, 41.9948, "demand"),
    ("university", "UKIM campus", 21.4098, 42.0046, "shelter"),
    ("goce_n", "Goce Delchev bridge (north)", 21.4258, 42.0004, "junction"),
    ("chair", "Chair", 21.4385, 42.0052, "demand"),
    ("kale", "Kale", 21.4332, 42.0008, "junction"),
    ("bazaar", "Old Bazaar", 21.4368, 41.9988, "junction"),
    ("bitpazar", "Bit Pazar", 21.4415, 42.0006, "demand"),
    ("gazibaba", "Gazi Baba edge", 21.4565, 42.0042, "demand"),
    ("stone_n", "Stone Bridge (north)", 21.4338, 41.9974, "junction"),
    ("goce_s", "Goce Delchev bridge (south)", 21.4264, 41.9982, "junction"),
    ("debar", "Debar Maalo", 21.4195, 41.9972, "demand"),
    ("park", "City Park", 21.4188, 41.9936, "shelter"),
    ("centar_w", "Centar west", 21.4248, 41.9952, "junction"),
    ("macedonia", "Macedonia Square", 21.4317, 41.9956, "junction"),
    ("stone_s", "Stone Bridge (south)", 21.4334, 41.9954, "junction"),
    ("hospital", "Hospital node", 21.4292, 41.9902, "junction"),
    ("vodno", "Vodno lower gate", 21.4175, 41.9805, "demand"),
    ("transport", "Transport Center", 21.4418, 41.9912, "junction"),
    ("railway", "Railway station", 21.4482, 41.9904, "junction"),
    ("kisela", "Kisela Voda", 21.4412, 41.9788, "shelter"),
    ("aerodrom_w", "Aerodrom west", 21.4588, 41.9868, "junction"),
    ("aerodrom", "Aerodrom", 21.4725, 41.9842, "shelter"),
    ("lisice", "Novo Lisice", 21.4788, 41.9758, "demand"),
]

# from, to, domain, modes, both directions, bridge, capacity per minute, oneway name
_LINKS: list[tuple] = [
    ("gjorce", "karpos3", "karpos_arterial", ALL, True, False, 160),
    ("karpos3", "karpos2", "karpos_arterial", ALL, True, False, 160),
    ("karpos2", "university", "karpos_arterial", ALL, True, False, 160),
    ("university", "goce_n", "goce_approach", ALL, True, False, 140),
    ("karpos2", "taftalidze", "west_local", ALL, True, False, 100),
    ("taftalidze", "debar", "west_local", ALL, True, False, 100),
    ("debar", "park", "park_access", ALL, True, False, 120),
    ("debar", "goce_s", "goce_approach", ALL, True, False, 120),
    ("goce_n", "goce_s", "goce_bridge", ALL, True, True, 80),
    ("goce_s", "centar_w", "centar_corridor", ALL, True, False, 140),
    ("park", "centar_w", "park_access", ALL, True, False, 120),
    ("centar_w", "macedonia", "centar_corridor", ALL, True, False, 150),
    ("macedonia", "stone_s", "centar_corridor", ALL, True, False, 150),
    ("stone_s", "stone_n", "stone_bridge", ALL, True, True, 70),
    ("stone_n", "bazaar", "bazaar_edge", VEHICLE, True, False, 90),
    ("stone_n", "kale", "north_quay", ALL, True, False, 90),
    ("bazaar", "kale", "bazaar_walk", WALK, True, False, 80),
    ("bazaar", "bitpazar", "bazaar_edge", ALL, True, False, 90),
    ("bitpazar", "chair", "chair_arterial", ALL, True, False, 120),
    ("chair", "gazibaba", "chair_arterial", ALL, True, False, 120),
    ("chair", "goce_n", "north_quay", ALL, True, False, 120),
    ("kale", "chair", "north_quay", ALL, True, False, 90),
    ("stone_n", "bitpazar", "north_quay", VEHICLE, True, False, 90),
    ("goce_n", "stone_n", "north_quay", ALL, True, False, 110),
    ("macedonia", "hospital", "centar_corridor", ALL, True, False, 130),
    ("hospital", "kisela", "south_arterial", ALL, True, False, 130),
    ("hospital", "vodno", "vodno_road", ALL, True, False, 100),
    ("stone_s", "transport", "centar_corridor", ALL, True, False, 140),
    ("transport", "railway", "rail_approach", ALL, True, False, 120),
    ("transport", "kisela", "south_arterial", ALL, True, False, 120),
    ("railway", "aerodrom_w", "east_arterial", ALL, True, False, 140),
    ("aerodrom_w", "aerodrom", "east_arterial", ALL, True, False, 140),
    ("aerodrom", "lisice", "east_arterial", ALL, True, False, 120),
    ("kisela", "aerodrom_w", "south_arterial", ALL, True, False, 120),
    # One-way boulevard into the center. The return uses hospital -> macedonia.
    ("transport", "macedonia", "centar_corridor", VEHICLE, False, False, 140),
]


def build_skopje_network() -> Network:
    nodes = [
        Node(id=row[0], name=row[1], lon=row[2], lat=row[3], kind=row[4])  # type: ignore[arg-type]
        for row in _NODE_ROWS
    ]
    by_id = {node.id: node for node in nodes}
    edges: list[RoadEdge] = []
    for src, dst, domain, modes, both, bridge, cap in _LINKS:
        pair = [(src, dst)]
        if both:
            pair.append((dst, src))
        for start_id, end_id in pair:
            start, end = by_id[start_id], by_id[end_id]
            length = max(80.0, haversine_m(start.lon, start.lat, end.lon, end.lat))
            edges.append(
                RoadEdge(
                    id=f"e_{start_id}__{end_id}",
                    name=f"{start.name} → {end.name}",
                    from_node=start_id,
                    to_node=end_id,
                    geometry=[(start.lon, start.lat), (end.lon, end.lat)],
                    modes=list(modes),
                    length_m=round(length, 1),
                    capacity_per_min=cap,
                    failure_domain=domain if domain in {"goce_bridge", "stone_bridge", "centar_corridor"} else f"seg:{start_id}:{end_id}",
                    estimated=True,
                    bridge=bridge,
                    oneway=not both,
                    base_exposure=0.15 if bridge else 0.02,
                )
            )
    lons = [node.lon for node in nodes]
    lats = [node.lat for node in nodes]
    network = Network(
        id="skopje-centar",
        name="Skopje schematic district",
        city="Skopje",
        country="North Macedonia",
        source_manifest="data/manifest.yaml#skopje-schematic",
        bbox=[min(lons) - 0.01, min(lats) - 0.01, max(lons) + 0.01, max(lats) + 0.01],
        graph_version="skopje-schematic-1",
        crs="EPSG:4326",
        distance_method="haversine meters on EPSG:4326 coordinates (see ADR 0002)",
        nodes=nodes,
        edges=edges,
        limitations=[
            "Schematic district twin for offline simulation, not an OSM extract and not a damage survey.",
            "Neighborhood coordinates are approximate public locations. Centerlines are straight segments.",
            "Bridge flags mark the Stone Bridge and Goce Delchev bridge corridors as shared failure domains.",
            "Capacities are estimated scenario assumptions, varied in experiments, not measured throughput.",
            "Old Bazaar to Kale is walk-only. Other links allow walk, vehicle and accessible vehicle.",
            "Transport Center to Macedonia Square is one-way. The return path runs via the hospital node.",
            "No claim is made that any bridge, road or building is safe.",
        ],
    )
    validate_network(network)
    return network
