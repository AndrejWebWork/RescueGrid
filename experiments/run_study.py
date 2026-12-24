"""Reproduce the evidence package from a config file.

    python3 experiments/run_study.py experiments/configs/toy_paired.json

The package is written under experiments/results/<name>/. Numbers are computed
by the flow simulator. The SUMO file records that no SUMO run was produced.
"""

from __future__ import annotations

import csv
import hashlib
import importlib.metadata
import json
import platform
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))

from app.metrics.benchmark import ROW_FIELDS, run_benchmark  # noqa: E402
from app.metrics.definitions import METRIC_DEFINITIONS  # noqa: E402
from app.metrics.study import evaluate_claims, paired_contrasts, summarize  # noqa: E402
from app.simulation.sumo_adapter import SumoAdapter  # noqa: E402


def _write_csv(path: Path, rows: list[dict], fields: list[str] | None = None) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    if not rows:
        path.write_text("", encoding="utf-8")
        return
    names = fields or list(rows[0].keys())
    with path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=names, extrasaction="ignore")
        writer.writeheader()
        writer.writerows(rows)


def _chart(summary: list[dict]) -> str:
    rows = [row for row in summary if row["block"] == "paired" and row["jitter"] is False]
    families = sorted({row["family"] for row in rows})
    planners = ["b1", "b2", "b3", "b4", "ahea"]
    colors = {"b1": "#8aa0b8", "b2": "#79b8ff", "b3": "#f0b429", "b4": "#c9a227", "ahea": "#3ecf8e"}
    width, height = 920, 380
    left, top, plot_h = 48, 36, 280
    group_w = (width - 80) / max(1, len(families))
    bar_w = group_w / (len(planners) + 1)
    peak = max((row["unserved_median"] or 0) for row in rows) or 1
    parts = [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" role="img">',
        '<rect width="100%" height="100%" fill="#101820"/>',
        '<text x="48" y="24" fill="#f4f7fb" font-family="sans-serif" font-size="16">Median unserved people, paired toy seeds, jitter off</text>',
    ]
    for index, family in enumerate(families):
        for slot, planner in enumerate(planners):
            match = next((row for row in rows if row["family"] == family and row["planner"] == planner), None)
            value = 0 if match is None or match["unserved_median"] is None else match["unserved_median"]
            bar_h = plot_h * value / peak
            x = left + index * group_w + slot * bar_w
            y = top + plot_h - bar_h
            parts.append(
                f'<rect x="{x:.1f}" y="{y:.1f}" width="{bar_w - 2:.1f}" height="{bar_h:.1f}" fill="{colors[planner]}"/>'
            )
        parts.append(
            f'<text x="{left + index * group_w:.1f}" y="{top + plot_h + 18}" fill="#c5d2e0" font-size="11" font-family="sans-serif">{family}</text>'
        )
    legend = " ".join(f"{name}" for name in planners)
    parts.append(f'<text x="48" y="{height - 16}" fill="#c5d2e0" font-size="12" font-family="sans-serif">{legend}</text>')
    parts.append("</svg>")
    return "\n".join(parts)


def _medical_chart(summary: list[dict]) -> str:
    rows = [row for row in summary if row["block"] == "medical"]
    families = ["M01", "M02", "M03"]
    width, height = 640, 280
    left, top, plot_h = 48, 36, 180
    peak = max((row.get("unmet_medical_median") or 0) for row in rows) or 1
    group_w = (width - 96) / len(families)
    parts = [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" role="img">',
        '<rect width="100%" height="100%" fill="#101820"/>',
        '<text x="48" y="24" fill="#f4f7fb" font-family="sans-serif" font-size="16">Unmet medical demand, synthetic cases, median</text>',
    ]
    for index, family in enumerate(families):
        match = next((row for row in rows if row["family"] == family), None)
        value = 0 if match is None or match.get("unmet_medical_median") is None else match["unmet_medical_median"]
        bar_h = plot_h * value / peak
        x = left + index * group_w
        y = top + plot_h - bar_h
        parts.append(f'<rect x="{x:.1f}" y="{y:.1f}" width="{group_w - 16:.1f}" height="{bar_h:.1f}" fill="#e15a4a"/>')
        parts.append(
            f'<text x="{x:.1f}" y="{top + plot_h + 20}" fill="#c5d2e0" font-size="12" font-family="sans-serif">{family}: {value:g}</text>'
        )
    parts.append(
        '<text x="48" y="260" fill="#c5d2e0" font-size="12" font-family="sans-serif">People in the medical case, not the evacuation population. Not a clinical count.</text>'
    )
    parts.append("</svg>")
    return "\n".join(parts)


def _environment(config_path: Path, config_bytes: bytes) -> dict:
    packages = {}
    for name in ("ortools", "numpy", "pydantic", "networkx", "fastapi"):
        try:
            packages[name] = importlib.metadata.version(name)
        except importlib.metadata.PackageNotFoundError:
            packages[name] = "not installed"
    try:
        commit = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=ROOT, text=True).strip()
    except (subprocess.CalledProcessError, FileNotFoundError):
        commit = "unknown"
    return {
        "generated_at_utc": datetime.now(timezone.utc).isoformat(),
        "python": sys.version.split()[0],
        "platform": platform.platform(),
        "packages": packages,
        "git_commit_at_start": commit,
        "config_path": str(config_path.relative_to(ROOT)),
        "config_sha256": hashlib.sha256(config_bytes).hexdigest(),
        "command": f"python3 experiments/run_study.py {config_path.relative_to(ROOT)}",
    }


