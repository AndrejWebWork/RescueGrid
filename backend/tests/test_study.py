"""Evidence summaries stay deterministic and do not invent SUMO numbers."""

from app.metrics.benchmark import events_fingerprint, run_benchmark, scenario_for
from app.metrics.statistics import paired_bootstrap
from app.metrics.study import evaluate_claims, summarize
from app.simulation.sumo_adapter import SumoAdapter


def test_bootstrap_interval_repeats_for_the_same_seed():
    sample = [1.0, 2.0, 4.0, 8.0]
    first = paired_bootstrap(sample, iterations=200, seed=7)
    second = paired_bootstrap(sample, iterations=200, seed=7)
    assert first == second
    assert first["ci95_low"] <= first["median"] <= first["ci95_high"]


def test_jitter_off_shares_one_event_fingerprint():
    first, _ = scenario_for("S01", 1, jitter=False, city="toy")
    second, _ = scenario_for("S01", 30, jitter=False, city="toy")
    assert events_fingerprint(first) == events_fingerprint(second)
    shifted, _ = scenario_for("S01", 1, jitter=True, city="toy")
    assert events_fingerprint(shifted) != events_fingerprint(first)


def test_paired_planners_share_the_fingerprint_and_conserve():
    rows = run_benchmark(families=["S00"], planners=["b1", "ahea"], seeds=[1, 2], jitter=False, block="paired")
    assert len({row["events_fingerprint"] for row in rows}) == 1
    assert all(row["conservation_ok"] for row in rows)
    summary = summarize(rows)
    assert all(row["n"] == 2 for row in summary)


def test_sumo_crosscheck_does_not_invent_metrics():
    record = SumoAdapter().crosscheck(scenario_id="toy-s00-s1", flow_metrics={"service_rate": 1.0, "clearance_s": 60})
    assert record["status"] == "not_run"
    assert record["sumo_metrics"] is None
    assert record["flow_metrics_for_comparison"]["service_rate"] == 1.0
    assert "exposure_person_min" in record["not_comparable"]


def test_latency_claim_is_not_supported_when_times_match():
    rows = []
    for planner, latency in (("ahea", 3.0), ("b1", 3.0), ("b4", 3.0)):
        rows.append(
            {
                "block": "paired",
                "city": "toy",
                "family": "S01",
                "planner": planner,
                "jitter": False,
                "seed": 1,
                "unserved_people": 50 if planner == "ahea" else 100,
                "late_arrived": 50 if planner == "ahea" else 0,
                "events_fingerprint": "same",
                "service_rate": 0.5,
                "rejected_plans": 0,
                "assisted_arrived": "",
                "conservation_ok": True,
                "capacity_violations": 0,
                "clearance_reached": 0,
                "assisted_service_rate": 1,
                "exposure_person_min": 0,
                "replanning_latency_p50_ms": latency,
            }
        )
    summary = summarize(rows)
    claims = {item["claim_id"]: item for item in evaluate_claims(rows, summary)}
    assert claims["C4"]["status"] == "not_supported"
    assert claims["C1"]["status"] == "supported_on_this_sample"
    assert claims["C6"]["status"] == "not_supported"
    assert claims["C7"]["status"] == "not_supported"
    assert claims["C8"]["status"] == "not_supported"


def test_medical_families_support_only_their_own_claims():
    rows = run_benchmark(families=["M01", "M02", "M03"], planners=["ahea"], seeds=[1], block="medical")
    assert len(rows) == 3
    assert all(row["conservation_ok"] for row in rows)
    assert all(row["service_rate"] == 1.0 for row in rows)
    by_family = {row["family"]: row for row in rows}
    assert by_family["M01"]["critical_diverted"] == 3
    assert by_family["M01"]["unmet_medical_demand"] == 0
    assert by_family["M02"]["unmet_medical_demand"] == 4
    assert by_family["M03"]["medical_demand"] == 28
    assert by_family["M03"]["suggestion_transfers"] == 1
    claims = {item["claim_id"]: item for item in evaluate_claims(rows, summarize(rows))}
    assert claims["C6"]["status"] == "supported_on_this_sample"
    assert claims["C7"]["status"] == "supported_on_this_sample"
    assert claims["C8"]["status"] == "supported_on_this_sample"
