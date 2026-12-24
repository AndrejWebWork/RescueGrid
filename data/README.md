# Data

`raw/` is gitignored. Nothing in this prototype was scraped from a tile server.

The graphs that ship with the code are synthetic or schematic and are built in Python:

- `toy-grid` — directed known-answer network
- `access-grid` — two shelters, one without accessible places
- `skopje-centar` — schematic district. See the network's limitation list

`frontend/public/fixtures/replay.json` is a recording of Skopje S02, seed 1, planner `ahea`, produced by `scripts/export_artifacts.py`. Regenerate it rather than editing it.

`backend/app/ingestion/osm.py` builds a directed graph from OSM XML. Lengths for that import are EPSG:32634 (UTM 34N). Capacities are estimated from the highway tag. Population and shelters are not read from the file.

`data/synthetic/osm/mini_district.osm` is an original fixture in OSM XML shape, not an OpenStreetMap extract. A real Centar extract is downloaded with `python3 scripts/prepare_skopje_osm.py` into gitignored `raw/` and `processed/`. Record the source URL, retrieval time, license, SHA-256 and content hash from that manifest. Do not commit the derived GeoJSON until the ODbL duties are accepted.
