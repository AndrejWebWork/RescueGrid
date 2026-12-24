"""Exercise fleet, instructor marks, and OSM traffic signals."""

from pathlib import Path

from fastapi.testclient import TestClient

from app.domain.models import Incident, IncidentType, RescueUnitSpec, TrafficSignal, hash_scenario
from app.ingestion.osm import load_osm_file
from app.ingestion.scenarios import build_toy_scenario
from app.ingestion.toy import build_toy_network
from app.main import create_app
from app.simulation.engine import FlowSimulation

FIXTURE = Path(__file__).resolve().parents[2] / "data" / "synthetic" / "osm" / "mini_signals.osm"


def _fleet_scenario():
    scenario = build_toy_scenario("S00", seed=1)
    unit = RescueUnitSpec(
        id="syn-police-1",
        kind="police",
        label_en="Police P1 (synthetic)",
        label_mk="Полиција П1 (синтетичка)",
        base_node="O",
    )
    return scenario.model_copy(update={"rescue_units": [unit]})


def test_s00_hash_ignores_new_exercise_fields():
    scenario = build_toy_scenario("S00", seed=1)
    assert hash_scenario(scenario) == "85a56afa373dc9fe6ee792068168f7fb18a07c777983732ac280518acd058e60"
    with_fleet = scenario.model_copy(update={"rescue_units": [
        RescueUnitSpec(id="x", kind="fire", label_en="x", label_mk="x", base_node="O")
    ]})
    assert hash_scenario(with_fleet) == scenario.content_hash


def test_unit_hold_and_cordon_close_edges():
    network = build_toy_network()
    sim = FlowSimulation(network, _fleet_scenario(), "ahea")
    sim.order_unit("syn-police-1", "hold")
    assert sim.fleet[0].held_by_instructor
    assert sim.fleet[0].phase == "holding"
    sim.order_unit("syn-police-1", "cordon-on", edge_ids=["e_oa"])
    assert "e_oa" not in sim.world.closed
    sim.step()
    assert "e_oa" in sim.world.closed
    sim.order_unit("syn-police-1", "cordon-off", edge_ids=["e_oa"])
    sim.step()
    assert "e_oa" not in sim.world.closed
    assert sim.action_log


def test_instructor_mark_applies_on_next_tick():
    network = build_toy_network()
    sim = FlowSimulation(network, build_toy_scenario("S00", seed=1), "ahea")
    sim.inject_next_tick(
        Incident(
            id="mark-1",
            type=IncidentType.blocked_road,
            edge_ids=["e_ob"],
            effective_at_s=0,
            report_at_s=0,
            instructor=True,
            actor="instructor",
            note="Simulated mark.",
        )
    )
    assert "e_ob" not in sim.world.closed
    sim.step()
    assert "e_ob" in sim.world.closed
    assert any(entry.action.startswith("mark") for entry in sim.action_log)


def test_failed_signal_lengthens_travel():
    network = build_toy_network()
    signal = TrafficSignal(id="sig-a", osm_id="2", node="A", lon=21.4320, lat=41.9930, mode="failed")
    network = network.model_copy(update={"traffic_signals": [signal]})
    sim = FlowSimulation(network, _fleet_scenario(), "ahea")
    sim.order_unit("syn-police-1", "send", target_node="S1")
    sim.step()
    moving = sim.fleet[0]
    assert moving.phase == "enroute"
    assert moving.remaining_ticks >= 1


def test_osm_fixture_snaps_tagged_signals():
    network, _record = load_osm_file(FIXTURE, "fixture-signals", "Fixture signals")
    assert network.traffic_signals
    assert network.traffic_signals[0].osm_id == "2"
    assert network.traffic_signals[0].node.startswith("n")


def test_live_orders_api_and_replay_block():
    api = TestClient(create_app())
    started = api.post("/api/v1/runs", json={"scenario_id": "toy-s00-s1", "planner": "ahea", "sync": False, "speed_ms": 0})
    assert started.status_code == 202
    run_id = started.json()["id"]
    api.post(f"/api/v1/runs/{run_id}/controls", json={"action": "pause"})
    blocked = api.post(
        f"/api/v1/runs/{run_id}/units/missing/orders",
        json={"action": "hold"},
    )
    assert blocked.status_code == 404
    mark = api.post(
        f"/api/v1/runs/{run_id}/incidents",
        json={
            "id": "ui-mark",
            "type": "blocked_road",
            "edge_ids": ["e_oa"],
            "effective_at_s": 0,
            "report_at_s": 0,
            "note": "Simulated.",
        },
    )
    assert mark.status_code == 200
    finished = api.post("/api/v1/runs", json={"scenario_id": "toy-s00-s1", "planner": "ahea", "sync": True})
    denied = api.post(
        f"/api/v1/runs/{finished.json()['id']}/incidents",
        json={"id": "x", "type": "road_closure", "edge_ids": ["e_oa"], "effective_at_s": 0, "report_at_s": 0},
    )
    assert denied.status_code == 409
