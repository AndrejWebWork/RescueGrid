"""Download and slim Skopje context layers. Callers choose gitignored raw paths."""

from __future__ import annotations

import csv
import io
import json
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any
from urllib.parse import urlencode

import httpx

from app.ingestion.context import (
    PROCESSED_DIR,
    RAW_DIR,
    empty_collection,
    in_city_bbox,
    municipality_id,
    point_feature,
    sha256_bytes,
    utc_now,
    write_json,
)
from app.ingestion.gk import GAUSS_KRUGER_CRS, gk_to_lonlat, utm34n_to_lonlat
from app.ingestion.osm import SKOPJE_CITY_BBOX

OVERPASS_ENDPOINTS = (
    "https://overpass-api.de/api/interpreter",
    "https://overpass.kumi.systems/api/interpreter",
    "https://overpass.osm.ch/api/interpreter",
)
from app.ingestion.population import CITY_POPULATION, MUNICIPALITIES

USER_AGENT = "rescue-grid-research/0.1 (local simulation; not operational)"
CITY_CODES = {
    "aerodrom": "0094",
    "butel": "0108",
    "gazi-baba": "0027",
    "gjorce": "0035",
    "karpos": "0043",
    "kisela": "0051",
    "saraj": "0116",
    "centar": "0060",
    "cair": "0078",
    "suto": "0086",
}
AGE_CODES = [
    "0_4",
    "5_9",
    "10_14",
    "15_19",
    "20_24",
    "25_29",
    "30_34",
    "35_39",
    "40_44",
    "45_49",
    "50_54",
    "55_59",
    "60_64",
    "65_69",
    "70_74",
    "75_79",
    "80_84",
    "85_",
]
AGE_LABELS = {
    "0_4": "0-4",
    "5_9": "5-9",
    "10_14": "10-14",
    "15_19": "15-19",
    "20_24": "20-24",
    "25_29": "25-29",
    "30_34": "30-34",
    "35_39": "35-39",
    "40_44": "40-44",
    "45_49": "45-49",
    "50_54": "50-54",
    "55_59": "55-59",
    "60_64": "60-64",
    "65_69": "65-69",
    "70_74": "70-74",
    "75_79": "75-79",
    "80_84": "80-84",
    "85_": "85+",
}

LANDSLIDE_CSV = (
    "https://data.gov.mk/dataset/231883ee-baa9-4c51-8fbe-a3a9d941d7b0/resource/"
    "5ffd2243-c752-4291-bff2-283ab0f951cd/download/"
    "xgszs-0002_karakteristiki-na-identifikuvanite-svlechishta_skopski-region_mk.csv"
)
TORRENT_CSV = (
    "https://data.gov.mk/dataset/5816692f-a364-4cd1-b247-f5b486f20f3c/resource/"
    "806129ef-2662-437f-97a8-2a47e957a0b2/download/xgszs-0003_zharishni-tochki_grad-skopje_mk.csv"
)
WELLS_PAGE = "https://data.gov.mk/mk/dataset/pernctep-ha-6yhapn_ckonckn-pernoh-o6hobeh-2019"
PXWEB = (
    "https://makstat.stat.gov.mk/PXWeb/api/v1/en/MakStat/Popisi/Popis2021/"
    "NaselenieSet/T1003P21.px"
)
USGS = "https://earthquake.usgs.gov/fdsnws/event/1/query"
EMSC = "https://www.seismicportal.eu/fdsnws/event/1/query"
OPEN_METEO = "https://api.open-meteo.com/v1/forecast"
PULSE_SENSORS = "https://skopje.pulse.eco/rest/sensor"
PULSE_CURRENT = "https://skopje.pulse.eco/rest/current"
JRC_WMS = "https://jeodpp.jrc.ec.europa.eu/geoserver/ows"


def _headers() -> dict[str, str]:
    return {"User-Agent": USER_AGENT, "Accept": "*/*"}


def download(url: str, destination: Path, timeout_s: float = 90, method: str = "GET", **kwargs: Any) -> bytes:
    RAW_DIR.mkdir(parents=True, exist_ok=True)
    destination.parent.mkdir(parents=True, exist_ok=True)
    with httpx.Client(follow_redirects=True, timeout=timeout_s, headers=_headers()) as client:
        if method == "POST":
            response = client.post(url, **kwargs)
        else:
            response = client.get(url, **kwargs)
        response.raise_for_status()
        destination.write_bytes(response.content)
        return response.content


