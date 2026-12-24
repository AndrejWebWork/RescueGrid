"""API safety checks and one synchronous Skopje exercise."""

from fastapi.testclient import TestClient

from app.main import create_app


def client():
    return TestClient(create_app())


def test_health_and_dispatch_block():
    api = client()
    health = api.get("/api/v1/health")
    assert health.status_code == 200
    assert health.json()["dispatch"] is False
    assert health.headers["x-rescue-grid-mode"] == "simulation"
    blocked = api.post("/api/v1/dispatch")
    assert blocked.status_code == 403


def test_sync_run_export_requires_review():
    api = client()
    started = api.post(
        "/api/v1/runs",
        json={"scenario_id": "toy-s00-s1", "planner": "ahea", "sync": True},
        headers={"Idempotency-Key": "toy-s00-once"},
    )
    assert started.status_code == 200
    body = started.json()
    assert body["status"] == "completed"
    assert body["conservation_ok"] is True
    assert body["final"]["by_group"]["early"]["arrived"] == 50
    again = api.post(
        "/api/v1/runs",
        json={"scenario_id": "toy-s00-s1", "planner": "b1", "sync": True},
        headers={"Idempotency-Key": "toy-s00-once"},
    )
    assert again.json()["id"] == body["id"]
    denied = api.get(f"/api/v1/runs/{body['id']}/export")
    assert denied.status_code == 409
    exported = api.get(f"/api/v1/runs/{body['id']}/export?reviewer_acknowledged=true")
    assert exported.status_code == 200
    assert exported.json()["simulation_only"] is True


def test_stale_scenario_version_conflicts():
    api = client()
    current = api.get("/api/v1/scenarios/toy-s01-s1").json()["scenario"]
    stale = api.patch(
        "/api/v1/scenarios/toy-s01-s1",
        json={"version": current["version"] + 3, "seed": 2},
    )
    assert stale.status_code == 409


def test_negative_import_rejected():
    api = client()
    network = api.get("/api/v1/networks/toy-grid").json()["network"]
    network["id"] = "broken"
    network["edges"][0]["capacity_per_min"] = -5
    response = api.post("/api/v1/networks/import", json={"network": network})
    assert response.status_code == 422


def test_osm_file_import_and_path_escape():
    api = client()
    imported = api.post(
        "/api/v1/networks/import/osm",
        json={"file": "synthetic/osm/mini_district.osm", "network_id": "fixture-centar"},
    )
    assert imported.status_code == 200
    body = imported.json()
    assert body["license"] == "synthetic-fixture"
    assert body["edges"] == 3
    assert body["distance_method"].startswith("utm34n:")
    listed = api.get("/api/v1/networks/fixture-centar")
    assert listed.status_code == 200
    assert listed.json()["network"]["city"] == "Skopje"
    escaped = api.post("/api/v1/networks/import/osm", json={"file": "../backend/pyproject.toml"})
    assert escaped.status_code == 422


def test_fork_copies_a_scenario_under_a_new_id():
    api = client()
    created = api.post(
        "/api/v1/scenarios/toy-s00-s1/fork",
        json={"name": "Lab copy", "seed": 2, "horizon_s": 600},
    )
    assert created.status_code == 200
    body = created.json()["scenario"]
    assert body["id"] != "toy-s00-s1"
    assert body["seed"] == 2
    assert body["horizon_s"] == 600
    assert body["simulation_only"] is True
    listed = api.get("/api/v1/scenarios")
    assert body["id"] in {item["id"] for item in listed.json()["scenarios"]}


def test_skopje_plan_is_labeled_synthetic():
    api = client()
    response = api.post("/api/v1/scenarios/skopje-s02-s1/plans", json={"planner": "ahea"})
    assert response.status_code == 200
    plan = response.json()["plan"]
    assert plan["simulation_only"] is True
    assert plan["validation"]["valid"] in {True, False}
    assert "simulated" in plan["assumptions"][0].lower()
