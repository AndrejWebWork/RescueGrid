"""Write a recorded Command Center replay and the toy benchmark table."""

from __future__ import annotations

import csv
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))

from app.ingestion.scenarios import build_skopje_scenario  # noqa: E402
from app.ingestion.skopje import build_skopje_network  # noqa: E402
from app.metrics.benchmark import run_benchmark  # noqa: E402
from app.simulation.engine import FlowSimulation  # noqa: E402
from app.store import STORE  # noqa: E402


def geojson(network):
    features = []
    for edge in network.edges:
        features.append(
            {
                "type": "Feature",
                "geometry": {"type": "LineString", "coordinates": [list(point) for point in edge.geometry]},
                "properties": {
                    "id": edge.id,
                    "name": edge.name,
                    "kind": "road",
                    "bridge": edge.bridge,
                    "failure_domain": edge.failure_domain,
                },
            }
        )
    for node in network.nodes:
        features.append(
            {
                "type": "Feature",
                "geometry": {"type": "Point", "coordinates": [node.lon, node.lat]},
                "properties": {"id": node.id, "name": node.name, "kind": node.kind},
            }
        )
    return {"type": "FeatureCollection", "features": features}


def main() -> None:
    network = build_skopje_network()
    scenario = build_skopje_scenario("S02", seed=1)
    result = FlowSimulation(network, scenario, "ahea").run()
    summaries = [
        {
            "id": item.id,
            "name": item.name,
            "family": item.family,
            "network_id": item.network_id,
            "seed": item.seed,
            "horizon_s": item.horizon_s,
            "tick_s": item.tick_s,
            "people": sum(group.count for group in item.groups),
            "description": item.description,
            "version": item.version,
            "content_hash": item.content_hash,
        }
        for item in STORE.scenarios.values()
        if item.id == scenario.id
    ]
    payload = {
        "simulation_only": True,
        "recorded": True,
        "note": "Recorded from the Python discrete-time engine. This file does not recompute plans.",
        "scenarios": summaries,
        "scenario": scenario.model_dump(mode="json"),
        "network": {"limitations": network.limitations},
        "geojson": geojson(network),
        "run": {
            "id": result.run_id,
            "status": "completed",
            "scenario_id": result.scenario_id,
            "planner": result.planner,
            "frames": [frame.model_dump(mode="json") for frame in result.frames],
            "plans": [plan.model_dump(mode="json") for plan in result.plans],
            "metrics": [point.model_dump(mode="json") for point in result.metrics],
            "final": result.final,
            "scenario_hash": result.scenario_hash,
            "seed": result.seed,
            "conservation_ok": result.conservation_ok,
        },
    }
    target = ROOT / "frontend" / "public" / "fixtures" / "replay.json"
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(json.dumps(payload), encoding="utf-8")
    rows = run_benchmark(
        families=["S00", "S01", "S03", "S06", "S07", "S08"],
        planners=["b1", "b2", "b3", "b4", "ahea"],
        seeds=[1],
        city="toy",
    )
    out = ROOT / "experiments" / "results" / "toy_seed1.csv"
    out.parent.mkdir(parents=True, exist_ok=True)
    with out.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(rows[0].keys()))
        writer.writeheader()
        writer.writerows(rows)
    print(f"replay {target} bytes={target.stat().st_size}")
    print(f"benchmark rows={len(rows)} -> {out}")


if __name__ == "__main__":
    main()
