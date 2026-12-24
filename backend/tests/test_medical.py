"""RESCUE MED stays simulated, diverted, and checked without the solver."""

from pathlib import Path

from app.domain.observations import build_snapshot
from app.ingestion.scenarios import build_toy_scenario
from app.ingestion.toy import build_toy_network
from app.medical.catalog import toy_medical
from app.medical.service import plan_with_medical
from app.planners.interface import PlanRequest
from app.simulation.engine import FlowSimulation


def test_validator_source_does_not_call_the_solver():
    source = Path("app/validation/medical.py").read_text(encoding="utf-8")
    assert "ortools" not in source
    assert "ahea" not in source


def test_icu_failure_diverts_critical_cases_and_suggests_stock():
    scenario = build_toy_scenario("S00", seed=1)
    network = build_toy_network()
    case = toy_medical(scenario.id)
    request = PlanRequest(
        scenario=scenario,
        network=network,
        units=[],
        snapshot=build_snapshot(scenario, [], 0, 0),
    )
    evacuation, medical = plan_with_medical("b1", request, case, scenario)
    assert evacuation.validation is not None and evacuation.validation.valid
    assert medical.validation.valid
    critical = [row for row in medical.assignments if row.group_id == "critical_o"]
    assert critical
    assert all(row.hospital_id == "south_hospital" for row in critical)
    assert all(row.diverted_from == "north_hospital" for row in critical)
    assert any(item.suggestion for item in medical.transfers)
    assert any(point.name == "unmet_medical_demand" and point.value == 0 for point in medical.metrics)


def test_evacuation_population_is_unchanged_by_the_medical_clock():
    scenario = build_toy_scenario("S00", seed=1)
    result = FlowSimulation(build_toy_network(), scenario, "b1").run()
    assert result.conservation_ok
    assert result.final["by_group"]["early"]["arrived"] == 50