def record(
    *,
    source_id: str,
    title_en: str,
    title_mk: str,
    source: str,
    url: str,
    license_name: str,
    license_url: str,
    payload: bytes,
    processed: str,
    feature_count: int,
    note_en: str,
    note_mk: str,
    kind: str = "real",
    crs: str = "EPSG:4326",
    status: str = "cached",
) -> dict[str, Any]:
    return {
        "id": source_id,
        "title_en": title_en,
        "title_mk": title_mk,
        "source": source,
        "url": url,
        "license": license_name,
        "license_url": license_url,
        "retrieved_at": utc_now(),
        "sha256": sha256_bytes(payload) if payload else "",
        "bytes": len(payload),
        "crs": crs,
        "kind": kind,
        "note_en": note_en,
        "note_mk": note_mk,
        "processed": processed,
        "feature_count": feature_count,
        "status": status,
    }


def missing(source_id: str, title_en: str, title_mk: str, url: str, reason: str) -> dict[str, Any]:
    return record(
        source_id=source_id,
        title_en=title_en,
        title_mk=title_mk,
        source=title_en,
        url=url,
        license_name="",
        license_url="",
        payload=b"",
        processed="",
        feature_count=0,
        note_en=reason,
        note_mk=reason,
        kind="missing",
        status="missing",
    )


def fetch_age_bands() -> dict[str, Any]:
    query = {
        "query": [
            {"code": "Општина", "selection": {"filter": "item", "values": list(CITY_CODES.values())}},
            {"code": "Пол", "selection": {"filter": "item", "values": ["0"]}},
            {"code": "Возрасна група", "selection": {"filter": "item", "values": ["0", *AGE_CODES]}},
        ],
        "response": {"format": "json-stat2"},
    }
    raw = RAW_DIR / "makstat-T1003P21.json"
    payload = download(PXWEB, raw, timeout_s=60, method="POST", json=query)
    body = json.loads(payload.decode("utf-8"))
    value = body["value"]
    size_age = 1 + len(AGE_CODES)
    municipalities: dict[str, Any] = {}
    code_to_id = {code: key for key, code in CITY_CODES.items()}
    names = {row[0]: {"en": row[1], "mk": row[2], "total_t01": row[3]} for row in MUNICIPALITIES}
    for index, code in enumerate(CITY_CODES.values()):
        offset = index * size_age
        total = int(value[offset])
        bands = {AGE_LABELS[age]: int(value[offset + 1 + band_i]) for band_i, age in enumerate(AGE_CODES)}
        key = code_to_id[code]
        municipalities[key] = {
            "id": key,
            "name_en": names[key]["en"],
            "name_mk": names[key]["mk"],
            "total": total,
            "t01_total": names[key]["total_t01"],
            "bands": bands,
        }
    slim = {
        "table": "T1003P21",
        "census_date": "2021-09-05",
        "source": "State Statistical Office, MakStat PxWeb, Census 2021, 5-year age groups by municipality.",
        "url": PXWEB,
        "city_total": sum(row["total"] for row in municipalities.values()),
        "t01_city_total": CITY_POPULATION,
        "municipalities": municipalities,
    }
    write_json(PROCESSED_DIR / "census-age-bands.json", slim)
    return record(
        source_id="makstat-age-bands",
        title_en="Census 2021 five-year age groups by municipality",
        title_mk="Попис 2021 петгодишни возрасни групи по општини",
        source="State Statistical Office of North Macedonia, MakStat T1003P21",
        url="https://makstat.stat.gov.mk/PXWeb/pxweb/en/MakStat/MakStat__Popisi__Popis2021__NaselenieSet/T1003P21.px/",
        license_name="Official statistics; cite SSO",
        license_url="https://www.stat.gov.mk/",
        payload=payload,
        processed="data/processed/census-age-bands.json",
        feature_count=10,
        note_en="Sex total only. Age bands exclude the table's Age group - TOTAL column. Totals must match T-01.",
        note_mk="Само пол вкупно. Возрасните групи без колоната вкупно. Збировите мора да се совпаднат со Т-01.",
    )


