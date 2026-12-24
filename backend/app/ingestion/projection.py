"""Lengths for the Skopje OSM import.

Geographic coordinates stay in EPSG:4326. Distances for that import are
measured in EPSG:32634 (UTM zone 34N) so a district-sized extract does not
use degree-length shortcuts. The schematic twin still uses haversine; see
ADR 0002.
"""

from __future__ import annotations

from functools import lru_cache

from pyproj import Transformer


SKOPJE_PROJECTED_CRS = "EPSG:32634"


@lru_cache(maxsize=1)
def _to_utm34n() -> Transformer:
    return Transformer.from_crs("EPSG:4326", SKOPJE_PROJECTED_CRS, always_xy=True)


def utm34n_length_m(coordinates: list[tuple[float, float]]) -> float:
    """Sum segment lengths. `coordinates` are (longitude, latitude) in EPSG:4326."""
    if len(coordinates) < 2:
        return 0.0
    transform = _to_utm34n()
    total = 0.0
    east, north = transform.transform(coordinates[0][0], coordinates[0][1])
    for lon, lat in coordinates[1:]:
        nxt_east, nxt_north = transform.transform(lon, lat)
        total += ((nxt_east - east) ** 2 + (nxt_north - north) ** 2) ** 0.5
        east, north = nxt_east, nxt_north
    return total


def assert_skopje_area(bbox: list[float]) -> None:
    """Refuse a box that is not a Skopje-area district extract."""
    west, south, east, north = bbox
    if west >= east or south >= north:
        raise ValueError("BBox is empty or inverted")
    # City of Skopje spans roughly 0.28° longitude. A national extract stays refused.
    if east - west > 0.40 or north - south > 0.40:
        raise ValueError("BBox is larger than the Skopje urban extract (0.40 degrees)")
    if west < 20.5 or east > 22.0 or south < 41.5 or north > 42.3:
        raise ValueError("This importer accepts a Skopje-area bbox only (lon 20.5–22, lat 41.5–42.3)")
