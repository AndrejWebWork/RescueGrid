# Processed data

Slim JSON and GeoJSON written by `python scripts/fetch_skopje_context.py`.

- `data/raw/` stays gitignored (full downloads, Overpass JSON, CSVs, WMS PNG).
- Manifests and slim layers in this folder record source, URL, license, retrieve time and SHA-256 in `sources.json`.
- OpenStreetMap derived files are © OpenStreetMap contributors, ODbL. They are tagged objects, not a city inventory.
- data.gov.mk environment tables are CC0 and were reprojected from Gauss–Krüger EPSG:6316.
- Do not treat any of these layers as live operational data.
