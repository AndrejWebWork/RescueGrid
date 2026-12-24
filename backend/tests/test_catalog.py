from app.config import settings
from app.store import Store, build_store


def test_health_reports_memory_when_no_database():
    from fastapi.testclient import TestClient

    from app.main import create_app

    api = TestClient(create_app())
    health = api.get("/api/v1/health")
    assert health.status_code == 200
    body = health.json()
    assert body["status"] == "ok"
    assert body["dispatch"] is False
    assert body["database"]["connected"] is False
    assert body["database"]["backend"] == "memory"


def test_unreachable_database_keeps_the_seed(monkeypatch):
    def down(*args, **kwargs):
        raise OSError("down")

    monkeypatch.setattr(settings, "database_url", "postgresql+psycopg://rescue:rescue@127.0.0.1:1/rescue")
    monkeypatch.setattr("app.repositories.postgres.create_engine", down)
    store = build_store()
    assert store.database_connected is False
    assert store.database_backend == "memory"
    assert store.repository is None
    assert "toy-s00-s1" in store.scenarios
    assert "skopje-centar" in store.networks


def test_save_writes_through_when_a_repository_is_attached():
    class Capture:
        def __init__(self):
            self.scenarios = []
            self.plans = []
            self.runs = []

        def save_scenario(self, scenario):
            self.scenarios.append(scenario.id)

        def save_plan(self, plan):
            self.plans.append(plan.id)

        def save_run(self, record):
            self.runs.append(record.id)

    store = Store()
    store.seed()
    capture = Capture()
    store.repository = capture
    stored = store.save_scenario(store.scenarios["toy-s00-s1"])
    assert capture.scenarios == [stored.id]
    from app.domain.models import Plan
    from app.store import RunRecord

    plan = Plan.model_validate(
        {
            "id": "plan-test",
            "scenario_id": stored.id,
            "snapshot_time_s": 0,
            "planner": "b1",
            "version": 1,
            "assignments": [],
            "unserved": {},
            "objectives": {
                "unserved_people": 0,
                "assisted_unserved_people": 0,
                "exposure_person_min": 0,
                "travel_person_min": 0,
                "churn_people": 0,
            },
            "solver_status": "test",
            "solver_note": "",
            "explanations": [],
            "assumptions": [],
            "units_in_solver": [],
            "repair_mode": "initial",
            "weights": {},
            "simulation_only": True,
        }
    )
    store.save_plan(plan)
    record = RunRecord(id="run-test", scenario_id=stored.id, planner="b1", status="completed", sync=True)
    store.save_run(record)
    assert capture.plans == ["plan-test"]
    assert capture.runs == ["run-test"]
    assert store.runs["run-test"].status == "completed"
