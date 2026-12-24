"""Benchmark runner. Numbers come from the flow simulator; nothing here is filled in by hand."""

from __future__ import annotations

from app.domain.medical import MedicalCase, Severity
from app.domain.models import Scenario, canonical_hash
from app.ingestion.scenarios import build_access_scenario, build_skopje_scenario, build_toy_scenario
from app.ingestion.skopje import build_skopje_network
from app.ingestion.toy import build_access_network, build_toy_network
from app.medical.cases import medical_case_for
from app.simulation.engine import FlowSimulation, SimulationResult
from app.simulation.medical import MedicalResult, run_medical

OVERLOADS = {"road_over", "shelter_over", "accessible_over", "seat_over"}

ROW_FIELDS = [
    "block",
    "city",
    "family",
    "seed",
    "jitter",
    "planner",
    "scenario_id",
    "scenario_hash",
    "events_fingerprint",
    "service_rate",
    "unserved_people",
    "arrived_people",
    "exposure_person_min",
    "queue_person_min",
    "peak_waiting",
    "assisted_service_rate",
    "assisted_arrived",
    "late_arrived",
    "replanning_latency_p50_ms",
    "replanning_latency_p95_ms",
    "validated_plans",
    "rejected_plans",
    "capacity_violations",
    "plan_churn_fraction",
    "time_to_90_s",
    "time_to_95_s",
    "clearance_s",
    "time_to_90_reached",
    "clearance_reached",
    "conservation_ok",
    "solver_status",
    "simulation_only",
    "medical_case",
    "medical_demand",
    "medical_served",
    "unmet_medical_demand",
    "transfer_success",
    "hospital_utilization_max",
    "icu_utilization_max",
    "resource_shortages",
    "overload_flags",
    "diverted_people",
    "critical_diverted",
    "suggestion_transfers",
    "medical_valid",
]


def events_fingerprint(scenario: Scenario) -> str:
    """Hash of the shared exercise, excluding the seed and the scenario id.

    Planners compared on one fingerprint saw the same network, demand, shelters
    and incident times. The seed can still change the solver's random stream.
    """
    dumped = scenario.model_dump(mode="json")
    payload = {
        "family": dumped["family"],
        "network_id": dumped["network_id"],
        "network_version": dumped["network_version"],
        "horizon_s": dumped["horizon_s"],
        "tick_s": dumped["tick_s"],
        "groups": dumped["groups"],
        "shelters": dumped["shelters"],
        "incidents": dumped["incidents"],
        "weights": dumped["weights"],
        "resources": dumped["resources"],
        "edge_capacity_per_min": dumped["edge_capacity_per_min"],
        "excluded_edge_ids": dumped["excluded_edge_ids"],
    }
    return canonical_hash(payload)


def scenario_for(family: str, seed: int, *, jitter: bool, city: str):
    if family in {"M01", "M02", "M03"}:
        # The road exercise stays the quiet toy reference. The medical case is separate.
        return build_toy_scenario("S00", seed, jitter=False), build_toy_network()
    if city == "skopje":
        return build_skopje_scenario(family, seed), build_skopje_network()
    if family == "S07":
        return build_access_scenario(seed), build_access_network()
    return build_toy_scenario(family, seed, jitter=jitter), build_toy_network()


def _blank_medical() -> dict:
    return {
        "medical_case": "",
        "medical_demand": "",
        "medical_served": "",
        "unmet_medical_demand": "",
        "transfer_success": "",
        "hospital_utilization_max": "",
        "icu_utilization_max": "",
        "resource_shortages": "",
        "overload_flags": "",
        "diverted_people": "",
        "critical_diverted": "",
        "suggestion_transfers": "",
        "medical_valid": "",
    }


