"""Summaries, paired contrasts and claim checks for one study table.

Claim text is filled from the rows. A claim is not marked supported when the
rows do not meet its stated condition.
"""

from __future__ import annotations

import statistics
from collections import defaultdict

from app.metrics.statistics import paired_bootstrap, percentile


def _num(value) -> float:
    if value is None or value == "":
        return float("nan")
    return float(value)


def _finite(values: list[float]) -> list[float]:
    return [value for value in values if value == value]


def summarize(rows: list[dict]) -> list[dict]:
    groups: dict[tuple, list[dict]] = defaultdict(list)
    for row in rows:
        groups[(row["block"], row["city"], row["family"], row["planner"], row["jitter"])].append(row)
    summary = []
    for key, items in sorted(groups.items()):
        block, city, family, planner, jitter = key
        service = _finite([_num(item["service_rate"]) for item in items])
        unserved = _finite([_num(item["unserved_people"]) for item in items])
        exposure = _finite([_num(item["exposure_person_min"]) for item in items])
        latency = _finite([_num(item["replanning_latency_p50_ms"]) for item in items])
        assisted = _finite([_num(item["assisted_service_rate"]) for item in items])
        summary.append(
            {
                "block": block,
                "city": city,
                "family": family,
                "planner": planner,
                "jitter": jitter,
                "n": len(items),
                "service_median": statistics.median(service) if service else None,
                "service_mean": statistics.fmean(service) if service else None,
                "unserved_median": statistics.median(unserved) if unserved else None,
                "unserved_p95": percentile(unserved, 95) if unserved else None,
                "exposure_median": statistics.median(exposure) if exposure else None,
                "latency_p50_median_ms": statistics.median(latency) if latency else None,
                "assisted_service_median": statistics.median(assisted) if assisted else None,
                "capacity_violations": sum(int(item["capacity_violations"]) for item in items),
                "rejected_plans": sum(int(item["rejected_plans"]) for item in items),
                "conservation_failures": sum(1 for item in items if not item["conservation_ok"]),
                "clearance_reached_fraction": statistics.fmean(
                    [float(item["clearance_reached"]) for item in items]
                ),
                "distinct_event_fingerprints": len({item["events_fingerprint"] for item in items}),
                "unmet_medical_median": _median_field(items, "unmet_medical_demand"),
                "medical_served_median": _median_field(items, "medical_served"),
                "medical_demand_median": _median_field(items, "medical_demand"),
                "diverted_people_median": _median_field(items, "diverted_people"),
                "critical_diverted_median": _median_field(items, "critical_diverted"),
                "resource_shortages_median": _median_field(items, "resource_shortages"),
                "overload_flags_median": _median_field(items, "overload_flags"),
                "suggestion_transfers_median": _median_field(items, "suggestion_transfers"),
                "hospital_utilization_max_median": _median_field(items, "hospital_utilization_max"),
            }
        )
    return summary


def _median_field(items: list[dict], key: str) -> float | None:
    values = _finite([_num(item[key]) for item in items if item.get(key) not in (None, "")])
    if not values:
        return None
    return statistics.median(values)


def paired_contrasts(
    rows: list[dict],
    *,
    block: str,
    reference: str,
    baselines: list[str],
    metrics: list[str],
    iterations: int,
    bootstrap_seed: int,
) -> list[dict]:
    """Difference is reference minus baseline, paired on city, family, seed and jitter."""
    selected = [row for row in rows if row["block"] == block]
    index: dict[tuple, dict] = {}
    for row in selected:
        index[(row["city"], row["family"], row["seed"], row["jitter"], row["planner"])] = row
    contrasts = []
    keys = sorted({(row["city"], row["family"], row["jitter"]) for row in selected})
    for city, family, jitter in keys:
        seeds = sorted({row["seed"] for row in selected if (row["city"], row["family"], row["jitter"]) == (city, family, jitter)})
        for baseline in baselines:
            for metric in metrics:
                differences = []
                used = []
                for seed in seeds:
                    left = index.get((city, family, seed, jitter, reference))
                    right = index.get((city, family, seed, jitter, baseline))
                    if left is None or right is None:
                        continue
                    if left["events_fingerprint"] != right["events_fingerprint"]:
                        continue
                    differences.append(_num(left[metric]) - _num(right[metric]))
                    used.append(seed)
                if not differences or any(value != value for value in differences):
                    continue
                report = paired_bootstrap(differences, iterations=iterations, seed=bootstrap_seed)
                contrasts.append(
                    {
                        "block": block,
                        "city": city,
                        "family": family,
                        "jitter": jitter,
                        "reference": reference,
                        "baseline": baseline,
                        "metric": metric,
                        "seeds": used,
                        **report,
                    }
                )
    return contrasts


