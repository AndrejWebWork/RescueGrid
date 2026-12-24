"""One-seed ablations. Output is computed, not transcribed."""

from __future__ import annotations

import csv
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))

from app.ingestion.scenarios import build_access_scenario, build_toy_scenario  # noqa: E402
from app.ingestion.toy import build_access_network, build_toy_network  # noqa: E402
from app.simulation.engine import FlowSimulation  # noqa: E402

CASES = [
    ("S01", "ahea", build_toy_scenario, build_toy_network),
    ("S01", "ahea_no_repair", build_toy_scenario, build_toy_network),
    ("S01", "b4", build_toy_scenario, build_toy_network),
    ("S06", "ahea", build_toy_scenario, build_toy_network),
    ("S06", "ahea_no_uncertainty", build_toy_scenario, build_toy_network),
    ("S07", "ahea", build_access_scenario, build_access_network),
    ("S07", "ahea_no_access", build_access_scenario, build_access_network),
]


def main() -> None:
    rows = []
    for family, planner, scenario_fn, network_fn in CASES:
        scenario = scenario_fn() if family == "S07" else scenario_fn(family, seed=1)
        result = FlowSimulation(network_fn(), scenario, planner).run()
        metrics = {point.name: point.value for point in result.metrics}
        assisted = result.final["by_group"].get("assisted", {})
        late = result.final["by_group"].get("late", {})
        rows.append(
            {
                "family": family,
                "planner": planner,
                "service_rate": metrics["service_rate"],
                "unserved_people": metrics["unserved_people"],
                "rejected_plans": metrics["rejected_plans"],
                "validated_plans": metrics["validated_plans"],
                "late_arrived": late.get("arrived", ""),
                "assisted_arrived": assisted.get("arrived", ""),
                "simulation_only": True,
            }
        )
    out = ROOT / "experiments" / "results" / "ablations_seed1.csv"
    with out.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(rows[0].keys()))
        writer.writeheader()
        writer.writerows(rows)
    print(out)


if __name__ == "__main__":
    main()