def _overpass(query: str, destination: Path, timeout_s: float = 120) -> bytes:
    errors: list[str] = []
    for endpoint in OVERPASS_ENDPOINTS:
        try:
            payload = download(endpoint, destination, timeout_s=timeout_s, method="POST", data={"data": query})
            body = json.loads(payload.decode("utf-8"))
            if body.get("elements"):
                return payload
            errors.append(f"{endpoint}: empty elements")
        except (httpx.HTTPError, json.JSONDecodeError, UnicodeDecodeError) as exc:
            errors.append(f"{endpoint}: {exc}")
    raise RuntimeError("Overpass did not answer with features. " + "; ".join(errors))


def _osm_center(element: dict[str, Any]) -> tuple[float, float] | None:
    if "lon" in element and "lat" in element:
        return float(element["lon"]), float(element["lat"])
    center = element.get("center") or {}
    if "lon" in center and "lat" in center:
        return float(center["lon"]), float(center["lat"])
    return None


def fetch_osm_pois() -> dict[str, Any]:
    west, south, east, north = SKOPJE_CITY_BBOX
    box = f"({south},{west},{north},{east})"
    query = (
        f"[out:json][timeout:120];("
        f'nwr["amenity"="fire_station"]{box};'
        f'nwr["amenity"="police"]{box};'
        f'nwr["amenity"="school"]{box};'
        f'nwr["emergency"="fire_hydrant"]{box};'
        f");out center tags;"
    )
    payload = _overpass(query, RAW_DIR / "osm-pois.json")
    body = json.loads(payload.decode("utf-8"))
    features: list[dict[str, Any]] = []
    for element in body.get("elements", []):
        xy = _osm_center(element)
        if xy is None:
            continue
        lon, lat = xy
        if not in_city_bbox(lon, lat):
            continue
        tags = element.get("tags") or {}
        kind = "hydrant" if tags.get("emergency") == "fire_hydrant" else tags.get("amenity", "unknown")
        osm_type = element.get("type")
        osm_id = element.get("id")
        features.append(
            point_feature(
                lon,
                lat,
                {
                    "kind": kind,
                    "name": tags.get("name") or tags.get("name:en") or "",
                    "name_mk": tags.get("name:mk") or "",
                    "osm_id": f"{osm_type}/{osm_id}",
                    "label": "OpenStreetMap tagged object. Not a city inventory.",
                    "source": "OpenStreetMap",
                },
            )
        )
    counts = {}
    for feature in features:
        kind = feature["properties"]["kind"]
        counts[kind] = counts.get(kind, 0) + 1
    geo = {"type": "FeatureCollection", "features": features, "counts": counts}
    write_json(PROCESSED_DIR / "osm-pois.geojson", geo)
    return record(
        source_id="osm-pois",
        title_en="OSM fire, police, schools, hydrants",
        title_mk="OSM пожар, полиција, училишта, хидранти",
        source="OpenStreetMap contributors",
        url="https://www.openstreetmap.org/copyright",
        license_name="ODbL-1.0",
        license_url="https://opendatacommons.org/licenses/odbl/",
        payload=payload,
        processed="data/processed/osm-pois.geojson",
        feature_count=len(features),
        note_en="Tagged OSM objects inside the urban bbox. Not an official fire, police, or school register.",
        note_mk="Означени OSM објекти во урбаниот bbox. Не е службен регистар.",
    )


def fetch_osm_buildings() -> dict[str, Any]:
    west, south, east, north = SKOPJE_CITY_BBOX
    box = f"({south},{west},{north},{east})"
    query = f'[out:json][timeout:180];way["building"]{box};out count;'
    payload = _overpass(query, RAW_DIR / "osm-buildings-count.json", timeout_s=180)
    body = json.loads(payload.decode("utf-8"))
    total = 0
    for element in body.get("elements", []):
        tags = element.get("tags") or {}
        if "ways" in tags:
            total = int(tags["ways"])
            break
        if element.get("type") == "count":
            total = int(tags.get("ways") or tags.get("total") or 0)
    slim = {
        "count": total,
        "geometry": "count only; footprints were not imported",
        "bbox": SKOPJE_CITY_BBOX,
        "label": "OpenStreetMap building=* ways. Not a cadastre.",
    }
    write_json(PROCESSED_DIR / "osm-buildings.json", slim)
    return record(
        source_id="osm-buildings",
        title_en="OSM building way count",
        title_mk="OSM број на building начини",
        source="OpenStreetMap contributors",
        url="https://www.openstreetmap.org/copyright",
        license_name="ODbL-1.0",
        license_url="https://opendatacommons.org/licenses/odbl/",
        payload=payload,
        processed="data/processed/osm-buildings.json",
        feature_count=total,
        note_en="Count of way[building] in the urban bbox. Footprints are not stored.",
        note_mk="Број на way[building] во урбаниот bbox. Контурите не се чуваат.",
    )


