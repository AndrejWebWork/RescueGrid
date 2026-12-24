"""Print the toy benchmark table. It does not invent missing cells."""

from __future__ import annotations

import csv
import sys
from pathlib import Path


def main() -> None:
    path = Path(sys.argv[1] if len(sys.argv) > 1 else "experiments/results/toy_seed1.csv")
    with path.open(encoding="utf-8") as handle:
        rows = list(csv.DictReader(handle))
    print(f"Source: {path}")
    print("Toy or schematic measurements only. One seed is not a holdout study.")
    print()
    print("| Family | Planner | Service | Unserved | Rejected plans | p50 replan ms |")
    print("| --- | --- | --- | --- | --- | --- |")
    for row in rows:
        latency = row.get("replanning_latency_p50_ms", "")
        print(
            f"| {row['family']} | {row['planner']} | {float(row['service_rate']):.2f} | "
            f"{row['unserved_people']} | {row['rejected_plans']} | {latency} |"
        )


if __name__ == "__main__":
    main()
