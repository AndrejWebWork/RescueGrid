"""Build a directed road graph from an OSM XML extract.

The file may be a local extract prepared ahead of time, or a bounded Overpass
response downloaded by `fetch_skopje_extract`. Raw bytes are hashed before
parsing. Derived edges are not written back onto that file.

This parser does not infer population, disability, or official shelters.
"""

from __future__ import annotations

import hashlib
import json
import xml.etree.ElementTree as ET
from datetime import datetime, timezone
from pathlib import Path

import httpx

from app.domain.models import Network, Node, RoadEdge, TrafficSignal, TransportMode, canonical_hash
from app.ingestion.projection import SKOPJE_PROJECTED_CRS, assert_skopje_area, utm34n_length_m
from app.ingestion.validate import DataError, validate_network

# Centar around Macedonia Square. West, south, east, north. About 2.4 km by 2.2 km.
SKOPJE_CENTAR_BBOX = [21.4150, 41.9880, 21.4450, 42.0080]
# Urban City of Skopje: Saraj and the Bridge of Civilizations through Aerodrom,
# Vodno foothills through Butel. West, south, east, north.
SKOPJE_CITY_BBOX = [21.2960, 41.9480, 21.5620, 42.0480]

# Substrings matched against bridge way names. The city load reports any that are missing.
REQUIRED_BRIDGE_TOKENS: tuple[tuple[str, tuple[str, ...]], ...] = (
    ("Stone Bridge", ("камен мост", "stone bridge", "kamen most")),
    ("Goce Delchev Bridge", ("гоце делчев", "goce delchev", "goce delčev")),
    ("Bridge of Arts", ("уметноста", "bridge of art", "art bridge")),
    ("Bridge of Civilizations", ("цивилизациите", "civilization")),
)

OVERPASS_ENDPOINTS = (
    "https://overpass.osm.ch/api/interpreter",
    "https://overpass-api.de/api/interpreter",
    "https://overpass.kumi.systems/api/interpreter",
)

_DRIVING = {
    "motorway",
    "trunk",
    "primary",
    "secondary",
    "tertiary",
    "unclassified",
    "residential",
    "living_street",
    "service",
    "motorway_link",
    "trunk_link",
    "primary_link",
    "secondary_link",
    "tertiary_link",
}
_WALK = {"pedestrian", "footway", "path", "steps", "cycleway", "living_street"}
_INCLUDED = _DRIVING | _WALK
_CAPACITY = {
    "motorway": 80,
    "trunk": 60,
    "primary": 40,
    "secondary": 30,
    "tertiary": 20,
    "unclassified": 12,
    "residential": 12,
    "living_street": 8,
    "service": 6,
    "pedestrian": 20,
    "footway": 15,
    "path": 8,
    "steps": 6,
    "cycleway": 8,
}


def sha256_bytes(payload: bytes) -> str:
    return hashlib.sha256(payload).hexdigest()


def overpass_query(bbox: list[float]) -> str:
    assert_skopje_area(bbox)
    south, west, north, east = bbox[1], bbox[0], bbox[3], bbox[2]
    # The bbox sits on the statement. A global [bbox:] setting is not enough on every server.
    return (
        f"[out:xml][timeout:90];"
        f'way["highway"]({south},{west},{north},{east});'
        "(._;>;);out body;"
    )