def _read_xlsx(payload: bytes) -> list[dict[str, str]]:
    import zipfile
    from xml.etree import ElementTree as ET

    ns = {"m": "http://schemas.openxmlformats.org/spreadsheetml/2006/main"}
    with zipfile.ZipFile(io.BytesIO(payload)) as archive:
        shared: list[str] = []
        if "xl/sharedStrings.xml" in archive.namelist():
            root = ET.fromstring(archive.read("xl/sharedStrings.xml"))
            for item in root.findall("m:si", ns):
                shared.append("".join(node.text or "" for node in item.iter("{http://schemas.openxmlformats.org/spreadsheetml/2006/main}t")))
        sheet_name = next((name for name in archive.namelist() if name.startswith("xl/worksheets/sheet")), "")
        sheet = ET.fromstring(archive.read(sheet_name))
    rows: list[list[str]] = []
    for row in sheet.findall("m:sheetData/m:row", ns):
        values: list[str] = []
        for cell in row.findall("m:c", ns):
            kind = cell.get("t")
            raw = cell.find("m:v", ns)
            text = raw.text if raw is not None and raw.text else ""
            if kind == "s" and text.isdigit():
                text = shared[int(text)]
            values.append(text)
        if any(values):
            rows.append(values)
    if not rows:
        return []
    header = rows[0]
    return [{header[i]: row[i] if i < len(row) else "" for i in range(len(header))} for row in rows[1:]]


def _read_csv(payload: bytes) -> list[dict[str, str]]:
    if payload.startswith(b"\xff\xfe") or payload.startswith(b"\xfe\xff"):
        text = payload.decode("utf-16")
    else:
        text = payload.decode("utf-8-sig")
    sample = text[:4096]
    dialect = csv.Sniffer().sniff(sample, delimiters=",;")
    return list(csv.DictReader(io.StringIO(text), dialect=dialect))


def _xy(row: dict[str, str]) -> tuple[float, float] | None:
    keys = {key.casefold().strip(): key for key in row}
    x_key = keys.get("х") or keys.get("x") or keys.get("northing")
    y_key = keys.get("y") or keys.get("easting") or keys.get("y_gk")
    if not x_key or not y_key:
        for lowered, original in keys.items():
            if "координати_x" in lowered or lowered.endswith("_x"):
                x_key = original
            if "координати_y" in lowered or lowered.endswith("_y"):
                y_key = original
    if not x_key or not y_key:
        return None
    try:
        x_val = float(str(row[x_key]).replace(",", ".").strip())
        y_val = float(str(row[y_key]).replace(",", ".").strip())
    except ValueError:
        return None
    if y_val > 7_000_000 and x_val > 4_000_000:
        return gk_to_lonlat(y_val, x_val)
    if x_val > 7_000_000 and y_val > 4_000_000:
        return gk_to_lonlat(x_val, y_val)
    if 100_000 < x_val < 900_000 and y_val > 4_000_000:
        return utm34n_to_lonlat(x_val, y_val)
    if 100_000 < y_val < 900_000 and x_val > 4_000_000:
        return utm34n_to_lonlat(y_val, x_val)
    return None


def _municipality_field(row: dict[str, str]) -> str | None:
    preferred = []
    for key in row:
        lowered = key.casefold()
        if lowered in {"елс", "els", "општина", "municipality"}:
            preferred.append(row[key])
        elif "катастар" in lowered:
            continue
        elif "општин" in lowered:
            preferred.append(row[key])
    for value in preferred:
        found = municipality_id(value)
        if found:
            return found
    return None


