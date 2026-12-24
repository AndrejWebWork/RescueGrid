# Architecture

The process is one FastAPI service and a React command center. A run is a single discrete-time simulation in that process. There is no separate worker deployment.

```
schematic or imported network
        │
        ▼
in-memory catalog  ──when PostGIS answers──►  PostgreSQL / PostGIS
        │
        ▼
FastAPI  /api/v1
        │
        ├── planners (same PlanRequest)
        │     ├── independent: B1, B2
        │     └── joint CP-SAT: B3, B4, AHEA
        ▼
independent validator
        │
        ▼
flow simulator  (physical world ≠ reported snapshot)
        │
        ▼
frames, metrics, evidence package
```

Decisions that the code actually follows:

- The planner receives incidents only after `report_at_s`. The simulator applies them at `effective_at_s`.
- A closure removes a cohort from the link and places it on the upstream node. The cohort does not finish the crossing.
- Joint plans are adopted only when the validator accepts them. Independent baselines and the accessibility ablation may be executed physically while the report stays `valid: false`.
- Plan ids, scenario hashes and solver status are stored on the result. The memory catalog is the default because the demo must run with no database. See `docs/decisions/0001-memory-catalog.md`.

Future modules (fleet, hazard forecasts, relief stocks, live integration) raise a refusal instead of returning a fake plan. The SUMO adapter does the same when TraCI is absent.
