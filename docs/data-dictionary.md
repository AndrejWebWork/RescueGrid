# Data dictionary

Storage of record is the process memory, and the same documents are written to PostgreSQL when PostGIS is connected. PostgreSQL with PostGIS is the shared schema. `0001_initial` creates `networks`, `road_edges` (LineString, EPSG:4326), `scenarios`, `plans`, `runs` and `metrics`. `0002_core_entities` adds `source_manifests`, `nodes` (Point, EPSG:4326), `demand_groups`, `shelters`, `incidents`, `plan_assignments` and `validation_reports`, plus version and hash columns. Checks reject a negative capacity, an accessible capacity above the total, and any shelter label other than `scenario_only_synthetic`. Incidents and plans must stay `simulation_only`.

| Entity | Fields used by the simulator |
| --- | --- |
| Network | id, city, bbox, graph version, CRS, distance method, limitations |
| Node | id, name, lon, lat, kind |
| RoadEdge | id, from, to, geometry, modes, length_m, capacity_per_min, failure domain, bridge, estimated, base exposure |
| DemandGroup | id, zone, count, origin, modes, assistance, earliest departure |
| Shelter | id, node, total and accessible capacity, occupancy, window, `scenario_only_synthetic` |
| Incident | type, edges or shelter, effective time, report time, confidence, `simulation_only: true` |
| Scenario | network version, seed, horizon, tick, groups, shelters, incidents, weights, resource seats, content hash |
| Plan | planner, snapshot time, assignments, unserved, objectives, solver status, explanations, validation |
| Run | scenario hash, seed, frames, metrics |

Distances on the Skopje schematic are haversine meters on EPSG:4326. See ADR 0002. Toy lengths are exact so that 600 m is one vehicle-minute at 10 m/s.

Capacities are people per minute and are marked estimated. A tick's entry cap is `floor(per_minute * tick_seconds / 60 * factor)`.
