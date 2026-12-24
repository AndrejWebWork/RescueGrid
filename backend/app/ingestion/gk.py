"""Gauss–Krüger (Macedonia State Coordinate System) to WGS84.

City of Skopje environment tables on data.gov.mk store X as northing and Y as
easting in EPSG:6316 (MGI 1901 / Balkans zone 7).
"""

from __future__ import annotations

from functools import lru_cache

from pyproj import Transformer

GAUSS_KRUGER_CRS = "EPSG:6316"


@lru_cache(maxsize=1)
def _to_wgs84() -> Transformer:
    return Transformer.from_crs(GAUSS_KRUGER_CRS, "EPSG:4326", always_xy=True)


@lru_cache(maxsize=1)
def _utm34n() -> Transformer:
    return Transformer.from_crs("EPSG:32634", "EPSG:4326", always_xy=True)


def gk_to_lonlat(easting: float, northing: float) -> tuple[float, float]:
    lon, lat = _to_wgs84().transform(easting, northing)
    return float(lon), float(lat)


def utm34n_to_lonlat(easting: float, northing: float) -> tuple[float, float]:
    lon, lat = _utm34n().transform(easting, northing)
    return float(lon), float(lat)
