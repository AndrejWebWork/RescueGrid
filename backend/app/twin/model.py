"""Digital twin view.

The network object is the source. A closure, a capacity change, or a shelter
edit is a view over that source. Applying a view does not rewrite edge length,
geometry, or the source hash.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

from app.domain.models import Network
from app.ingestion.osm import network_content_hash
from app.ingestion.validate import validate_network


@dataclass(frozen=True)
class TwinIdentity:
    network_id: str
    graph_version: str
    content_hash: str
    distance_method: str


class DigitalTwin:
    def __init__(self, network: Network, manifest: dict | None = None):
        validate_network(network)
        self.network = network.model_copy(deep=True)
        self.manifest = dict(manifest or {})
        self.identity = TwinIdentity(
            network_id=network.id,
            graph_version=network.graph_version,
            content_hash=network_content_hash(network),
            distance_method=network.distance_method,
        )

    def geojson(self, closed_edge_ids: set[str] | None = None) -> dict:
        closed = set(closed_edge_ids or ())
        features = []
        for edge in self.network.edges:
            features.append(
                {
                    "type": "Feature",
                    "geometry": {"type": "LineString", "coordinates": [list(point) for point in edge.geometry]},
                    "properties": {
                        "id": edge.id,
                        "kind": "road",
                        "bridge": edge.bridge,
                        "failure_domain": edge.failure_domain,
                        "estimated": edge.estimated,
                        "closed": edge.id in closed,
                        "length_m": edge.length_m,
                        "modes": [mode.value for mode in edge.modes],
                        "accessible": 1 if any(mode.value == "accessible_vehicle" for mode in edge.modes) else 0,
                    },
                }
            )
        for node in self.network.nodes:
            features.append(
                {
                    "type": "Feature",
                    "geometry": {"type": "Point", "coordinates": [node.lon, node.lat]},
                    "properties": {"id": node.id, "kind": node.kind, "name": node.name},
                }
            )
        return {
            "type": "FeatureCollection",
            "features": features,
            "identity": {
                "network_id": self.identity.network_id,
                "graph_version": self.identity.graph_version,
                "content_hash": self.identity.content_hash,
            },
        }

    def display_geojson(self, closed_edge_ids: set[str] | None = None) -> dict:
        """One line per OSM way, without junction dots. Schematic edges stay as they are."""
        closed = set(closed_edge_ids or ())
        groups: dict[tuple[str, str], list[tuple[int, object]]] = {}
        for edge in self.network.edges:
            match = re.fullmatch(r"w(\d+)-(\d+)([fr])", edge.id)
            if match:
                key = (match.group(1), match.group(3))
                index = int(match.group(2))
            else:
                key = (edge.id, "f")
                index = 0
            groups.setdefault(key, []).append((index, edge))
        features = []
        for parts in groups.values():
            parts.sort(key=lambda item: item[0])
            coordinates: list[list[float]] = []
            members: list[str] = []
            cuts: list[str] = []
            ends: list[str] = []
            bridge = False
            accessible = False
            name = ""
            any_closed = False
            for _, edge in parts:
                members.append(edge.id)
                cuts.append(str(len(coordinates)))
                bridge = bridge or edge.bridge
                accessible = accessible or any(mode.value == "accessible_vehicle" for mode in edge.modes)
                name = name or edge.name
                any_closed = any_closed or edge.id in closed
                segment = [[point[0], point[1]] for point in edge.geometry]
                if coordinates and coordinates[-1] == segment[0]:
                    coordinates.extend(segment[1:])
                else:
                    coordinates.extend(segment)
                ends.append(str(len(coordinates)))
            features.append(
                {
                    "type": "Feature",
                    "geometry": {"type": "LineString", "coordinates": coordinates},
                    "properties": {
                        "id": members[0],
                        "members": ",".join(members),
                        "cuts": ",".join(cuts),
                        "ends": ",".join(ends),
                        "name": name,
                        "kind": "road",
                        "bridge": bridge,
                        "closed": any_closed,
                        "accessible": 1 if accessible else 0,
                    },
                }
            )
        for node in self.network.nodes:
            if node.kind == "junction":
                continue
            features.append(
                {
                    "type": "Feature",
                    "geometry": {"type": "Point", "coordinates": [node.lon, node.lat]},
                    "properties": {"id": node.id, "kind": node.kind, "name": node.name},
                }
            )
        return {"type": "FeatureCollection", "features": features}

    def source_unchanged(self, before_hash: str) -> bool:
        return network_content_hash(self.network) == before_hash == self.identity.content_hash