def fetch_skopje_extract(bbox: list[float], destination: Path, timeout_s: float = 90) -> dict:
    """Download one bounded extract. The caller chooses a gitignored path."""
    assert_skopje_area(bbox)
    west, south, east, north = bbox
    map_url = f"https://api.openstreetmap.org/api/0.6/map?bbox={west},{south},{east},{north}"
    headers = {"Accept": "*/*", "User-Agent": "rescue-grid-research/0.1 (local simulation)"}
    try:
        response = httpx.get(map_url, headers=headers, timeout=timeout_s, follow_redirects=True)
        response.raise_for_status()
        if b"<osm" in response.content[:400]:
            destination.parent.mkdir(parents=True, exist_ok=True)
            destination.write_bytes(response.content)
            return source_record(payload=response.content, source_url=map_url, bbox=bbox, path=str(destination))
        errors = [f"{map_url}: response was not an OSM document"]
    except httpx.HTTPError as exc:
        errors = [f"{map_url}: {exc}"]
    query = overpass_query(bbox)
    body = b""
    used = ""
    for endpoint in OVERPASS_ENDPOINTS:
        try:
            response = httpx.post(
                endpoint,
                data={"data": query},
                headers={"Accept": "*/*", "User-Agent": "rescue-grid-research/0.1 (local simulation)"},
                timeout=timeout_s,
            )
            response.raise_for_status()
            body = response.content
            used = endpoint
            break
        except httpx.HTTPError as exc:
            errors.append(f"{endpoint}: {exc}")
    if not body or b"<osm" not in body[:400]:
        raise DataError("The bounded extract was not downloaded. " + "; ".join(errors))
    destination.parent.mkdir(parents=True, exist_ok=True)
    destination.write_bytes(body)
    return source_record(
        payload=body,
        source_url=used,
        bbox=bbox,
        path=str(destination),
    )


def source_record(payload: bytes, source_url: str, bbox: list[float], path: str) -> dict:
    return {
        "source_url": source_url,
        "retrieved_at": datetime.now(timezone.utc).isoformat(),
        "license": "ODbL-1.0" if "openstreetmap" in source_url or "overpass" in source_url else "synthetic-fixture",
        "sha256": sha256_bytes(payload),
        "bytes": len(payload),
        "crs": "EPSG:4326",
        "projected_crs": SKOPJE_PROJECTED_CRS,
        "bbox": bbox,
        "path": path,
        "transformations": [
            "Parse OSM ways into directed node-to-node edges.",
            "Keep EPSG:4326 coordinates.",
            f"Measure length in {SKOPJE_PROJECTED_CRS}.",
            "Estimate capacity from the highway tag and mark it estimated.",
            "Do not import population, shelters, or damage.",
        ],
        "missing_data_notes": [
            "Road capacity and free-flow speed are not in the extract.",
            "Bridge failure domains share a name when the way is tagged bridge and has a name; otherwise they share the way id.",
            "A missing node reference drops that way and is listed on the network.",
        ],
    }


