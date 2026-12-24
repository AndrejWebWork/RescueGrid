"""Rank simulated pickup points against one wildfire point.

Large and medium classes receive a distance allowance so a small nearby pond
does not automatically beat a large reservoir a few kilometres farther away.
The allowance is a scenario rule: large 6 km, medium 3 km, small 0.
"""

from __future__ import annotations

from app.domain.traversal import haversine_m
from app.domain.water import WaterMetrics, WaterRecommendation, WaterSource, Wildfire

ALLOWANCE_KM = {"large": 6.0, "medium": 3.0, "small": 0.0}


def distance_km(fire: Wildfire, source: WaterSource) -> float:
    return haversine_m(fire.lon, fire.lat, source.lon, source.lat) / 1000.0


def suitable(source: WaterSource) -> tuple[bool, str]:
    if not source.usable_for_helicopter:
        return False, "Not marked usable for a helicopter in this exercise."
    if source.status == "dry":
        return False, "Simulated status is dry."
    if source.status == "contaminated":
        return False, "Simulated status is contaminated."
    if source.status == "unknown":
        return False, "Status is unknown, so the point is not recommended."
    if source.status == "low":
        return True, "Usable, but the simulated status is low."
    if source.status == "available":
        return True, "Usable and simulated status is available."
    return False, "Status is not a pickup status."


def recommend(fire: Wildfire, sources: list[WaterSource], *, limit: int = 5) -> tuple[list[WaterRecommendation], WaterMetrics]:
    ranked: list[tuple[float, float, WaterSource, str]] = []
    suitable_distances = []
    available = 0
    dry_or_unusable = 0
    for source in sources:
        distance = distance_km(fire, source)
        ok, because = suitable(source)
        if distance <= fire.radius_km and source.status == "available" and source.usable_for_helicopter:
            available += 1
        if distance <= fire.radius_km and not ok:
            dry_or_unusable += 1
        if not ok or distance > fire.radius_km:
            continue
        score = distance - ALLOWANCE_KM[source.capacity_class]
        ranked.append((score, distance, source, because))
        suitable_distances.append(distance)
    ranked.sort(key=lambda item: (item[0], item[1], item[2].id))
    rows = []
    for score, distance, source, because in ranked[:limit]:
        rows.append(
            WaterRecommendation(
                source_id=source.id,
                name=source.name,
                distance_km=round(distance, 2),
                status=source.status,
                capacity_class=source.capacity_class,
                suitable=True,
                reason=(
                    f"{because} About {distance:.1f} km from the simulated fire. "
                    f"Class {source.capacity_class} (allowance {ALLOWANCE_KM[source.capacity_class]:.0f} km, score {score:.1f}). "
                    f"{source.access_notes} Not a flight order."
                ),
            )
        )
    nearest = min(suitable_distances) if suitable_distances else None
    mean = sum(suitable_distances) / len(suitable_distances) if suitable_distances else None
    metrics = WaterMetrics(
        radius_km=fire.radius_km,
        available_in_radius=available,
        suitable_in_radius=len(suitable_distances),
        mean_distance_km=None if mean is None else round(mean, 2),
        nearest_suitable_km=None if nearest is None else round(nearest, 2),
        dry_or_unusable=dry_or_unusable,
    )
    return rows, metrics


def geojson(sources: list[WaterSource]) -> dict:
    return {
        "type": "FeatureCollection",
        "features": [
            {
                "type": "Feature",
                "geometry": {"type": "Point", "coordinates": [source.lon, source.lat]},
                "properties": {
                    "id": source.id,
                    "kind": "water",
                    "name": source.name,
                    "status": source.status,
                    "ownership": source.ownership,
                    "capacity_class": source.capacity_class,
                    "usable_for_helicopter": source.usable_for_helicopter,
                    "temporary": source.temporary,
                },
            }
            for source in sources
        ],
    }
