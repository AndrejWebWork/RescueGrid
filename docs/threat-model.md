# Threat model

The prototype is a single-user local exercise. The assets are the scenario files and the evidence packages, not personal data.

| Threat | What the prototype does |
| --- | --- |
| Someone treats a plan as an order | Persistent banner, synthetic shelter labels, export acknowledgement, assumptions on every plan |
| A caller asks the API to alert or dispatch | Those paths return 403 and there is no client for them |
| Identifiable locations are uploaded | The bundled data is aggregate and synthetic. Import still accepts a network geometry; operators must not load personal records |
| A stale editor overwrites a scenario | PATCH and incident append require the current version and return 409 |
| A run is submitted twice | Idempotency key |
| A huge job exhausts the laptop | Tick, population and benchmark caps; per-process request cap |
| Contradictory reports are silently trusted | The snapshot flags them and does not treat the edge as a verified closure |
| The database is reachable on a shared network | Compose publishes Postgres and the API on 127.0.0.1 only. The password is a development default |

Out of scope: multi-user authorization, TLS termination, and any connection to a real emergency platform. Those belong to a later review if the work ever leaves the lab, which this prototype does not do.