def build_network_from_osm(
    payload: bytes,
    *,
    network_id: str,
    name: str,
    record: dict,
    driving_skeleton: bool = False,
) -> Network:
    """Parse OSM XML into a validated directed network. The same bytes yield the same hash."""
    assert_skopje_area(list(record["bbox"]))
    try:
        root = ET.fromstring(payload)
    except ET.ParseError as exc:
        raise DataError(f"OSM XML is not well formed: {exc}") from exc
    nodes_xy: dict[str, tuple[float, float]] = {}
    for element in root.findall("node"):
        node_id = element.get("id")
        lat = element.get("lat")
        lon = element.get("lon")
        if node_id and lat and lon:
            nodes_xy[node_id] = (float(lon), float(lat))

    edges: list[RoadEdge] = []
    used: set[str] = set()
    dropped: list[str] = []
    for way in root.findall("way"):
        tags = {tag.get("k"): tag.get("v") or "" for tag in way.findall("tag")}
        highway = tags.get("highway", "")
        if highway not in _INCLUDED:
            continue
        if tags.get("area") == "yes":
            continue
        # A city extract keeps the driving skeleton and every bridge. Residential
        # streets stay on the basemap; putting all of them in the solver is too large.
        if driving_skeleton and highway in {"residential", "service"} and not _is_bridge(tags):
            continue
        way_id = way.get("id") or "0"
        refs = [node.get("ref") for node in way.findall("nd")]
        if any(ref is None or ref not in nodes_xy for ref in refs):
            dropped.append(way_id)
            continue
        coordinates = [nodes_xy[ref] for ref in refs if ref is not None]
        if len(coordinates) < 2:
            continue
        forward = _directions(tags)
        for index in range(len(coordinates) - 1):
            pair = coordinates[index : index + 2]
            length = utm34n_length_m(pair)
            if length < 1.0:
                continue
            modes = _modes(highway)
            domain = _failure_domain(way_id, tags)
            capacity = _CAPACITY.get(highway, _CAPACITY.get(highway.replace("_link", ""), 10))
            bridge = _is_bridge(tags)
            for reverse in forward:
                start, end = (pair[1], pair[0]) if reverse else (pair[0], pair[1])
                start_ref = refs[index + 1] if reverse else refs[index]
                end_ref = refs[index] if reverse else refs[index + 1]
                edge_id = f"w{way_id}-{index}{'r' if reverse else 'f'}"
                used.add(str(start_ref))
                used.add(str(end_ref))
                edges.append(
                    RoadEdge(
                        id=edge_id,
                        name=tags.get("name") or f"{highway} {way_id}",
                        from_node=f"n{start_ref}",
                        to_node=f"n{end_ref}",
                        geometry=[start, end],
                        modes=modes,
                        length_m=round(length, 2),
                        capacity_per_min=capacity,
                        failure_domain=domain,
                        estimated=True,
                        bridge=bridge,
                        oneway=len(forward) == 1,
                        base_exposure=0.15 if bridge else 0.02,
                    )
                )
    if not edges:
        raise DataError("OSM extract produced no road edges")
    graph_nodes = [
        Node(id=f"n{node_id}", name=f"n{node_id}", lon=nodes_xy[node_id][0], lat=nodes_xy[node_id][1], kind="junction")
        for node_id in sorted(used)
    ]
    raw_signals = _traffic_signal_nodes(root, nodes_xy)
    west, south, east, north = record["bbox"]
    limitations = [
        "Road topology comes from an OSM-format extract. Completeness is not guaranteed.",
        "Capacities are estimated from the highway tag, not measured throughput.",
        "Lengths are EPSG:32634 projected meters, not a survey.",
        "No population, shelter, or damage layer is read from this file.",
        "A modeled edge is not a statement that the road or bridge is safe.",
    ]
    if record.get("license") == "ODbL-1.0":
        limitations.append("Derived from OpenStreetMap data, © OpenStreetMap contributors, ODbL.")
    else:
        limitations.append("Synthetic OSM-shaped fixture. Not an OpenStreetMap extract.")
    if dropped:
        limitations.append(f"Dropped {len(dropped)} ways with a missing node reference.")
    version = f"osm-{record['sha256'][:12]}"
    signals = snap_traffic_signals(graph_nodes, raw_signals)
    if not signals:
        limitations.append(
            "No highway=traffic_signals nodes were found in this extract. "
            "A separate Overpass node query is required for real signal locations; none were invented."
        )
    else:
        limitations.append(f"{len(signals)} OSM traffic_signals nodes were snapped to the nearest graph junction.")
    network = Network(
        id=network_id,
        name=name,
        city="Skopje",
        country="North Macedonia",
        source_manifest=json.dumps(
            {key: record[key] for key in ("source_url", "retrieved_at", "license", "sha256", "projected_crs")},
            sort_keys=True,
        ),
        bbox=[west, south, east, north],
        graph_version=version,
        distance_method=f"utm34n:{SKOPJE_PROJECTED_CRS}",
        nodes=graph_nodes,
        edges=edges,
        limitations=limitations,
        traffic_signals=signals,
    )
    validate_network(network)
    return network


