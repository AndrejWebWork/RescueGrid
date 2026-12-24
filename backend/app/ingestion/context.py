"""Cached Skopje context layers. Missing files stay empty; nothing is invented."""

from __future__ import annotations

import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from app.config import DATA_DIR
from app.ingestion.osm import SKOPJE_CITY_BBOX
from app.ingestion.population import CENSUS_DATE, CENSUS_SOURCE, CITY_POPULATION, MUNICIPALITIES

RAW_DIR = DATA_DIR / "raw"
PROCESSED_DIR = DATA_DIR / "processed"
INDEX_NAME = "sources.json"

CITY_MUNICIPALITY_IDS = tuple(row[0] for row in MUNICIPALITIES)

MUNICIPALITY_ALIASES = {
    "аеродром": "aerodrom",
    "aerodrom": "aerodrom",
    "бутел": "butel",
    "butel": "butel",
    "гази баба": "gazi-baba",
    "gazi baba": "gazi-baba",
    "ѓорче петров": "gjorce",
    "горче петров": "gjorce",
    "gjorce petrov": "gjorce",
    "gjorche petrov": "gjorce",
    "карпош": "karpos",
    "karpos": "karpos",
    "karposh": "karpos",
    "кисела вода": "kisela",
    "kisela voda": "kisela",
    "сарај": "saraj",
    "saraj": "saraj",
    "центар": "centar",
    "centar": "centar",
    "чаир": "cair",
    "chair": "cair",
    "шуто оризари": "suto",
    "shuto orizari": "suto",
}

EMPTY_FC: dict[str, Any] = {"type": "FeatureCollection", "features": []}


def sha256_bytes(payload: bytes) -> str:
    return hashlib.sha256(payload).hexdigest()


def utc_now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def in_city_bbox(lon: float, lat: float, bbox: list[float] | None = None) -> bool:
    west, south, east, north = bbox or SKOPJE_CITY_BBOX
    return west <= lon <= east and south <= lat <= north


def municipality_id(name: str | None) -> str | None:
    if not name:
        return None
    key = " ".join(name.replace("_", " ").split()).casefold()
    return MUNICIPALITY_ALIASES.get(key)


def empty_collection() -> dict[str, Any]:
    return {"type": "FeatureCollection", "features": []}


def read_json(path: Path) -> Any | None:
    if not path.is_file():
        return None
    return json.loads(path.read_text(encoding="utf-8"))


def write_json(path: Path, payload: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def feature_collection(path: Path) -> dict[str, Any]:
    body = read_json(path)
    if not isinstance(body, dict) or body.get("type") != "FeatureCollection":
        return empty_collection()
    features = body.get("features")
    if not isinstance(features, list):
        return empty_collection()
    return {"type": "FeatureCollection", "features": features}


def point_feature(lon: float, lat: float, properties: dict[str, Any]) -> dict[str, Any]:
    return {
        "type": "Feature",
        "geometry": {"type": "Point", "coordinates": [lon, lat]},
        "properties": properties,
    }


def builtin_sources() -> list[dict[str, Any]]:
    """Always-present catalogs. These are not invented; they already ship with the app."""
    return [
        {
            "id": "sso-census-2021",
            "title_en": "Census 2021 resident population (ten municipalities)",
            "title_mk": "Попис 2021 резидентно население (десет општини)",
            "source": CENSUS_SOURCE,
            "url": "https://www.stat.gov.mk/pdf/2022/2.1.22.10-mk-en.pdf",
            "license": "Official statistics; cite the State Statistical Office",
            "license_url": "https://www.stat.gov.mk/",
            "retrieved_at": CENSUS_DATE,
            "sha256": "",
            "bytes": 0,
            "crs": "not geographic",
            "kind": "real",
            "note_en": f"Table T-01 resident population. City total {CITY_POPULATION:,}. Not household locations.",
            "note_mk": f"Табела Т-01 резидентно население. Вкупно за градот {CITY_POPULATION:,}. Не се локации на домаќинства.",
            "processed": "backend/app/ingestion/population.py",
            "feature_count": 10,
            "status": "bundled",
        }
    ]


def load_index() -> list[dict[str, Any]]:
    stored = read_json(PROCESSED_DIR / INDEX_NAME)
    rows: list[dict[str, Any]] = []
    if isinstance(stored, list):
        rows = [row for row in stored if isinstance(row, dict)]
    elif isinstance(stored, dict) and isinstance(stored.get("sources"), list):
        rows = [row for row in stored["sources"] if isinstance(row, dict)]
    by_id = {row["id"]: row for row in builtin_sources()}
    for row in rows:
        source_id = row.get("id")
        if isinstance(source_id, str) and source_id:
            by_id[source_id] = row
    return list(by_id.values())


def save_index(rows: list[dict[str, Any]]) -> None:
    write_json(PROCESSED_DIR / INDEX_NAME, {"sources": rows, "updated_at": utc_now()})


def load_age_bands() -> dict[str, Any] | None:
    body = read_json(PROCESSED_DIR / "census-age-bands.json")
    return body if isinstance(body, dict) else None


def load_context() -> dict[str, Any]:
    pois = feature_collection(PROCESSED_DIR / "osm-pois.geojson")
    landslides = feature_collection(PROCESSED_DIR / "landslides.geojson")
    torrents = feature_collection(PROCESSED_DIR / "torrents.geojson")
    wells = feature_collection(PROCESSED_DIR / "wells.geojson")
    quakes = feature_collection(PROCESSED_DIR / "earthquakes.geojson")
    flood = feature_collection(PROCESSED_DIR / "flood-jrc.geojson")
    weather = read_json(PROCESSED_DIR / "weather-open-meteo.json") or {}
    sensors = read_json(PROCESSED_DIR / "pulse-eco.json") or {}
    buildings = read_json(PROCESSED_DIR / "osm-buildings.json") or {}
    age = load_age_bands() or {}
    return {
        "bbox": SKOPJE_CITY_BBOX,
        "census_total": CITY_POPULATION,
        "age_bands": age,
        "osm_buildings": buildings,
        "osm_pois": pois,
        "landslides": landslides,
        "torrents": torrents,
        "wells": wells,
        "earthquakes": quakes,
        "flood": flood,
        "weather": weather if isinstance(weather, dict) else {},
        "pulse_eco": sensors if isinstance(sensors, dict) else {},
        "sources": load_index(),
        "disclaimer": (
            "Cached research layers. Not a live feed, not a city inventory, and not a safety map. "
            "OSM points are tagged objects, not an official register."
        ),
    }
