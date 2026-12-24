"""Rough public water surfaces for a simulated fire season.

Coordinates are rounded and can be off by kilometres. Volumes are not stored:
the exercise uses a capacity class so a precise cubic-metre figure is not
mistaken for a survey. Add a Balkan point by appending a row with region
'balkan' and the country name. Status values are simulated.
"""

from __future__ import annotations

from app.domain.water import WaterSource, Wildfire

STAMP = "simulated-2026-07-15"
NOTE = (
    "Rounded public location. Status is simulated for this exercise, including "
    "under the drought switch. Not a hydrological measurement."
)


def _source(
    source_id: str,
    name: str,
    lon: float,
    lat: float,
    kind: str,
    ownership: str,
    usable: bool,
    capacity: str,
    status: str,
    access: str,
    *,
    region: str = "north_macedonia",
    country: str = "North Macedonia",
) -> WaterSource:
    return WaterSource(
        id=source_id,
        name=name,
        lon=lon,
        lat=lat,
        type=kind,  # type: ignore[arg-type]
        ownership=ownership,  # type: ignore[arg-type]
        usable_for_helicopter=usable,
        capacity_class=capacity,  # type: ignore[arg-type]
        estimated_volume_m3=None,
        access_notes=access,
        status=status,  # type: ignore[arg-type]
        last_updated=STAMP,
        region=region,
        country=country,
        note=NOTE,
    )


def baseline_sources() -> list[WaterSource]:
    return [
        _source("matka", "Matka reservoir", 21.30, 41.95, "reservoir", "state", True, "large", "available", "Canyon walls. Simulated scoop assumed only on the open reach."),
        _source("kozjak", "Kozjak reservoir", 21.19, 41.88, "reservoir", "state", True, "large", "available", "Large Treska impoundment. Approach is an estimate, not a surveyed path."),
        _source("sveta_petka", "Sveta Petka reservoir", 21.31, 41.93, "reservoir", "state", True, "medium", "available", "Between Matka and Kozjak. Simulated access is open."),
        _source("treska_narrow", "Treska narrow reach", 21.35, 41.97, "river_section", "state", False, "small", "available", "Narrow reach and terrain. Not assumed scoopable."),
        _source("vardar_centre", "Vardar city reach", 21.43, 41.99, "river_section", "state", False, "medium", "low", "Bridges and built banks. Not a helicopter pickup in this exercise."),
        _source("vardar_saraj", "Vardar upstream of Saraj", 21.36, 42.01, "river_section", "state", False, "small", "low", "Shallow urban-edge reach. Obstacles assumed."),
        _source("vodno_pond", "Vodno private pond", 21.45, 41.97, "pond", "private", True, "small", "available", "Operator-scale pond near the sample fire. Dries in the drought case."),
        _source("petrovec_basin", "Petrovec artificial basin", 21.62, 41.96, "artificial_basin", "municipal", True, "small", "available", "Synthetic training basin. Not a mapped airfield water supply."),
        _source("lipkovo", "Lipkovo reservoir", 21.58, 42.16, "reservoir", "state", True, "medium", "available", "North of Skopje. Rounded location."),
        _source("glaznja", "Glaznja reservoir", 21.55, 42.22, "reservoir", "state", True, "small", "low", "Smaller impoundment. Simulated low before drought."),
        _source("mladost", "Mladost reservoir", 21.78, 41.72, "reservoir", "state", True, "medium", "available", "Near Veles. Rounded location."),
        _source("tikves", "Tikves reservoir", 21.95, 41.40, "reservoir", "state", True, "large", "available", "Large lake. Farther from the sample Skopje fire."),
        _source("mantovo", "Mantovo reservoir", 22.45, 41.55, "reservoir", "state", True, "medium", "available", "East of the sample fire. Rounded location."),
        _source("turija", "Turija reservoir", 22.35, 41.62, "reservoir", "state", True, "medium", "available", "Rounded location. Capacity class only."),
        _source("kalimanci", "Kalimanci reservoir", 22.62, 41.98, "reservoir", "state", True, "large", "available", "Eastern reservoir. Rounded location."),
        _source("berovo", "Berovo lake", 22.85, 41.70, "lake", "municipal", True, "small", "available", "Small lake. Drought case marks it dry."),
        _source("strezevo", "Strezevo reservoir", 21.20, 41.15, "reservoir", "state", True, "medium", "available", "Near Bitola. Rounded location."),
        _source("mavrovo", "Mavrovo lake", 20.73, 41.69, "reservoir", "state", True, "large", "available", "Western lake. Not the nearest water for a Skopje fire."),
        _source("debar", "Debar lake", 20.52, 41.52, "reservoir", "state", True, "large", "available", "Rounded location on the western impoundment."),
        _source("ohrid", "Ohrid lake", 20.80, 41.10, "lake", "state", False, "large", "available", "Large protected lake. Scooping is not assumed in this exercise."),
        _source("prespa", "Prespa lake", 20.95, 40.95, "lake", "state", False, "large", "available", "Protected transboundary lake. Scooping is not assumed."),
        _source("dojran", "Dojran lake", 22.75, 41.20, "lake", "state", True, "medium", "low", "Shallow lake. Drought case marks it dry."),
        _source("unknown_pool", "Unnamed hill pool", 21.28, 42.05, "pond", "unknown", False, "small", "unknown", "Ownership and depth unknown. Not recommended."),
    ]


def baseline_fires() -> list[Wildfire]:
    return [
        Wildfire(
            id="wf-vodno",
            name="Simulated Vodno slope fire",
            lon=21.40,
            lat=41.96,
            radius_km=25,
            note="Invented fire point near Skopje for the exercise. Not a report of a real wildfire.",
        )
    ]


def apply_drought(sources: list[WaterSource]) -> list[WaterSource]:
    """A dry season. Large state reservoirs stay available. Smaller surfaces fall."""
    updated = []
    for source in sources:
        status = source.status
        if source.capacity_class == "large" and source.type in {"lake", "reservoir"} and source.ownership == "state":
            status = "available" if source.usable_for_helicopter else source.status
        elif source.capacity_class == "small" or source.type in {"pond", "river_section"}:
            status = "dry"
        elif source.status == "available":
            status = "low"
        updated.append(source.model_copy(update={"status": status, "last_updated": "simulated-drought"}))
    return updated