def _cell(summary: list[dict], **wanted) -> dict | None:
    for row in summary:
        if all(row.get(key) == value for key, value in wanted.items()):
            return row
    return None


def _rows(rows: list[dict], **wanted) -> list[dict]:
    return [row for row in rows if all(row.get(key) == value for key, value in wanted.items())]


def evaluate_claims(rows: list[dict], summary: list[dict], package: str = "experiments/results/toy_paired_v1") -> list[dict]:
    """Fixed claim ids. Status and the measured sentence come from this study."""
    claims = [
        {
            "claim_id": "C0",
            "claim": "The prototype does not send alerts or dispatch resources.",
            "comparison": "Code inspection",
            "scenario": "n/a",
            "evidence": "backend/tests/test_api.py::test_health_and_dispatch_block",
            "status": "supported_by_test",
            "result": "The dispatch path returns 403. This study does not re-check it.",
            "limitations": "Local process only.",
        }
    ]
    s01_ahea = _rows(rows, block="paired", family="S01", planner="ahea", jitter=False)
    s01_b1 = _rows(rows, block="paired", family="S01", planner="b1", jitter=False)
    paired_ok = False
    if s01_ahea and s01_b1:
        by_seed_a = {row["seed"]: row for row in s01_ahea}
        by_seed_b = {row["seed"]: row for row in s01_b1}
        shared = sorted(set(by_seed_a) & set(by_seed_b))
        paired_ok = bool(shared) and all(
            by_seed_a[seed]["events_fingerprint"] == by_seed_b[seed]["events_fingerprint"]
            and float(by_seed_a[seed]["unserved_people"]) < float(by_seed_b[seed]["unserved_people"])
            and float(by_seed_a[seed]["late_arrived"] or 0) > 0
            and float(by_seed_b[seed]["late_arrived"] or 0) == 0
            for seed in shared
        )
        a_med = _cell(summary, block="paired", family="S01", planner="ahea", jitter=False)
        b_med = _cell(summary, block="paired", family="S01", planner="b1", jitter=False)
        result = (
            f"On {len(shared)} paired seeds, AHEA median unserved "
            f"{a_med['unserved_median'] if a_med else 'n/a'}; B1 median unserved "
            f"{b_med['unserved_median'] if b_med else 'n/a'}."
        )
    else:
        result = "S01 paired rows were not in this study."
    claims.append(
        {
            "claim_id": "C1",
            "claim": "On toy S01, AHEA leaves fewer people unserved than B1 and still serves the late group.",
            "comparison": "AHEA vs B1",
            "scenario": "toy S01, jitter off",
            "evidence": f"{package}/runs.csv",
            "status": "supported_on_this_sample" if paired_ok else "not_supported",
            "result": result,
            "limitations": "Toy graph. B2 can match AHEA. Not a city result.",
        }
    )

    abl_a = _rows(rows, block="ablation", family="S06", planner="ahea")
    abl_u = _rows(rows, block="ablation", family="S06", planner="ahea_no_uncertainty")
    uncertainty_ok = False
    if abl_a and abl_u:
        left = {row["seed"]: row for row in abl_a}
        right = {row["seed"]: row for row in abl_u}
        shared = sorted(set(left) & set(right))
        uncertainty_ok = bool(shared) and all(
            float(left[seed]["late_arrived"] or 0) > float(right[seed]["late_arrived"] or 0)
            for seed in shared
        )
        result = (
            f"Late arrivals, median AHEA {statistics.median(float(row['late_arrived'] or 0) for row in abl_a)}; "
            f"without the uncertainty penalty {statistics.median(float(row['late_arrived'] or 0) for row in abl_u)}."
        )
    else:
        result = "S06 ablation rows were not in this study."
    claims.append(
        {
            "claim_id": "C2",
            "claim": "Dropping the uncertainty penalty on S06 leaves the late group unserved.",
            "comparison": "AHEA vs ahea_no_uncertainty",
            "scenario": "toy S06",
            "evidence": f"{package}/ablations.csv",
            "status": "supported_on_this_sample" if uncertainty_ok else "not_supported",
            "result": result,
            "limitations": "One contradictory-report rule. Not a sensor study.",
        }
    )

    acc_a = _rows(rows, block="ablation", family="S07", planner="ahea")
    acc_b = _rows(rows, block="ablation", family="S07", planner="ahea_no_access")
    access_ok = False
    if acc_a and acc_b:
        access_ok = all(float(row["assisted_arrived"] or 0) > 0 and int(row["rejected_plans"]) == 0 for row in acc_a) and all(
            float(row["assisted_arrived"] or 0) == 0 and int(row["rejected_plans"]) > 0 for row in acc_b
        )
        result = (
            f"Assisted arrivals {statistics.median(float(row['assisted_arrived'] or 0) for row in acc_a)} with AHEA "
            f"and {statistics.median(float(row['assisted_arrived'] or 0) for row in acc_b)} when the planner ignores accessible places."
        )
    else:
        result = "S07 ablation rows were not in this study."
    claims.append(
        {
            "claim_id": "C3",
            "claim": "A plan that ignores accessible shelter places is rejected, and those people do not arrive.",
            "comparison": "AHEA vs ahea_no_access",
            "scenario": "toy S07",
            "evidence": f"{package}/ablations.csv",
            "status": "supported_on_this_sample" if access_ok else "not_supported",
            "result": result,
            "limitations": "Single synthetic access grid. Not a study with affected communities.",
        }
    )

    latency_rows = [
        row
        for row in summary
        if row["block"] == "paired" and row["jitter"] is False and row["family"] != "S00" and row["planner"] in {"ahea", "b4"}
    ]
    families = sorted({row["family"] for row in latency_rows})
    faster = []
    service_gap = []
    for family in families:
        ahea = _cell(summary, block="paired", family=family, planner="ahea", jitter=False)
        base = _cell(summary, block="paired", family=family, planner="b4", jitter=False)
        if not ahea or not base or not base["latency_p50_median_ms"]:
            continue
        faster.append(ahea["latency_p50_median_ms"] <= 0.8 * base["latency_p50_median_ms"])
        service_gap.append(abs(ahea["service_median"] - base["service_median"]) <= 0.02)
    latency_ok = bool(faster) and all(faster) and all(service_gap)
    claims.append(
        {
            "claim_id": "C4",
            "claim": "Median replanning latency is at least 20 percent lower than B4 with at most 2 percentage points less service.",
            "comparison": "AHEA vs B4",
            "scenario": "paired toy families other than S00",
            "evidence": f"{package}/summary.csv",
            "status": "supported_on_this_sample" if latency_ok else "not_supported",
            "result": (
                "The 20 percent latency target is not met on this sample."
                if not latency_ok
                else "The latency and service conditions hold on this sample."
            ),
            "limitations": "Latencies are wall-clock milliseconds on a toy graph. They are not a reproducible outcome and not a field timing.",
        }
    )

    skopje = _rows(rows, block="skopje_schematic", family="S02", planner="ahea", seed=1)
    skopje_ok = bool(skopje) and float(skopje[0]["service_rate"]) == 1.0 and int(skopje[0]["rejected_plans"]) == 0
    claims.append(
        {
            "claim_id": "C5",
            "claim": "Schematic Skopje S02 seed 1 clears the synthetic population under AHEA.",
            "comparison": "AHEA on the schematic",
            "scenario": "skopje S02 seed 1",
            "evidence": f"{package}/runs.csv",
            "status": "supported_on_this_sample" if skopje_ok else "not_supported",
            "result": (
                f"Service rate {skopje[0]['service_rate']}, unserved {skopje[0]['unserved_people']}, "
                f"rejected plans {skopje[0]['rejected_plans']}."
                if skopje
                else "Skopje S02 was not in this study."
            ),
            "limitations": "Schematic network. An alternate bridge remains open. Not a real-city result.",
        }
    )
    claims.extend(_medical_claims(rows, package))
    return claims