def main() -> None:
    if len(sys.argv) != 2:
        raise SystemExit("Usage: python3 experiments/run_study.py experiments/configs/toy_paired.json")
    config_path = Path(sys.argv[1])
    if not config_path.is_absolute():
        config_path = ROOT / config_path
    config_bytes = config_path.read_bytes()
    config = json.loads(config_bytes)
    rows: list[dict] = []
    for block in config["blocks"]:
        rows.extend(
            run_benchmark(
                families=block["families"],
                planners=block["planners"],
                seeds=block["seeds"],
                jitter=bool(block["jitter"]),
                city=block["city"],
                block=block["id"],
            )
        )
    summary = summarize(rows)
    boot = config["bootstrap"]
    contrasts = paired_contrasts(
        rows,
        block=boot["block"],
        reference=boot["reference"],
        baselines=boot["baselines"],
        metrics=boot["metrics"],
        iterations=boot["iterations"],
        bootstrap_seed=boot["seed"],
    )
    package = f"experiments/results/{config['name']}"
    claims = evaluate_claims(rows, summary, package=package)
    adapter = SumoAdapter()
    example = next(row for row in rows if row["block"] == "paired" and row["family"] == "S01" and row["planner"] == "ahea" and row["seed"] == 1)
    sumo = adapter.crosscheck(scenario_id=example["scenario_id"], flow_metrics=example)

    out = ROOT / "experiments" / "results" / config["name"]
    out.mkdir(parents=True, exist_ok=True)
    (out / "config.json").write_text(json.dumps(config, indent=2) + "\n", encoding="utf-8")
    _write_csv(out / "runs.csv", rows, ROW_FIELDS)
    _write_csv(out / "summary.csv", summary)
    _write_csv(out / "ablations.csv", [row for row in rows if row["block"] == "ablation"], ROW_FIELDS)
    (out / "paired_bootstrap.json").write_text(json.dumps(contrasts, indent=2) + "\n", encoding="utf-8")
    (out / "charts").mkdir(exist_ok=True)
    (out / "charts" / "unserved_median.svg").write_text(_chart(summary), encoding="utf-8")
    (out / "charts" / "medical_unmet.svg").write_text(_medical_chart(summary), encoding="utf-8")
    _write_csv(out / "medical.csv", [row for row in rows if row["block"] == "medical"], ROW_FIELDS)
    (out / "sumo_crosscheck.json").write_text(json.dumps(sumo, indent=2) + "\n", encoding="utf-8")
    manifest = {
        "name": config["name"],
        "simulation_only": True,
        "sample_size_note": config["sample_size_note"],
        "metric_definitions": METRIC_DEFINITIONS,
        "environment": _environment(config_path, config_bytes),
        "runs": len(rows),
        "conservation_failures": sum(1 for row in rows if not row["conservation_ok"]),
        "capacity_violations": sum(int(row["capacity_violations"]) for row in rows),
        "claims": claims,
        "sumo_status": sumo["status"],
        "disclaimer": (
            "Simulated outcomes under stated assumptions. Not a prediction of injuries, "
            "deaths, or real evacuation performance."
        ),
    }
    (out / "manifest.json").write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    _write_csv(out / "claims.csv", claims)

    seed1 = [row for row in rows if row["block"] == "paired" and row["seed"] == 1 and row["family"] in {"S00", "S01", "S03", "S06", "S07", "S08"}]
    _write_csv(ROOT / "experiments" / "results" / "toy_seed1.csv", seed1, ROW_FIELDS)
    ablation_seed1 = [row for row in rows if row["block"] == "ablation" and row["seed"] == 1 and row["planner"] in {"ahea", "ahea_no_repair", "ahea_no_uncertainty", "ahea_no_access", "b4"} and row["family"] in {"S01", "S06", "S07"}]
    # Keep the historical one-seed slice focused on the contrasts the old file reported.
    focused = [
        row
        for row in ablation_seed1
        if (row["family"] == "S01" and row["planner"] in {"ahea", "ahea_no_repair", "b4"})
        or (row["family"] == "S06" and row["planner"] in {"ahea", "ahea_no_uncertainty"})
        or (row["family"] == "S07" and row["planner"] in {"ahea", "ahea_no_access"})
    ]
    _write_csv(ROOT / "experiments" / "results" / "ablations_seed1.csv", focused, ROW_FIELDS)
    medical_seed1 = [row for row in rows if row["block"] == "medical" and row["seed"] == 1]
    _write_csv(ROOT / "experiments" / "results" / "medical_seed1.csv", medical_seed1, ROW_FIELDS)
    matrix = ROOT / "docs" / "eureka" / "claim-evidence-matrix.csv"
    _write_csv(
        matrix,
        [
            {
                "claim_id": claim["claim_id"],
                "claim": claim["claim"],
                "comparison": claim["comparison"],
                "scenario": claim["scenario"],
                "evidence": claim["evidence"],
                "status": claim["status"],
                "result": claim["result"],
                "limitations": claim["limitations"],
            }
            for claim in claims
        ],
    )
    print(f"runs={len(rows)} claims={[claim['claim_id'] + ':' + claim['status'] for claim in claims]}")
    print(out)


if __name__ == "__main__":
    main()