def _filter_city_rows(rows: list[dict[str, str]], extra: dict[str, Any] | None = None) -> list[dict[str, Any]]:
    features: list[dict[str, Any]] = []
    for row in rows:
        muni = _municipality_field(row)
        if muni is None:
            continue
        xy = _xy(row)
        if xy is None:
            continue
        lon, lat = xy
        if not in_city_bbox(lon, lat, [20.8, 41.7, 21.9, 42.25]):
            continue
        props = {
            "municipality": muni,
            "source": "data.gov.mk",
            "crs_source": GAUSS_KRUGER_CRS,
            **(extra or {}),
        }
        for key, value in row.items():
            if key and value and key.casefold() not in {"х", "x", "y"}:
                props[key] = value
        features.append(point_feature(lon, lat, props))
    return features


def fetch_landslides() -> dict[str, Any]:
    payload = download(LANDSLIDE_CSV, RAW_DIR / "landslides.csv")
    features = _filter_city_rows(_read_csv(payload), {"kind": "landslide"})
    write_json(PROCESSED_DIR / "landslides.geojson", {"type": "FeatureCollection", "features": features})
    return record(
        source_id="govmk-landslides",
        title_en="Identified landslides, Skopje region (City of Skopje rows)",
        title_mk="Идентификувани свлечишта, Скопски регион (редови на Град Скопје)",
        source="City of Skopje / data.gov.mk",
        url="https://data.gov.mk/en/dataset/kapaktepnctnkn-ha-ndehtnqpnkybahn-cbjiehnwta-ckonckn-pernoh",
        license_name="CC0",
        license_url="https://creativecommons.org/publicdomain/zero/1.0/",
        payload=payload,
        processed="data/processed/landslides.geojson",
        feature_count=len(features),
        note_en="Reprojected from Gauss–Krüger EPSG:6316. Rows outside the ten municipalities were dropped.",
        note_mk="Препроектирано од Гаус–Кригер EPSG:6316. Редови надвор од десетте општини се отфрлени.",
        crs="EPSG:4326 (from EPSG:6316)",
    )


def fetch_torrents() -> dict[str, Any]:
    payload = download(TORRENT_CSV, RAW_DIR / "torrents.csv")
    features = _filter_city_rows(_read_csv(payload), {"kind": "torrent"})
    write_json(PROCESSED_DIR / "torrents.geojson", {"type": "FeatureCollection", "features": features})
    return record(
        source_id="govmk-torrents",
        title_en="Torrent / torrential-rain points, City of Skopje",
        title_mk="Жаришни точки во поројните корита, Град Скопје",
        source="City of Skopje / data.gov.mk",
        url="https://data.gov.mk/en/dataset/xapnwhn-tohkn-bo-nopojhnte-kopnte",
        license_name="CC0",
        license_url="https://creativecommons.org/publicdomain/zero/1.0/",
        payload=payload,
        processed="data/processed/torrents.geojson",
        feature_count=len(features),
        note_en="Reprojected from Gauss–Krüger EPSG:6316. Filtered to the ten municipalities.",
        note_mk="Препроектирано од Гаус–Кригер EPSG:6316. Филтрирано на десетте општини.",
        crs="EPSG:4326 (from EPSG:6316)",
    )


def fetch_wells() -> dict[str, Any]:
    ckan = (
        "https://data.gov.mk/api/3/action/package_show"
        "?id=pernctep-ha-6yhapn_ckonckn-pernoh-o6hobeh-2019"
    )
    listing = download(ckan, RAW_DIR / "wells-package.json", timeout_s=60)
    package = json.loads(listing.decode("utf-8"))
    csv_url = ""
    xlsx_url = ""
    for resource in package.get("result", {}).get("resources") or []:
        url = str(resource.get("url") or "")
        fmt = str(resource.get("format") or "").lower()
        if url.lower().endswith(".csv") or fmt == "csv":
            csv_url = url
        if url.lower().endswith(".xlsx") or fmt == "xlsx":
            xlsx_url = url
    if csv_url:
        payload = download(csv_url, RAW_DIR / "wells.csv")
        features = _filter_city_rows(_read_csv(payload), {"kind": "well"})
    elif xlsx_url:
        payload = download(xlsx_url, RAW_DIR / "wells.xlsx")
        features = _filter_city_rows(_read_xlsx(payload), {"kind": "well"})
        csv_url = xlsx_url
    else:
        formats = sorted({str(r.get("format") or r.get("url") or "") for r in package.get("result", {}).get("resources") or []})
        return missing(
            "govmk-wells",
            "Well register, Skopje region (2019)",
            "Регистер на бунари, Скопски регион (2019)",
            WELLS_PAGE,
            "CKAN listed no CSV or XLSX (formats: " + ", ".join(formats) + "). Nothing was invented.",
        )
    write_json(PROCESSED_DIR / "wells.geojson", {"type": "FeatureCollection", "features": features})
    return record(
        source_id="govmk-wells",
        title_en="Well register, Skopje region (2019), City of Skopje rows",
        title_mk="Регистер на бунари, Скопски регион (2019), редови на Град Скопје",
        source="City of Skopje / data.gov.mk",
        url=csv_url,
        license_name="CC0",
        license_url="https://creativecommons.org/publicdomain/zero/1.0/",
        payload=payload,
        processed="data/processed/wells.geojson",
        feature_count=len(features),
        note_en="Reprojected from Gauss–Krüger EPSG:6316. Filtered to the ten municipalities. Not a live water table.",
        note_mk="Препроектирано од Гаус–Кригер EPSG:6316. Филтрирано на десетте општини. Не е жива водоносна состојба.",
        crs="EPSG:4326 (from EPSG:6316)",
    )


