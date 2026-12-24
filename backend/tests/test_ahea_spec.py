"""Section 8 checks: exclusions, expiry, reserves, repair, validation, baselines."""

from app.domain.models import ReplannableUnit, Snapshot, TransportMode
from app.domain.observations import build_snapshot
from app.ingestion.scenarios import build_toy_scenario
from app.ingestion.toy import build_toy_network
from app.planners import plan
from app.planners.ahea.failure_domains import reserve_index
from app.planners.ahea.repair import repair
from app.planners.interface import PlanRequest, preset
from app.simulation.engine import FlowSimulation


def _request(scenario, units, snapshot) -> PlanRequest:
    return PlanRequest(
        scenario=scenario,
        network=build_toy_network(),
        snapshot=snapshot,
        units=units,
        budget_s=2.0,
    )


def _snapshot(scenario, time_s=0) -> Snapshot:
    visible = [item for item in scenario.incidents if item.report_at_s <= time_s]
    return build_snapshot(scenario, visible, time_s, time_s // scenario.tick_s)


def test_same_failure_domain_is_not_a_reserve():
    assert reserve_index([["stone_bridge"], ["stone_bridge"]]) is None
    assert reserve_index([["stone_bridge"], ["south_span"]]) == 1


def test_hard_exclusion_is_not_a_soft_cost():
    scenario = build_toy_scenario("S00", seed=1)
    scenario = scenario.model_copy(update={"excluded_edge_ids": ["e_ob", "e_bs"]})
    result = FlowSimulation(build_toy_network(), scenario, "ahea").run()
    used = {edge for plan in result.plans for row in plan.assignments for edge in row.route_edge_ids}
    assert "e_ob" not in used and "e_bs" not in used
    assert result.plans[0].validation is not None
    assert "gap" in result.plans[0].solver_note


def test_expired_report_does_not_close_the_edge():
    scenario = build_toy_scenario("S01", seed=1)
    incident = scenario.incidents[0].model_copy(update={"expires_at_s": 30})
    scenario = scenario.model_copy(update={"incidents": [incident]})
    snapshot = _snapshot(scenario, 120)
    assert "e_as" not in snapshot.closed_edges
    assert any("expired" in flag for flag in snapshot.review_flags)


def test_every_planner_is_validated_and_b3_shares_candidate_generation():
    scenario = build_toy_scenario("S00", seed=1)
    network = build_toy_network()
    units = [
        ReplannableUnit(
            id=group.id,
            group_id=group.id,
            label=group.label,
            count=group.count,
            origin_node=group.origin_node,
            assistance=group.assistance,
            modes=list(group.modes),
            earliest_tick=0,
        )
        for group in scenario.groups
    ]
    snapshot = _snapshot(scenario, 0)
    request = PlanRequest(scenario=scenario, network=network, snapshot=snapshot, units=units)
    for name in ("b1", "b2", "b3", "b4", "ahea"):
        proposed = plan(name, request)
        assert proposed.validation is not None
        assert proposed.planner == name
        assert proposed.simulation_only is True
    assert preset("b3").candidate_k is None
    assert preset("b3").use_reserve_diversity is False
    assert preset("b4").use_targeted_repair is False
    assert preset("ahea").use_reserve_diversity is True
    assert preset("ahea").use_targeted_repair is True


def test_plan_explains_objectives_geometry_and_capacity():
    scenario = build_toy_scenario("S00", seed=1)
    result = FlowSimulation(build_toy_network(), scenario, "ahea").run()
    codes = {note.code for note in result.plans[0].explanations}
    assert {"objectives", "route_geometry", "capacity_usage"} <= codes
    assert result.plans[0].validation.valid


def test_degraded_link_capacity_uses_full_repair():
    scenario = build_toy_scenario("S00", seed=1)
    blocked = ReplannableUnit(
        id="blocked",
        group_id="blocked",
        label="Blocked",
        count=10,
        origin_node="O",
        assistance=False,
        modes=[TransportMode.vehicle],
        earliest_tick=0,
        previous_route=["e_oa", "e_as"],
        previous_shelter="north",
    )
    slowed = ReplannableUnit(
        id="slowed",
        group_id="slowed",
        label="Slowed",
        count=10,
        origin_node="B",
        assistance=False,
        modes=[TransportMode.vehicle],
        earliest_tick=0,
        previous_route=["e_bs"],
        previous_shelter="south",
    )
    snapshot = Snapshot(
        time_s=0,
        tick=0,
        closed_edges=["e_as", "e_as_alt"],
        capacity_factors={"e_bs": 0.4},
        shelter_closed=[],
        shelter_capacity_factor={},
        exposure={},
        uncertainty={},
        review_flags=[],
        visible_incident_ids=[],
    )
    outcome, _kept, mode = repair(_request(scenario, [blocked, slowed], snapshot), preset("ahea"))
    assert mode == "full"
    assert "degraded" in outcome.note


def test_unfair_assisted_load_uses_full_repair():
    scenario = build_toy_scenario("S00", seed=1)
    assisted = ReplannableUnit(
        id="assisted",
        group_id="assisted",
        label="Assisted",
        count=10,
        origin_node="O",
        assistance=True,
        modes=[TransportMode.vehicle, TransportMode.accessible_vehicle],
        earliest_tick=0,
        previous_route=["e_oa", "e_as"],
        previous_shelter="north",
    )
    general = ReplannableUnit(
        id="general",
        group_id="general",
        label="General",
        count=10,
        origin_node="B",
        assistance=False,
        modes=[TransportMode.vehicle],
        earliest_tick=0,
        previous_route=["e_bs"],
        previous_shelter="south",
    )
    snapshot = Snapshot(
        time_s=0,
        tick=0,
        closed_edges=["e_as", "e_as_alt"],
        capacity_factors={},
        shelter_closed=[],
        shelter_capacity_factor={},
        exposure={},
        uncertainty={},
        review_flags=[],
        visible_incident_ids=[],
    )
    outcome, _kept, mode = repair(_request(scenario, [assisted, general], snapshot), preset("ahea"))
    assert mode == "full"
    assert "unfair" in outcome.note
    assert "assisted" in outcome.units_in_solver and "general" in outcome.units_in_solver