def _medical_fields(case: MedicalCase, medical: MedicalResult, last_tick: int) -> dict:
    metrics = {point.name: point.value for point in medical.metrics}
    critical = {group.id for group in case.casualties if group.severity == Severity.critical}
    served = sum(row.count for row in medical.assignments if row.arrival_tick <= last_tick)
    unmet = float(metrics["unmet_medical_demand"])
    return {
        "medical_case": case.id,
        "medical_demand": served + unmet,
        "medical_served": served,
        "unmet_medical_demand": unmet,
        "transfer_success": metrics.get("transfer_success"),
        "hospital_utilization_max": metrics.get("hospital_utilization_max"),
        "icu_utilization_max": metrics.get("icu_utilization_max"),
        "resource_shortages": metrics.get("resource_shortages"),
        "overload_flags": metrics.get("overload_flags"),
        "diverted_people": sum(row.count for row in medical.assignments if row.diverted_from),
        "critical_diverted": sum(row.count for row in medical.assignments if row.group_id in critical and row.diverted_from),
        "suggestion_transfers": sum(1 for row in medical.transfers if row.suggestion),
        "medical_valid": medical.validation.valid,
    }


def row_from_result(
    result: SimulationResult,
    *,
    block: str,
    city: str,
    family: str,
    seed: int,
    jitter: bool,
    events: str,
    medical: tuple[MedicalCase, MedicalResult] | None = None,
) -> dict:
    metrics = {point.name: point.value for point in result.metrics}
    violations = 0
    statuses: list[str] = []
    for plan in result.plans:
        if plan.solver_status and plan.solver_status not in statuses:
            statuses.append(plan.solver_status)
        if plan.validation:
            violations += sum(1 for issue in plan.validation.issues if issue.code in OVERLOADS)
    by_group = result.final.get("by_group", {})
    return {
        "block": block,
        "city": city,
        "family": family,
        "seed": seed,
        "jitter": jitter,
        "planner": result.planner,
        "scenario_id": result.scenario_id,
        "scenario_hash": result.scenario_hash,
        "events_fingerprint": events,
        "service_rate": metrics.get("service_rate"),
        "unserved_people": metrics.get("unserved_people"),
        "arrived_people": metrics.get("arrived_people"),
        "exposure_person_min": metrics.get("exposure_person_min"),
        "queue_person_min": metrics.get("queue_person_min"),
        "peak_waiting": max((frame.waiting for frame in result.frames), default=0),
        "assisted_service_rate": metrics.get("assisted_service_rate"),
        "assisted_arrived": by_group.get("assisted", {}).get("arrived", ""),
        "late_arrived": by_group.get("late", {}).get("arrived", ""),
        "replanning_latency_p50_ms": metrics.get("replanning_latency_p50_ms"),
        "replanning_latency_p95_ms": metrics.get("replanning_latency_p95_ms"),
        "validated_plans": metrics.get("validated_plans"),
        "rejected_plans": metrics.get("rejected_plans"),
        "capacity_violations": violations,
        "plan_churn_fraction": metrics.get("plan_churn_fraction"),
        "time_to_90_s": metrics.get("time_to_90_s", ""),
        "time_to_95_s": metrics.get("time_to_95_s", ""),
        "clearance_s": metrics.get("clearance_s", ""),
        "time_to_90_reached": metrics.get("time_to_90_reached"),
        "clearance_reached": metrics.get("clearance_reached"),
        "conservation_ok": result.conservation_ok,
        "solver_status": "|".join(statuses),
        "simulation_only": True,
        **(
            _medical_fields(medical[0], medical[1], result.frames[-1].tick if result.frames else 0)
            if medical is not None
            else _blank_medical()
        ),
    }


def run_benchmark(
    *,
    families: list[str],
    planners: list[str],
    seeds: list[int],
    jitter: bool = False,
    city: str = "toy",
    block: str = "benchmark",
) -> list[dict]:
    rows: list[dict] = []
    for seed in seeds:
        for family in families:
            scenario, network = scenario_for(family, seed, jitter=jitter, city=city)
            fingerprint = events_fingerprint(scenario)
            for planner in planners:
                result = FlowSimulation(network, scenario, planner).run()
                case = medical_case_for(family, scenario.id)
                medical = None
                if case is not None:
                    closed = {frame.tick: list(frame.closed_edges) for frame in result.frames}
                    medical = (case, run_medical(network, scenario, case, closed))
                rows.append(
                    row_from_result(
                        result,
                        block=block,
                        city=city,
                        family=family,
                        seed=seed,
                        jitter=jitter,
                        events=fingerprint,
                        medical=medical,
                    )
                )
    return rows
