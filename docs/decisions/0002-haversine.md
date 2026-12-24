# ADR 0002 — Haversine distances

The specification names UTM zone 34N for Skopje measurements. This prototype does not depend on PROJ or GeoPandas, so both are optional and unused on the default path.

Coordinates are stored as EPSG:4326. Lengths on the schematic are haversine meters on a spherical Earth radius of 6,371,000 m. For a city of this size the difference from a local projection is small next to the one-minute tick, which already forces every link to take at least one minute. Toy networks do not use haversine; their lengths are chosen so the tests have exact tick counts.

The OSM import computes length with pyproj in EPSG:32634 and keeps coordinates in EPSG:4326. The schematic network is unchanged and still uses haversine, so its tick tests stay exact.