def network_content_hash(network: Network) -> str:
    payload = {
        "nodes": sorted((node.id, round(node.lon, 7), round(node.lat, 7)) for node in network.nodes),
        "edges": sorted(
            (
                edge.id,
                edge.from_node,
                edge.to_node,
                edge.length_m,
                edge.failure_domain,
                edge.oneway,
                edge.bridge,
                [mode.value for mode in edge.modes],
            )
            for edge in network.edges
        ),
        "graph_version": network.graph_version,
    }
    return canonical_hash(payload)


def _directions(tags: dict[str, str]) -> tuple[bool, ...]:
    oneway = tags.get("oneway", "").lower()
    if tags.get("junction") == "roundabout" or oneway in {"yes", "true", "1"}:
        return (False,)
    if oneway == "-1":
        return (True,)
    return (False, True)


def _modes(highway: str) -> list[TransportMode]:
    if highway in {"pedestrian", "footway", "path", "steps", "cycleway"}:
        return [TransportMode.walk]
    if highway == "living_street":
        return [TransportMode.walk, TransportMode.vehicle, TransportMode.accessible_vehicle]
    return [TransportMode.vehicle, TransportMode.accessible_vehicle, TransportMode.walk]


def _is_bridge(tags: dict[str, str]) -> bool:
    value = tags.get("bridge", "").lower()
    return value not in {"", "no"}


def _traffic_signal_nodes(root: ET.Element, nodes_xy: dict[str, tuple[float, float]]) -> list[tuple[str, float, float]]:
    found: list[tuple[str, float, float]] = []
    for element in root.findall("node"):
        node_id = element.get("id")
        if not node_id or node_id not in nodes_xy:
            continue
        tags = {tag.get("k"): tag.get("v") or "" for tag in element.findall("tag")}
        if tags.get("highway") != "traffic_signals":
            continue
        lon, lat = nodes_xy[node_id]
        found.append((node_id, lon, lat))
    return found


def snap_traffic_signals(graph_nodes: list[Node], raw: list[tuple[str, float, float]]) -> list[TrafficSignal]:
    if not graph_nodes or not raw:
        return []
    signals: list[TrafficSignal] = []
    used: set[str] = set()
    for osm_id, lon, lat in raw:
        best = min(graph_nodes, key=lambda node: (node.lon - lon) ** 2 + (node.lat - lat) ** 2)
        signal_id = f"sig-{osm_id}"
        if signal_id in used:
            continue
        used.add(signal_id)
        signals.append(
            TrafficSignal(id=signal_id, osm_id=osm_id, node=best.id, lon=best.lon, lat=best.lat)
        )
    return signals


def _failure_domain(way_id: str, tags: dict[str, str]) -> str:
    if _is_bridge(tags):
        label = tags.get("bridge:name") or tags.get("name") or way_id
        slug = "".join(ch.lower() if ch.isalnum() else "-" for ch in label).strip("-")
        return f"bridge:{slug or way_id}"
    return f"way:{way_id}"


def load_osm_file(path: Path, network_id: str, name: str, bbox: list[float] | None = None) -> tuple[Network, dict]:
    payload = path.read_bytes()
    record = source_record(
        payload=payload,
        source_url=path.as_posix(),
        bbox=bbox or SKOPJE_CENTAR_BBOX,
        path=path.as_posix(),
    )
    # A fixture is not an OSM extract even if the path string contains neither host.
    if "synthetic" in path.as_posix():
        record["license"] = "synthetic-fixture"
        record["source_url"] = "fixture://" + path.name
    elif path.name == "skopje-city.osm":
        record["license"] = "ODbL-1.0"
        record["source_url"] = "https://www.openstreetmap.org/copyright"
    network = build_network_from_osm(
        payload,
        network_id=network_id,
        name=name,
        record=record,
        driving_skeleton=path.name == "skopje-city.osm",
    )
    record["graph_version"] = network.graph_version
    record["content_hash"] = network_content_hash(network)
    record["nodes"] = len(network.nodes)
    record["edges"] = len(network.edges)
    return network, record
