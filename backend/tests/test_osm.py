import inspect
from pathlib import Path

import pytest
from pyproj import Geod

from app.ingestion.osm import load_osm_file, network_content_hash
from app.ingestion.projection import utm34n_length_m
from app.twin.model import DigitalTwin
from app.validation import validator
from app.validation.integrity import population_issues

FIXTURE = Path(__file__).resolve().parents[2] / "data" / "synthetic" / "osm" / "mini_district.osm"


def test_utm34n_matches_geodesic_on_a_short_skopje_segment():
    segment = [(21.4300, 41.9960), (21.4300, 41.9970)]
    projected = utm34n_length_m(segment)
    _forward, _back, geodesic = Geod(ellps="WGS84").inv(21.4300, 41.9960, 21.4300, 41.9970)
    assert projected == pytest.approx(geodesic, rel=0.002)
    assert projected > 100


def test_synthetic_osm_fixture_is_directed_and_reproducible():
    network, record = load_osm_file(FIXTURE, "fixture-centar", "Fixture district")
    assert record["license"] == "synthetic-fixture"
    assert len(record["sha256"]) == 64
    assert network.distance_method.startswith("utm34n:")
    assert network.graph_version == f"osm-{record['sha256'][:12]}"
    ids = {edge.id for edge in network.edges}
    assert "w10-0f" in ids
    assert "w10-0r" not in ids
    bridge = [edge for edge in network.edges if edge.bridge]
    assert len(bridge) == 2
    assert bridge[0].failure_domain == bridge[1].failure_domain == "bridge:fixture-bridge"
    assert all(edge.estimated for edge in network.edges)
    again, _record = load_osm_file(FIXTURE, "fixture-centar", "Fixture district")
    assert network_content_hash(network) == network_content_hash(again)
    assert "Dropped 1 ways" in " ".join(network.limitations)


def test_twin_closure_does_not_rewrite_the_source():
    network, record = load_osm_file(FIXTURE, "fixture-centar", "Fixture district")
    twin = DigitalTwin(network, record)
    before = network_content_hash(twin.network)
    view = twin.geojson(closed_edge_ids={"w10-0f"})
    closed = next(feature for feature in view["features"] if feature["properties"].get("id") == "w10-0f")
    assert closed["properties"]["closed"] is True
    assert twin.source_unchanged(before)
    assert twin.network.edges[0].length_m == network.edges[0].length_m


def test_validator_does_not_import_the_solver():
    source = inspect.getsource(validator)
    assert "ortools" not in source
    assert "ahea" not in source
    assert "population_issues" in source


def test_population_skeleton_rejects_a_short_count():
    class Plan:
        unserved = {"g": 1}
        assignments = []

    class Unit:
        id = "g"
        count = 5

    issues = population_issues(Plan(), {"g": Unit()}, {"g": 1})
    assert issues[0].code == "population_mismatch"


def test_bbox_rejects_a_national_box_and_accepts_the_city():
    from app.ingestion.projection import assert_skopje_area

    with pytest.raises(ValueError):
        assert_skopje_area([20.4, 40.8, 23.0, 42.4])
    assert_skopje_area([21.296, 41.948, 21.562, 42.048])
