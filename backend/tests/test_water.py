"""Water points stay off the evacuation scenario and stay simulated."""

from app.fire.catalog import apply_drought, baseline_sources
from app.fire.pickups import recommend
from app.ingestion.scenarios import build_toy_scenario
from app.store import get_store


def test_evacuation_hash_is_unchanged_by_the_water_layer():
    scenario = build_toy_scenario("S00", seed=1)
    assert scenario.content_hash == "85a56afa373dc9fe6ee792068168f7fb18a07c777983732ac280518acd058e60"


def test_vodno_fire_prefers_a_large_nearby_reservoir():
    store = get_store()
    fire = store.wildfires["wf-vodno"]
    rows, metrics = recommend(fire, list(store.water_sources.values()))
    assert rows[0].source_id == "matka"
    assert rows[0].suitable
    assert "Not a flight order" in rows[0].reason
    assert metrics.nearest_suitable_km < 15
    assert metrics.suitable_in_radius >= 1
    assert all("simulated" in source.note.lower() for source in baseline_sources())


def test_drought_dries_the_small_pond_and_keeps_the_large_reservoir():
    sources = apply_drought(baseline_sources())
    by_id = {source.id: source for source in sources}
    assert by_id["vodno_pond"].status == "dry"
    assert by_id["berovo"].status == "dry"
    assert by_id["matka"].status == "available"
    fire = get_store().wildfires["wf-vodno"]
    rows, dry_metrics = recommend(fire, sources)
    _, wet_metrics = recommend(fire, baseline_sources())
    assert all(row.source_id != "vodno_pond" for row in rows)
    assert dry_metrics.dry_or_unusable > wet_metrics.dry_or_unusable


def test_operator_can_add_a_temporary_point(tmp_path=None):
    from fastapi.testclient import TestClient

    from app.main import create_app

    api = TestClient(create_app())
    created = api.post(
        "/api/v1/water-sources",
        json={"name": "Exercise basin", "lon": 21.5, "lat": 41.9, "usable_for_helicopter": True},
    )
    assert created.status_code == 200
    body = created.json()
    assert body["simulation_only"] is True
    assert body["source"]["temporary"] is True
    assert body["source"]["status"] == "available"
    listed = api.get("/api/v1/water-sources")
    assert any(item["id"] == body["source"]["id"] for item in listed.json()["sources"])
    pickups = api.get("/api/v1/wildfires/wf-vodno/pickups?drought=true")
    assert pickups.status_code == 200
    assert pickups.json()["metrics"]["radius_km"] == 25