def fetch_weather() -> dict[str, Any]:
    params = {
        "latitude": 41.9975,
        "longitude": 21.4314,
        "current": "temperature_2m,relative_humidity_2m,wind_speed_10m,wind_direction_10m,weather_code",
        "wind_speed_unit": "ms",
        "timezone": "Europe/Skopje",
    }
    url = f"{OPEN_METEO}?{urlencode(params)}"
    payload = download(url, RAW_DIR / "open-meteo.json")
    body = json.loads(payload.decode("utf-8"))
    slim = {
        "attribution": "Weather data by Open-Meteo.com",
        "attribution_url": "https://open-meteo.com/",
        "latitude": body.get("latitude"),
        "longitude": body.get("longitude"),
        "timezone": body.get("timezone"),
        "current": body.get("current"),
        "live": False,
        "note": "One cached snapshot for the exercise. Not a live weather feed.",
    }
    write_json(PROCESSED_DIR / "weather-open-meteo.json", slim)
    return record(
        source_id="open-meteo",
        title_en="Open-Meteo weather and wind at Skopje centre",
        title_mk="Open-Meteo време и ветер во центарот на Скопје",
        source="Open-Meteo",
        url="https://open-meteo.com/",
        license_name="CC BY 4.0",
        license_url="https://creativecommons.org/licenses/by/4.0/",
        payload=payload,
        processed="data/processed/weather-open-meteo.json",
        feature_count=1,
        note_en="Cached snapshot. Weather data by Open-Meteo.com. Not used as a fire-spread model input in this prototype.",
        note_mk="Кеширан снимак. Податоци за време од Open-Meteo.com. Не се користат како влез за модел на пожар.",
    )


def fetch_pulse_eco() -> dict[str, Any]:
    sensors = download(PULSE_SENSORS, RAW_DIR / "pulse-eco-sensors.json")
    current = download(PULSE_CURRENT, RAW_DIR / "pulse-eco-current.json")
    sites = json.loads(sensors.decode("utf-8"))
    readings = json.loads(current.decode("utf-8"))
    if not isinstance(sites, list):
        sites = []
    if not isinstance(readings, list):
        readings = []
    features = []
    for site in sites:
        try:
            if site.get("longitude") is not None and site.get("latitude") is not None:
                lon = float(site["longitude"])
                lat = float(site["latitude"])
            else:
                position = str(site.get("position") or "")
                lat_s, lon_s = [part.strip() for part in position.split(",", 1)]
                lat = float(lat_s)
                lon = float(lon_s)
        except (TypeError, ValueError):
            continue
        if not in_city_bbox(lon, lat):
            continue
        features.append(
            point_feature(
                lon,
                lat,
                {
                    "kind": "pulse-eco",
                    "sensor_id": site.get("sensorId") or site.get("id"),
                    "type": site.get("type"),
                    "description": site.get("description") or site.get("position") or "",
                    "source": "pulse.eco Skopje",
                    "live": False,
                },
            )
        )
    slim = {
        "live": False,
        "note": "One cached sensor list plus one current-reading snapshot. Not a live air-quality feed.",
        "sensor_count": len(features),
        "reading_count": len(readings),
        "sites": {"type": "FeatureCollection", "features": features},
        "snapshot": readings[:400],
    }
    write_json(PROCESSED_DIR / "pulse-eco.json", slim)
    return record(
        source_id="pulse-eco",
        title_en="pulse.eco Skopje sensor sites (cached snapshot)",
        title_mk="pulse.eco Скопје сензорски места (кеширан снимак)",
        source="pulse.eco",
        url="https://skopje.pulse.eco/restapi",
        license_name="Public REST API; © pulse.eco",
        license_url="https://skopje.pulse.eco/license",
        payload=sensors + b"\n" + current,
        processed="data/processed/pulse-eco.json",
        feature_count=len(features),
        note_en="Sites inside the urban bbox plus one current snapshot. Not a live feed.",
        note_mk="Места во урбаниот bbox и еден тековен снимак. Не е жив фид.",
    )


