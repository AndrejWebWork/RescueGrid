"""Simulated water pickup points for a wildfire exercise.

Statuses are not hydrological readings. A suitable point is not clearance to fly
or to scoop.
"""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


WaterType = Literal["lake", "reservoir", "pond", "river_section", "artificial_basin"]
Ownership = Literal["state", "private", "municipal", "unknown"]
CapacityClass = Literal["small", "medium", "large"]
WaterStatus = Literal["available", "low", "dry", "contaminated", "unknown"]


class WaterSource(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: str
    name: str
    lon: float
    lat: float
    type: WaterType
    ownership: Ownership
    usable_for_helicopter: bool
    capacity_class: CapacityClass
    estimated_volume_m3: int | None = Field(default=None, ge=0)
    access_notes: str
    status: WaterStatus
    last_updated: str
    region: str = "north_macedonia"
    country: str = "North Macedonia"
    temporary: bool = False
    simulation_only: Literal[True] = True
    note: str = (
        "Simulated status for a research exercise. Not a gauge reading, not a "
        "navigation fix, and not permission to use the water."
    )


class Wildfire(BaseModel):
    """A simulated fire perimeter reduced to one working point."""

    model_config = ConfigDict(extra="forbid")

    id: str
    name: str
    lon: float
    lat: float
    radius_km: float = Field(gt=0)
    note: str = "Simulated wildfire. Not a report of a real fire."
    simulation_only: Literal[True] = True


class WaterRecommendation(BaseModel):
    model_config = ConfigDict(extra="forbid")

    source_id: str
    name: str
    distance_km: float
    status: WaterStatus
    capacity_class: CapacityClass
    suitable: bool
    reason: str


class WaterMetrics(BaseModel):
    model_config = ConfigDict(extra="forbid")

    radius_km: float
    available_in_radius: int
    suitable_in_radius: int
    mean_distance_km: float | None
    nearest_suitable_km: float | None
    dry_or_unusable: int
