# Implementation status

## P0

| Piece | State |
| --- | --- |
| Digital twin for a toy graph and a Skopje schematic | Implemented. The schematic is not an OSM extract |
| OSM district import | Implemented for a bounded Skopje bbox. Raw and derived files stay gitignored. Lengths are UTM 34N |
| Demand groups, synthetic shelters, timed incidents | Implemented |
| AHEA: candidates, risk cost, reserves, CP-SAT stages, targeted repair, full fallback | Implemented |
| Baselines B1–B4 on the same snapshot | Implemented |
| Independent validator | Implemented |
| Discrete-time simulator, event queue, conservation, delayed reports, plan churn, S00–S09, WebSocket frames | Implemented |
| Command center screens listed in the specification | Implemented, English and Macedonian chrome |
| Persistent simulation banner | Implemented, not dismissible |
| Benchmark endpoint and paired evidence package (30 toy seeds, ablations, bootstrap, manifest, SUMO cross-check record) | Implemented. Not a second-city holdout. SUMO metrics are not produced |
| No live dispatch | Implemented as a hard refusal |
| RESCUE MED synthetic hospitals, sequential routing, stock suggestions, Alembic 0003 | Implemented in memory. Migration not applied. Not a live bed board |

## P1

| Piece | State |
| --- | --- |
| Critical-edge betweenness | Implemented and labeled as graph analysis |
| Offline replay and loopback API | Implemented |
| Evidence export with a human acknowledgement | Implemented |

## P2

Fleet scheduling, hazard ensembles, relief allocation and live integration are not implemented. Calling them is an error, not a placeholder result. The SUMO adapter reports that TraCI is unavailable.

## Checks still open for the team

- Choose a license.
- Read the cited papers and fill the prior-art matrix with the team's own notes.
- Apply the PostGIS migrations on a real server. They are written, and the API creates the same tables when `DATABASE_URL` connects. This environment has no Docker daemon, so they were not executed here. Without a database the API stays on the in-memory catalog and health reports that.
- Decide whether the local ODbL extract (Centar, produced by `scripts/prepare_skopje_osm.py`) may be redistributed. It is gitignored.
- Freeze weights before any holdout, and run the paired seeds the protocol describes.
- Do not describe the toy CSV as a city result.
