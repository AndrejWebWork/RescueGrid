"""Known-answer cases for the toy networks and conservation on every family."""

from __future__ import annotations

import pytest

from app.ingestion.scenarios import TOY_FAMILIES, build_access_scenario, build_skopje_scenario, build_toy_scenario
from app.ingestion.skopje import build_skopje_network
from app.ingestion.toy import build_access_network, build_toy_network
from app.simulation.engine import FlowSimulation


def _run(scenario, planner: str):
    networks = {
        "toy-grid": build_toy_network(),
        "access-grid": build_access_network(),
        "skopje-centar": build_skopje_network(),
    }
    sim = FlowSimulation(networks[scenario.network_id], scenario, planner)
    return sim.run()


def _metric(result, name: str) -> float:
    return next(point.value for point in result.metrics if point.name == name)


def test_s00_reference_everyone_arrives():
    result = _run(build_toy_scenario("S00", seed=1), "ahea")
    assert result.conservation_ok
    assert _metric(result, "arrived_people") == 130
    assert _metric(result, "unserved_people") == 0
    assert _metric(result, "rejected_plans") == 0
    assert result.final["by_group"]["early"]["arrived"] == 50
    assert result.final["by_group"]["late"]["arrived"] == 50
    assert result.final["by_group"]["stable"]["arrived"] == 30


def test_s01_targeted_repair_saves_the_late_group():
    scenario = build_toy_scenario("S01", seed=1)
    ahea = _run(scenario, "ahea")
    b1 = _run(scenario, "b1")
    assert ahea.final["by_group"]["early"]["stranded"] == 50
    assert ahea.final["by_group"]["late"]["arrived"] == 50
    assert ahea.final["by_group"]["stable"]["arrived"] == 30
    assert _metric(ahea, "arrived_people") == 80
    assert b1.final["by_group"]["late"]["arrived"] == 0
    assert b1.final["by_group"]["stable"]["arrived"] == 30
    assert _metric(ahea, "arrived_people") > _metric(b1, "arrived_people")
    repair = next(plan for plan in ahea.plans if plan.snapshot_time_s == 120)
    assert repair.repair_mode == "targeted"
    assert "stable" not in {unit_id.split(":")[0] for unit_id in repair.units_in_solver}
    assert any(unit_id.split(":")[0] == "late" or unit_id == "late" for unit_id in repair.units_in_solver)


def test_s03_shelter_closure_is_replanned():
    scenario = build_toy_scenario("S03", seed=1)
    ahea = _run(scenario, "ahea")
    b1 = _run(scenario, "b1")
    assert _metric(ahea, "arrived_people") == 130
    assert b1.final["by_group"]["early"]["arrived"] == 50
    assert b1.final["by_group"]["late"]["arrived"] == 0
    assert b1.final["by_group"]["stable"]["arrived"] == 30


def test_s08_does_not_invent_a_route():
    result = _run(build_toy_scenario("S08", seed=1), "ahea")
    assert _metric(result, "arrived_people") == 0
    assert _metric(result, "unserved_people") == 130
    assert result.plans[0].assignments == []
    assert result.plans[0].validation is not None
    assert result.plans[0].validation.valid
    assert any(note.code == "no_feasible_route" for note in result.plans[0].explanations)


def test_s06_uncertainty_changes_the_late_route():
    scenario = build_toy_scenario("S06", seed=1)
    aware = _run(scenario, "ahea")
    blind = _run(scenario, "ahea_no_uncertainty")
    assert aware.final["by_group"]["late"]["arrived"] == 50
    assert blind.final["by_group"]["late"]["arrived"] == 0
    assert aware.plans[-1].validation is not None and aware.plans[-1].validation.valid


def test_s07_accessibility_is_enforced_by_the_validator():
    scenario = build_access_scenario()
    served = _run(scenario, "ahea")
    ignored = _run(scenario, "ahea_no_access")
    assert served.final["by_group"]["assisted"]["arrived"] == 20
    assert served.final["by_group"]["general"]["arrived"] == 80
    assert served.plans[0].validation is not None and served.plans[0].validation.valid
    assert ignored.plans[0].validation is not None and not ignored.plans[0].validation.valid
    assert ignored.final["by_group"]["assisted"]["arrived"] == 0
    assert ignored.final["by_group"]["general"]["arrived"] == 80


def test_b4_replans_a_group_ahea_keeps():
    scenario = build_toy_scenario("S01", seed=1)
    full = _run(scenario, "b4")
    repair = next(plan for plan in full.plans if plan.snapshot_time_s == 120)
    assert repair.repair_mode == "full"
    assert any(unit_id == "stable" or unit_id.startswith("stable") for unit_id in repair.units_in_solver)


@pytest.mark.parametrize("family", TOY_FAMILIES)
@pytest.mark.parametrize("planner", ["b1", "b2", "b3", "b4", "ahea"])
def test_conservation_and_no_negative_service(family, planner):
    result = _run(build_toy_scenario(family, seed=1), planner)
    assert result.conservation_ok
    for frame in result.frames:
        assert frame.arrived + frame.enroute + frame.waiting + frame.stranded == frame.population
        assert min(frame.arrived, frame.enroute, frame.waiting, frame.stranded) >= 0


def test_skopje_s02_runs_and_conserves():
    result = _run(build_skopje_scenario("S02", seed=1), "ahea")
    assert result.conservation_ok
    assert result.frames[-1].population == 806
    assert result.plans[0].validation is not None
    assert result.plans[0].simulation_only is True
    assert all(shelter.verification_label == "scenario_only_synthetic" for shelter in build_skopje_scenario().shelters)