def _quake_feature(event: dict[str, Any], origin: str) -> dict[str, Any] | None:
    geometry = event.get("geometry") or {}
    coords = geometry.get("coordinates")
    if not isinstance(coords, list) or len(coords) < 2:
        return None
    lon, lat = float(coords[0]), float(coords[1])
    props = event.get("properties") or {}
    return point_feature(
        lon,
        lat,
        {
            "kind": "earthquake",
            "origin": origin,
            "time": props.get("time") or props.get("origin_time") or props.get("time"),
            "mag": props.get("mag") or props.get("magtype") or props.get("magnitude"),
            "place": props.get("place") or props.get("flynn_region") or props.get("title") or "",
            "url": props.get("url") or props.get("eventid") or "",
            "ids": props.get("ids") or "",
        },
    )


def fetch_earthquakes() -> dict[str, Any]:
    west, south, east, north = SKOPJE_CITY_BBOX
    usgs_params = {
        "format": "geojson",
        "starttime": "1900-01-01",
        "endtime": "2026-12-31",
        "minlatitude": south - 0.15,
        "maxlatitude": north + 0.15,
        "minlongitude": west - 0.15,
        "maxlongitude": east + 0.15,
        "minmagnitude": 4,
        "orderby": "time-asc",
    }
    usgs = download(f"{USGS}?{urlencode(usgs_params)}", RAW_DIR / "usgs-earthquakes.json")
    usgs_body = json.loads(usgs.decode("utf-8"))
    features: list[dict[str, Any]] = []
    for event in usgs_body.get("features") or []:
        item = _quake_feature(event, "USGS")
        if item:
            features.append(item)
    emsc_payload = b""
    emsc_params = {
        "format": "json",
        "start": "1998-01-01",
        "minlat": south - 0.15,
        "maxlat": north + 0.15,
        "minlon": west - 0.15,
        "maxlon": east + 0.15,
        "minmag": 3.5,
        "limit": 200,
    }
    try:
        emsc_payload = download(f"{EMSC}?{urlencode(emsc_params)}", RAW_DIR / "emsc-earthquakes.json")
        emsc_body = json.loads(emsc_payload.decode("utf-8"))
        for event in emsc_body.get("features") or []:
            item = _quake_feature(event, "EMSC")
            if item:
                features.append(item)
    except httpx.HTTPError:
        emsc_payload = b""
    def _year(value: object) -> int | None:
        try:
            stamp = int(value)
            if abs(stamp) > 10_000_000_000:
                stamp //= 1000
            return (datetime(1970, 1, 1, tzinfo=timezone.utc) + timedelta(seconds=stamp)).year
        except (TypeError, ValueError, OSError, OverflowError):
            text = str(value)
            return int(text[:4]) if text[:4].isdigit() else None

    has_1963 = any(_year(f["properties"].get("time")) == 1963 for f in features)
    write_json(
        PROCESSED_DIR / "earthquakes.geojson",
        {
            "type": "FeatureCollection",
            "features": features,
            "includes_1963": has_1963,
            "note": "USGS from 1900 (M>=4). EMSC from 1998 only. Not a seismic hazard map.",
        },
    )
    return record(
        source_id="earthquakes",
        title_en="Earthquake catalogue (USGS, EMSC after 1998)",
        title_mk="Каталог на земјотреси (USGS, EMSC по 1998)",
        source="USGS Earthquake Catalog; EMSC Seismic Portal",
        url="https://earthquake.usgs.gov/fdsnws/event/1/",
        license_name="USGS public domain; EMSC CC BY 4.0",
        license_url="https://www.usgs.gov/information-policies-and-instructions/copyrights-and-credits",
        payload=usgs + emsc_payload,
        processed="data/processed/earthquakes.geojson",
        feature_count=len(features),
        note_en="Includes the 1963 Skopje event when USGS returns it. EMSC does not cover 1963. Not a live alert.",
        note_mk="Го вклучува земјотресот од 1963 кога USGS го враќа. EMSC не покрива 1963. Не е живо тревожење.",
    )


