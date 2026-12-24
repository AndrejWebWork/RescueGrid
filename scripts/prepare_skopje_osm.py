"""Download a bounded Skopje Centar extract and write a local manifest.

The raw XML and the derived GeoJSON stay under data/raw and data/processed.
The urban extract used by the command center is data/raw/skopje-city.osm
(bbox SKOPJE_CITY_BBOX: driving skeleton plus every bridge). Refresh it with
an Overpass query for highway ways and bridge=yes inside that box.
which are gitignored. Commit the manifest only after the team accepts the
ODbL duties for that derived database. This script prints the hashes either way.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))

from app.ingestion.osm import (  # noqa: E402
    SKOPJE_CENTAR_BBOX,
    build_network_from_osm,
    fetch_skopje_extract,
    network_content_hash,
)
from app.twin.model import DigitalTwin  # noqa: E402


def main() -> None:
    raw = ROOT / "data" / "raw" / "skopje-centar.osm"
    record = fetch_skopje_extract(SKOPJE_CENTAR_BBOX, raw, timeout_s=120)
    network = build_network_from_osm(
        raw.read_bytes(),
        network_id="skopje-centar-osm",
        name="Skopje Centar from OSM",
        record=record,
    )
    record["graph_version"] = network.graph_version
    record["content_hash"] = network_content_hash(network)
    record["nodes"] = len(network.nodes)
    record["edges"] = len(network.edges)
    built = record
    twin = DigitalTwin(network, built)
    processed = ROOT / "data" / "processed"
    processed.mkdir(parents=True, exist_ok=True)
    (processed / "skopje-centar-osm.manifest.json").write_text(json.dumps(built, indent=2) + "\n")
    (processed / "skopje-centar-osm.geojson").write_text(json.dumps(twin.geojson()) + "\n")
    print(
        f"nodes={len(network.nodes)} edges={len(network.edges)} "
        f"sha256={built['sha256']} graph={network.graph_version} hash={twin.identity.content_hash}"
    )


if __name__ == "__main__":
    main()
