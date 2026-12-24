# API

Prefix `/api/v1`. Every response is a simulation. The process adds `X-Rescue-Grid-Mode: simulation`.

| Method | Path | Behavior |
| --- | --- | --- |
| GET | `/health` | Process up, dispatch disabled, `database.connected` and `database.backend` (`postgres` or `memory`) |
| GET | `/networks`, `/networks/{id}` | Metadata and GeoJSON |
| GET | `/networks/{id}/critical-edges` | Betweenness, labeled as graph analysis only |
| POST | `/networks/import` | Validate a prepared network. Negative capacity is rejected |
| GET, PATCH | `/scenarios/{id}` | Read or edit a draft. The body must carry the current `version` |
| POST | `/scenarios/{id}/incidents?version=` | Append a simulated incident |
| POST | `/scenarios/{id}/plans` | Run the exercise and store the first plan |
| GET | `/plans/{id}` | Plan plus validation |
| POST | `/runs` | `sync: true` finishes inside the request (200). Otherwise 202 and a live run |
| POST | `/runs/{id}/controls` | `pause`, `resume`, `step`, `cancel` on a live run |
| POST | `/runs/{id}/incidents` | Inject into a live run |
| GET | `/runs/{id}/metrics` | Metric list |
| GET | `/runs/{id}/export?reviewer_acknowledged=true` | Evidence package. Without the flag the call is 409 |
| POST | `/benchmarks` | Bounded toy or schematic comparison, at most 80 jobs |
| WS | `/runs/{id}/events` | Frames, then a terminal status |

`Idempotency-Key` on `POST /runs` returns the original run. Paths containing `dispatch` or `public-alert` are rejected with 403.

An injected closure looks like this:

```json
{
  "type": "road_closure",
  "edge_ids": ["e_as"],
  "effective_at_s": 120,
  "report_at_s": 120,
  "source": "scenario_generator",
  "confidence": 0.9,
  "simulation_only": true
}
```
