from pathlib import Path

from fastapi.testclient import TestClient

from app.ingestion.gk import gk_to_lonlat, utm34n_to_lonlat
from app.ingestion.population import CITY_POPULATION, MUNICIPALITIES, exercise_sample
from app.ingestion.context import PROCESSED_DIR, in_city_bbox, load_age_bands, load_index, municipality_id
from app.ingestion.osm import SKOPJE_CITY_BBOX
from app.domain.models import hash_scenario
from app.ingestion.scenarios import build_toy_scenario
from app.main import create_app

REGION = [20.8, 41.7, 21.9, 42.25]
S00 = "85a56afa373dc9fe6ee792068168f7fb18a07c777983732ac280518acd058e60"


def test_municipal_counts_sum_to_census_total():
    assert sum(exercise_sample().values()) == CITY_POPULATION == 526_502
    assert sum(row[3] for row in MUNICIPALITIES) == 526_502


def test_age_bands_sum_to_each_municipality_and_city():
    age = load_age_bands()
    assert age is not None
    assert age["city_total"] == age["t01_city_total"] == CITY_POPULATION
    ids = {row[0] for row in MUNICIPALITIES}
    assert set(age["municipalities"]) == ids
    for key, row in age["municipalities"].items():
        assert sum(row["bands"].values()) == row["total"] == row["t01_total"]
        assert key in ids


def test_s00_hash_unchanged():
    scenario = build_toy_scenario("S00", seed=1)
    assert hash_scenario(scenario) == S00 == scenario.content_hash


def test_gauss_kruger_kapishtec_lands_in_centar():
    lon, lat = gk_to_lonlat(7_534_199, 4_649_900)
    assert 21.41 < lon < 21.44
    assert 41.98 < lat < 42.00
    assert in_city_bbox(lon, lat, SKOPJE_CITY_BBOX)


def test_utm34n_torrent_style_point():
    lon, lat = utm34n_to_lonlat(535_144, 4_648_750)
    assert in_city_bbox(lon, lat, REGION)


def test_processed_coordinates_stay_in_skopje_region():
    for name in ("landslides.geojson", "torrents.geojson", "wells.geojson", "osm-pois.geojson", "earthquakes.geojson"):
        path = PROCESSED_DIR / name
        if not path.is_file():
            continue
        import json

        body = json.loads(path.read_text(encoding="utf-8"))
        for feature in body.get("features") or []:
            geom = feature.get("geometry") or {}
            if geom.get("type") != "Point":
                continue
            lon, lat = geom["coordinates"][:2]
            assert in_city_bbox(float(lon), float(lat), REGION), (name, lon, lat)


def test_city_open_data_rows_are_ten_municipalities():
    import json

    for name in ("landslides.geojson", "torrents.geojson", "wells.geojson"):
        path = PROCESSED_DIR / name
        body = json.loads(path.read_text(encoding="utf-8"))
        assert body["features"], name
        for feature in body["features"]:
            muni = feature["properties"]["municipality"]
            assert muni in {row[0] for row in MUNICIPALITIES}


def test_earthquakes_include_1963():
    import json

    body = json.loads((PROCESSED_DIR / "earthquakes.geojson").read_text(encoding="utf-8"))
    assert body["includes_1963"] is True


def test_sources_and_context_api():
    api = TestClient(create_app())
    sources = api.get("/api/v1/sources")
    assert sources.status_code == 200
    ids = {row["id"] for row in sources.json()["sources"]}
    assert "sso-census-2021" in ids
    assert "makstat-age-bands" in ids
    context = api.get("/api/v1/context")
    assert context.status_code == 200
    body = context.json()
    assert body["census_total"] == 526_502
    assert body["osm_pois"]["features"]
    assert municipality_id("Кисела Вода") == "kisela"


def test_osm_pois_are_labeled_osm():
    import json

    body = json.loads((PROCESSED_DIR / "osm-pois.geojson").read_text(encoding="utf-8"))
    kinds = {feature["properties"]["kind"] for feature in body["features"]}
    assert {"school", "police", "fire_station"} <= kinds
    for feature in body["features"]:
        assert "OpenStreetMap" in feature["properties"]["source"]
        assert "inventory" in feature["properties"]["label"].lower()
