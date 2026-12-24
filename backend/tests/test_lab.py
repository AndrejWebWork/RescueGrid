"""Crisis lab: the suite, the event queue, and seed-stable frames."""

from fastapi.testclient import TestClient

from app.api.http import router
from app.domain.models import Incident, IncidentType
from app.lab.suite import SUITE, build_case
from app.main import create_app
from app.simulation.engine import FlowSimulation
from app.simulation.event_queue import EventQueue


def test_suite_covers_s00_through_s09():
    assert SUITE == [f"S0{index}" for index in range(10)]


def test_queue_orders_effect_before_report_and_by_id():
    first = Incident(
        id="b",
        simulation_only=True,
        type=IncidentType.road_closure,
        edge_ids=["e_as"],
        effective_at_s=120,
        report_at_s=120,
    )
    second = Incident(
        id="a",
        simulation_only=True,
        type=IncidentType.contradictory_open,
        edge_ids=["e_as"],
        effective_at_s=120,
        report_at_s=120,
    )
    queue = EventQueue([first, second])
    due = queue.pop_due(120)
    assert [(kind, incident.id) for kind, incident in due] == [
        ("effective", "a"),
        ("effective", "b"),
        ("report", "a"),
        ("report", "b"),
    ]
    assert queue.pop_due(120) == []


def test_same_seed_reproduces_frames_and_plan_ids():
    scenario, network = build_case("S01", seed=1, jitter=False)
    first = FlowSimulation(network, scenario, "ahea").run()
    second = FlowSimulation(network, scenario, "ahea").run()
    assert [frame.model_dump() for frame in first.frames] == [frame.model_dump() for frame in second.frames]
    assert [plan.id for plan in first.plans] == [plan.id for plan in second.plans]
    assert [plan.assignments for plan in first.plans] == [plan.assignments for plan in second.plans]
    names = {point.name for point in first.metrics}
    assert "plan_churn_fraction" in names
    assert "service_rate" in names
    assert "assisted_service_rate" in names
    assert first.conservation_ok


def test_every_family_conserves_population():
    for family in SUITE:
        scenario, network = build_case(family, seed=1)
        result = FlowSimulation(network, scenario, "b1").run()
        assert result.conservation_ok
        assert result.frames[-1].population == sum(group.count for group in scenario.groups)


def test_websocket_streams_a_live_run_and_speed_is_controllable():
    client = TestClient(create_app())
    started = client.post(
        "/api/v1/runs",
        json={"scenario_id": "toy-s00-s1", "planner": "b1", "sync": False, "speed_ms": 0},
    )
    assert started.status_code == 202
    run_id = started.json()["id"]
    slowed = client.post(f"/api/v1/runs/{run_id}/controls", json={"action": "speed", "speed_ms": 0})
    assert slowed.status_code == 200
    kinds = []
    with client.websocket_connect(f"/api/v1/runs/{run_id}/events") as socket:
        for _ in range(40):
            message = socket.receive_json()
            kinds.append(message["type"])
            if message["type"] == "done":
                break
    assert "frame" in kinds
    assert kinds[-1] == "done"
    finished = client.get(f"/api/v1/runs/{run_id}")
    metrics = {point["name"]: point["value"] for point in finished.json()["metrics"]}
    assert metrics["service_rate"] == 1.0
    assert finished.json()["conservation_ok"] is True


def test_router_still_exposes_the_stream():
    paths = {getattr(route, "path", "") for route in router.routes}
    assert "/api/v1/runs/{run_id}/events" in paths