def _match(rows: list[dict], family: str, check) -> tuple[bool, str]:
    selected = _rows(rows, block="medical", family=family)
    if not selected:
        return False, f"{family} was not in this study."
    ok = all(check(row) for row in selected)
    return ok, ""


def _medical_claims(rows: list[dict], package: str) -> list[dict]:
    m01_ok, m01_missing = _match(
        rows,
        "M01",
        lambda row: float(row["unmet_medical_demand"]) == 0
        and float(row["critical_diverted"]) == 3
        and float(row["medical_demand"]) == 9
        and row["medical_valid"] in (True, "True", "true")
        and float(row["resource_shortages"]) == 0,
    )
    m01_cell = _rows(rows, block="medical", family="M01")
    m02_ok, _ = _match(
        rows,
        "M02",
        lambda row: float(row["medical_demand"]) == 10
        and float(row["medical_served"]) == 6
        and float(row["unmet_medical_demand"]) == 4
        and float(row["overload_flags"]) == 2
        and row["medical_valid"] in (True, "True", "true"),
    )
    m02_cell = _rows(rows, block="medical", family="M02")
    m03_ok, _ = _match(
        rows,
        "M03",
        lambda row: float(row["medical_demand"]) == 28
        and float(row["medical_served"]) == 20
        and float(row["unmet_medical_demand"]) == 8
        and float(row["resource_shortages"]) >= 1
        and float(row["suggestion_transfers"]) >= 1
        and float(row["overload_flags"]) == 2
        and row["medical_valid"] in (True, "True", "true"),
    )
    m03_cell = _rows(rows, block="medical", family="M03")

    def measured(selected: list[dict], keys: list[str], missing: str) -> str:
        if not selected:
            return missing
        parts = []
        for key in keys:
            values = [float(row[key]) for row in selected]
            parts.append(f"{key} {statistics.median(values)}")
        return f"On {len(selected)} runs, " + ", ".join(parts) + "."

    return [
        {
            "claim_id": "C6",
            "claim": "When the nearer hospital ICU fails and the failure is reported, critical aggregates are diverted and nobody in the medical case is left unplaced.",
            "comparison": "M01 reported ICU failure",
            "scenario": "toy M01 on quiet S00 roads",
            "evidence": f"{package}/medical.csv",
            "status": "supported_on_this_sample" if m01_ok else "not_supported",
            "result": measured(
                m01_cell,
                ["unmet_medical_demand", "critical_diverted", "medical_demand"],
                m01_missing,
            ),
            "limitations": "Two synthetic clinics on the toy graph. Diversion restarts at the origin. Not a hospital operations result.",
        },
        {
            "claim_id": "C7",
            "claim": "When casualties exceed open beds, the excess is unmet and the validator does not accept an over-assignment.",
            "comparison": "M02 six beds, ten people",
            "scenario": "toy M02 on quiet S00 roads",
            "evidence": f"{package}/medical.csv",
            "status": "supported_on_this_sample" if m02_ok else "not_supported",
            "result": measured(
                m02_cell,
                ["medical_demand", "medical_served", "unmet_medical_demand", "overload_flags"],
                "M02 was not in this study.",
            ),
            "limitations": "The spill from the nearer clinic is labeled diverted because that clinic is the shortest path, not because it failed.",
        },
        {
            "claim_id": "C8",
            "claim": "A reported casualty surge above open beds leaves the overflow unmet, raises an overload flag, and records a stock suggestion that is not a shipment.",
            "comparison": "M03 base 4 plus a reported surge of 24",
            "scenario": "toy M03 on quiet S00 roads",
            "evidence": f"{package}/medical.csv",
            "status": "supported_on_this_sample" if m03_ok else "not_supported",
            "result": measured(
                m03_cell,
                ["medical_demand", "medical_served", "unmet_medical_demand", "resource_shortages", "suggestion_transfers"],
                "M03 was not in this study.",
            ),
            "limitations": "The suggestion moves synthetic blood units on paper. The medical clock does not execute it. Not a count of real injuries.",
        },
    ]