def fetch_jrc_flood() -> dict[str, Any]:
    west, south, east, north = SKOPJE_CITY_BBOX
    params = {
        "SERVICE": "WMS",
        "VERSION": "1.1.1",
        "REQUEST": "GetMap",
        "LAYERS": "floods:floodMapGL_rp100y",
        "BBOX": f"{west},{south},{east},{north}",
        "SRS": "EPSG:4326",
        "WIDTH": "1024",
        "HEIGHT": "512",
        "FORMAT": "image/png",
        "TRANSPARENT": "true",
    }
    url = f"{JRC_WMS}?{urlencode(params)}"
    try:
        payload = download(url, RAW_DIR / "jrc-flood-rp100.png", timeout_s=60)
    except httpx.HTTPError as exc:
        write_json(PROCESSED_DIR / "flood-jrc.geojson", empty_collection())
        return missing(
            "jrc-flood",
            "JRC global flood hazard RP100 (clip)",
            "JRC глобална поплавна опасност RP100 (исечок)",
            JRC_WMS,
            f"WMS clip was not retrieved ({exc}). No flood polygons were invented. Optional DEM hillshade was not built.",
        )
    if payload[:8] != b"\x89PNG\r\n\x1a\n" and b"<ServiceException" in payload[:400]:
        write_json(PROCESSED_DIR / "flood-jrc.geojson", empty_collection())
        return missing(
            "jrc-flood",
            "JRC global flood hazard RP100 (clip)",
            "JRC глобална поплавна опасност RP100 (исечок)",
            url,
            "The WMS returned an exception. No flood polygons were invented.",
        )
    # The PNG is the clip. Vector polygons are not derived here (that would invent contours).
    write_json(
        PROCESSED_DIR / "flood-jrc.geojson",
        {
            "type": "FeatureCollection",
            "features": [
                {
                    "type": "Feature",
                    "geometry": {
                        "type": "Polygon",
                        "coordinates": [[
                            [west, south],
                            [east, south],
                            [east, north],
                            [west, north],
                            [west, south],
                        ]],
                    },
                    "properties": {
                        "kind": "jrc-flood-extent-frame",
                        "note": "Bounding box of the cached JRC WMS snapshot. Not a flood outline.",
                        "image": "data/raw/jrc-flood-rp100.png",
                    },
                }
            ],
        },
    )
    return record(
        source_id="jrc-flood",
        title_en="JRC flood hazard RP100 WMS snapshot",
        title_mk="JRC поплавна опасност RP100 WMS снимак",
        source="European Commission JRC flood hazard maps",
        url=url,
        license_name="JRC open data; cite the Commission",
        license_url="https://data.jrc.ec.europa.eu/",
        payload=payload,
        processed="data/raw/jrc-flood-rp100.png",
        feature_count=1,
        note_en="Cached WMS snapshot for the urban bbox. The polygon in GeoJSON is the request frame, not a mapped flood. DEM hillshade was not generated (no local COG clip).",
        note_mk="Кеширан WMS снимак за урбаниот bbox. Полигонот е рамката на барањето, не нацртана поплава. DEM hillshade не е генериран.",
        kind="real",
    )


def run_all() -> list[dict[str, Any]]:
    steps = [
        fetch_age_bands,
        fetch_osm_pois,
        fetch_osm_buildings,
        fetch_landslides,
        fetch_torrents,
        fetch_wells,
        fetch_weather,
        fetch_pulse_eco,
        fetch_earthquakes,
        fetch_jrc_flood,
    ]
    rows: list[dict[str, Any]] = []
    for step in steps:
        try:
            rows.append(step())
        except Exception as exc:  # noqa: BLE001 — keep other datasets if one source is down
            rows.append(missing(step.__name__, step.__name__, step.__name__, "", str(exc)))
    return rows
