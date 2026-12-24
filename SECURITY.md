# Security

RESCUE GRID is a local research simulator.

- The API binds to 127.0.0.1 unless `RESCUE_BIND` is set for a container.
- There is no login in the prototype. Do not expose it on a public network.
- Routes whose path contains `dispatch`, `public-alert`, `notify-public` or `traffic-signal` return 403.
- Incident payloads must set `simulation_only` to true.
- Population is synthetic and aggregated. Do not load identifiable people or individual accessibility records.
- Evidence export requires an explicit reviewer acknowledgement.
- Request rate is capped per process. Horizons are capped at 120 ticks and synchronous jobs at 80.
- The Compose database password is a local development default. It is not a production credential.

See `docs/threat-model.md`.
