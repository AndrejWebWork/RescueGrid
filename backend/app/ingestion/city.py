"""Skopje urban exercise on a local OSM extract.

The schematic twin stays in place for the existing S00–S08 measurements.
This module adds a separate network when data/raw/skopje-city.osm is present.
The graph is rebuilt in memory at startup and is not written back to Postgres.
"""

from __future__ import annotations

import sys
from pathlib import Path

from app.config import DATA_DIR
from app.domain.medical import (
    CasualtyGroup,
    FailureMode,
    Hospital,
    InjuryType,
    MedicalCase,
    MedicalIncident,
    MedicalResource,
    Severity,
)
from app.domain.models import DemandGroup, Incident, IncidentType, Network, Node, Resources, Scenario, Shelter, TransportMode, seal_scenario
from app.simulation.fleet import seed_city_units
from app.ingestion.osm import REQUIRED_BRIDGE_TOKENS, SKOPJE_CITY_BBOX, load_osm_file
from app.ingestion.population import CENSUS_SOURCE, CITY_POPULATION, EXERCISE_PEOPLE, MUNICIPALITIES, exercise_sample
from app.ingestion.validate import validate_network, validate_scenario
from app.medical.skopje_facilities import load_osm_hospitals, skopje_hospitals

VEHICLE = [TransportMode.vehicle, TransportMode.accessible_vehicle]
ASSIST = [TransportMode.accessible_vehicle]
ASSISTED_ZONES = {"cair", "suto"}

_SHELTERS = (
    ("park_hall", "City Park hall (synthetic)", 21.4190, 41.9935, 1400, 400),
    ("karpos_hall", "Karpos hall (synthetic)", 21.3880, 42.0040, 1400, 400),
    ("aerodrom_hall", "Aerodrom hall (synthetic)", 21.4780, 41.9860, 1600, 450),
    ("kisela_hall", "Kisela Voda hall (synthetic)", 21.4480, 41.9760, 1200, 350),
    ("gjorce_hall", "Gjorce Petrov hall (synthetic)", 21.3580, 42.0080, 1100, 320),
)


def missing_bridges(network: Network) -> list[str]:
    blob = " ".join(f"{edge.name} {edge.failure_domain}" for edge in network.edges if edge.bridge).casefold()
    missing = []
    for label, tokens in REQUIRED_BRIDGE_TOKENS:
        if not any(token in blob for token in tokens):
            missing.append(label)
    return missing


def _vehicle_ids(network: Network) -> set[str]:
    found: set[str] = set()
    for edge in network.edges:
        if any(mode == TransportMode.vehicle for mode in edge.modes):
            found.add(edge.from_node)
            found.add(edge.to_node)
    return found or {node.id for node in network.nodes}


def nearest_node(network: Network, lon: float, lat: float, used: set[str], pool: set[str]) -> Node:
    best: Node | None = None
    best_distance = float("inf")
    for node in network.nodes:
        if node.id in used or node.id not in pool:
            continue
        distance = (node.lon - lon) ** 2 + (node.lat - lat) ** 2
        if distance < best_distance:
            best_distance = distance
            best = node
    if best is None:
        raise RuntimeError("The OSM graph has no free node to snap to")
    return best


def _decorate(network: Network, assignments: dict[str, tuple[str, str]]) -> Network:
    nodes = []
    for node in network.nodes:
        if node.id in assignments:
            kind, name = assignments[node.id]
            nodes.append(node.model_copy(update={"kind": kind, "name": name}))
        else:
            nodes.append(node)
    updated = network.model_copy(update={"nodes": nodes, "id": "skopje-osm", "name": "Skopje from OpenStreetMap"})
    validate_network(updated)
    return updated


def _bridge_edge_ids(network: Network, tokens: tuple[str, ...]) -> list[str]:
    hits = []
    for edge in network.edges:
        if not edge.bridge:
            continue
        blob = f"{edge.name} {edge.failure_domain}".casefold()
        if any(token in blob for token in tokens):
            hits.append(edge.id)
    return hits


CITY_TITLES = (
    "Скопје без прекин",
    "Земјотрес во Центар – оштетени мостови",
    "Голем пожар во Карпош – евакуација и хеликоптер",
    "Пожар во индустриска зона – затворени патишта",
    "Силен земјотрес – повеќе делници и преоптоварени болници",
    "Комбинирана криза: земјотрес и пожар",
    "Масовна евакуација – поплава на Вардар",
    "Блокирани клучни мостови",
)


def _scaled(value: int) -> int:
    """Keep synthetic props in proportion to the former 1% sample."""
    return round(value * EXERCISE_PEOPLE / round(CITY_POPULATION * 0.01))


def _groups(network: Network) -> list[DemandGroup]:
    sample = exercise_sample()
    groups = []
    for ident, english, macedonian, _population, _lon, _lat in MUNICIPALITIES:
        assisted = ident in ASSISTED_ZONES
        groups.append(
            DemandGroup(
                id=ident,
                zone=english,
                label=f"{english} / {macedonian} · попис 2021",
                origin_node=next(node.id for node in network.nodes if node.name == english),
                count=sample[ident],
                modes=list(ASSIST if assisted else VEHICLE),
                assistance=assisted,
                earliest_departure_s=0,
            )
        )
    return groups


def _shelters(network: Network) -> list[Shelter]:
    return [
        Shelter(
            id=ident,
            name=name,
            node=next(node.id for node in network.nodes if node.name == name),
            total_capacity=_scaled(total),
            accessible_capacity=_scaled(accessible),
            modes=list(VEHICLE) + [TransportMode.walk],
            note="Synthetic exercise shelter snapped to the OSM graph. Not an official shelter.",
        )
        for ident, name, _lon, _lat, total, accessible in _SHELTERS
    ]


def _close(network: Network, ident: str, minute: int, tokens: tuple[str, ...], note: str, lag_min: int = 1) -> Incident | None:
    edges = _bridge_edge_ids(network, tokens)
    if not edges:
        return None
    return Incident(
        id=ident,
        type=IncidentType.road_closure,
        edge_ids=edges,
        effective_at_s=minute * 60,
        report_at_s=(minute + lag_min) * 60,
        confidence=0.9,
        note=note,
    )


def _touching(network: Network, node_name: str) -> list[str]:
    node = next((item for item in network.nodes if item.name == node_name), None)
    if node is None:
        return []
    return [edge.id for edge in network.edges if node.id in {edge.from_node, edge.to_node}]


def _seal(network: Network, ident: str, name: str, seed: int, incidents: list[Incident | None], description: str) -> Scenario:
    people = sum(group.count for group in _groups(network))
    absent = missing_bridges(network)
    scenario = Scenario(
        id=ident,
        name=name,
        family="city",
        network_id=network.id,
        network_version=network.graph_version,
        seed=seed,
        horizon_s=40 * 60,
        tick_s=60,
        groups=_groups(network),
        shelters=_shelters(network),
        incidents=[item for item in incidents if item is not None],
        rescue_units=seed_city_units(network),
        resources=Resources(
            accessible_seats=_scaled(800),
            notes="Synthetic accessible seats scaled with the census total. Not a vehicle inventory.",
        ),
        description=description + f" Резидентно население {people:,} според Попис 2021, по општини.",
        assumptions=[
            f"Population reference: {CENSUS_SOURCE}",
            "Each municipality uses its published Census 2021 resident total. People are not placed at household addresses.",
            "Representative points sit inside each municipality and snap to the nearest driving node.",
            "Shelters are scenario props. They are not official shelters.",
            "Road geometry, one-way flags and bridge names come from the OSM extract. Capacities are estimated from the highway tag.",
            "© OpenStreetMap contributors, ODbL. The extract is a local research copy.",
            "A modeled bridge is not a statement that it is open, closed, or safe.",
            "Hospital bed figures, where shown, are published approximations. See each facility note.",
            "The helicopter is a map animation. It is not an air asset and not a dispatch.",
            "Police, fire and ambulance icons are a small labelled synthetic fleet. They are not a city inventory.",
        ]
        + ([f"Required bridge names not found in this extract: {', '.join(absent)}."] if absent else ["Stone Bridge, Goce Delchev Bridge, Bridge of Arts and Bridge of Civilizations are present as named OSM bridge ways."]),
    )
    scenario = seal_scenario(scenario)
    validate_scenario(scenario, network)
    return scenario


def build_named_scenarios(network: Network) -> list[Scenario]:
    stone = ("камен мост", "stone bridge", "kamen most")
    arts = ("уметноста", "bridge of art", "art bridge")
    goce = ("гоце делчев", "goce delchev", "goce delčev")
    civil = ("цивилизациите", "civilization",)
    sim = "Симулација. Не е извештај од терен."
    quake = [
        _close(network, "stone", 3, stone, f"{sim} Камен мост се затвора во минута 3."),
        _close(network, "arts", 3, arts, f"{sim} Мост на уметноста се затвора во минута 3."),
    ]
    park = next((item for item in _SHELTERS if item[0] == "park_hall"), None)
    if park:
        quake.append(
            Incident(
                id="park_hall_loss",
                type=IncidentType.shelter_capacity_loss,
                shelter_id="park_hall",
                capacity_factor=0.3,
                effective_at_s=15 * 60,
                report_at_s=16 * 60,
                note=f"{sim} Градски парк останува отворен со намален капацитет.",
            )
        )
    karpos_edges = _touching(network, "Karpos")
    industrial = _touching(network, "Gazi Baba")
    aerodrom = _touching(network, "Aerodrom")
    rows: list[Scenario] = [
        _seal(network, "skopje-quiet", CITY_TITLES[0], 1, [], "Скопје без прекин. Истата населба се движи по отворена мрежа."),
        _seal(
            network,
            "skopje-quake-centar",
            CITY_TITLES[1],
            2,
            quake,
            "Земјотрес во Центар. Минута 3: Камен мост и Мост на уметноста. Минута 15: Градски парк со намален капацитет. Гоце Делчев останува отворен. Притисок врз 8 Септември и Мајка Тереза.",
        ),
        _seal(
            network,
            "skopje-fire-karpos",
            CITY_TITLES[2],
            3,
            [
                Incident(
                    id="karpos_roads",
                    type=IncidentType.road_closure,
                    edge_ids=karpos_edges[:12],
                    effective_at_s=5 * 60,
                    report_at_s=6 * 60,
                    note=f"{sim} Делници до јазолот Карпош се затворени во минута 5.",
                )
            ]
            if karpos_edges
            else [],
            "Голем пожар во Карпош. Минута 5: затворени патишта околу јазолот. Хеликоптерот е само анимација кон воден извор. Козле и Ремедика се под респираторен притисок.",
        ),
        _seal(
            network,
            "skopje-fire-industrial",
            CITY_TITLES[3],
            4,
            [
                Incident(
                    id="gazi_roads",
                    type=IncidentType.road_closure,
                    edge_ids=industrial[:12],
                    effective_at_s=5 * 60,
                    report_at_s=6 * 60,
                    note=f"{sim} Индустриска зона, Гази Баба, минута 5.",
                ),
                Incident(
                    id="aerodrom_slow",
                    type=IncidentType.capacity_reduction,
                    edge_ids=aerodrom[:8],
                    capacity_factor=0.4,
                    effective_at_s=15 * 60,
                    report_at_s=16 * 60,
                    note=f"{sim} Аеродром, намален капацитет од минута 15.",
                )
                if aerodrom
                else None,
            ],
            "Пожар во индустриска зона. Минута 5: Гази Баба. Минута 15: Аеродром со намален капацитет. Притисок врз Ремедика.",
        ),
        _seal(
            network,
            "skopje-quake-major",
            CITY_TITLES[4],
            5,
            [
                _close(network, "stone", 5, stone, f"{sim} Камен мост, минута 5."),
                _close(network, "goce", 5, goce, f"{sim} Гоце Делчев, минута 5."),
                _close(network, "civil", 5, civil, f"{sim} Мост на цивилизациите, минута 5."),
            ],
            "Силен земјотрес. Минута 5: Камен мост, Гоце Делчев и Мост на цивилизациите. Минута 15: 8 Септември со намалени кревети, интензивна на Мајка Тереза без објавен број.",
        ),
        _seal(
            network,
            "skopje-combined",
            CITY_TITLES[5],
            6,
            [
                _close(network, "stone", 3, stone, f"{sim} Камен мост, минута 3."),
                Incident(
                    id="kisela_shelter",
                    type=IncidentType.shelter_closure,
                    shelter_id="kisela_hall",
                    effective_at_s=20 * 60,
                    report_at_s=21 * 60,
                    note=f"{sim} Кисела Вода салата се затвора во минута 20.",
                ),
            ],
            "Комбинирана криза. Минута 3: Камен мост. Пожар со хеликоптерска анимација. Минута 20: засолништето во Кисела Вода се затвора.",
        ),
        _seal(
            network,
            "skopje-flood-vardar",
            CITY_TITLES[6],
            7,
            [
                _close(network, "stone", 5, stone, f"{sim} Камен мост, минута 5."),
                _close(network, "arts", 5, arts, f"{sim} Мост на уметноста, минута 5."),
                _close(network, "goce", 5, goce, f"{sim} Гоце Делчев, минута 5."),
                _close(network, "civil", 15, civil, f"{sim} Мост на цивилизациите, минута 15."),
            ],
            "Поплава на Вардар. Минута 5: Камен мост, Мост на уметноста и Гоце Делчев. Минута 15: Мост на цивилизациите.",
        ),
        _seal(
            network,
            "skopje-bridges-blocked",
            CITY_TITLES[7],
            8,
            [
                _close(network, "stone", 5, stone, f"{sim} Блокада на Камен мост. Не е нападна постапка."),
                _close(network, "arts", 5, arts, f"{sim} Блокада на Мост на уметноста. Не е нападна постапка."),
                _close(network, "goce", 5, goce, f"{sim} Блокада на Гоце Делчев. Не е нападна постапка."),
                _close(network, "civil", 5, civil, f"{sim} Блокада на Мост на цивилизациите. Не е нападна постапка."),
            ],
            "Симулирана блокада на четирите именувани моста во минута 5. Само вежба за пренасочување.",
        ),
    ]
    return rows


def prepare_network(network: Network) -> Network:
    pool = _vehicle_ids(network)
    used: set[str] = set()
    assignments: dict[str, tuple[str, str]] = {}
    for ident, english, _macedonian, _population, lon, lat in MUNICIPALITIES:
        node = nearest_node(network, lon, lat, used, pool)
        used.add(node.id)
        assignments[node.id] = ("demand", english)
    for ident, name, lon, lat, _total, _accessible in _SHELTERS:
        node = nearest_node(network, lon, lat, used, pool)
        used.add(node.id)
        assignments[node.id] = ("shelter", name)
    updated = _decorate(network, assignments)
    absent = missing_bridges(updated)
    notes = list(updated.limitations)
    named = sorted({edge.name for edge in updated.edges if edge.bridge and edge.name})
    notes.append("The routable graph is the OSM driving skeleton plus every bridge way. Residential streets stay on the basemap.")
    notes.append(f"Named bridge ways in this extract: {len(named)}.")
    if absent:
        notes.append("Required bridge names not found: " + ", ".join(absent) + ".")
    else:
        notes.append("Required Vardar bridges were found by name: Stone Bridge, Goce Delchev, Bridge of Arts, Bridge of Civilizations.")
    return updated.model_copy(update={"limitations": notes})


def city_medical(scenario_id: str, network: Network) -> MedicalCase:
    rows = load_osm_hospitals(DATA_DIR / "processed" / "skopje-hospitals-osm.json")
    pool = _vehicle_ids(network)
    used = {node.id for node in network.nodes if node.kind in {"demand", "shelter"}}
    placed: list[Hospital] = []
    for hospital in skopje_hospitals(rows):
        if hospital.lon is None or hospital.lat is None:
            continue
        node = nearest_node(network, hospital.lon, hospital.lat, used, pool)
        used.add(node.id)
        placed.append(hospital.model_copy(update={"node": node.id}))
    origins = {node.name: node.id for node in network.nodes if node.kind == "demand"}
    casualties = []
    if "Centar" in origins:
        casualties.append(
            CasualtyGroup(id="centar_general", label="Centar aggregate (synthetic)", origin_node=origins["Centar"], count=8, severity=Severity.moderate, needs_icu=0)
        )
    if "Aerodrom" in origins:
        casualties.append(
            CasualtyGroup(id="aerodrom_general", label="Aerodrom aggregate (synthetic)", origin_node=origins["Aerodrom"], count=6, severity=Severity.severe, needs_icu=0)
        )
    if scenario_id in {"skopje-fire-karpos", "skopje-combined"} and "Karpos" in origins:
        casualties.append(
            CasualtyGroup(
                id="karpos_smoke",
                label="Karpos smoke (synthetic)",
                origin_node=origins["Karpos"],
                count=6,
                severity=Severity.moderate,
                injury_type=InjuryType.respiratory,
                needs_icu=1,
            )
        )
    medical_incidents: list[MedicalIncident] = []
    if scenario_id == "skopje-quake-major" and any(hospital.id == "eight-september" for hospital in placed):
        medical_incidents.append(
            MedicalIncident(
                id="september_beds",
                type="hospital_failure",
                hospital_id="eight-september",
                effective_at_s=15 * 60,
                report_at_s=16 * 60,
                bed_factor=0.4,
                failure_mode=FailureMode.beds,
                note="Simulated bed loss at 8 September. Published design capacity is not a live board.",
            )
        )
    if scenario_id == "skopje-quake-major" and any(hospital.id == "mother-teresa" for hospital in placed):
        medical_incidents.append(
            MedicalIncident(
                id="mother_icu",
                type="hospital_failure",
                hospital_id="mother-teresa",
                effective_at_s=15 * 60,
                report_at_s=16 * 60,
                icu_factor=0.0,
                failure_mode=FailureMode.icu,
                note="Simulated ICU loss. Bed count for this hospital stays unpublished.",
            )
        )
    resources = []
    if any(hospital.id == "eight-september" for hospital in placed):
        resources.append(
            MedicalResource(
                id="scenario_stock_september",
                kind="scenario_stock",
                hospital_id="eight-september",
                quantity=1,
                minimum=2,
                )
        )
    return MedicalCase(
        id=f"med-{scenario_id}",
        scenario_id=scenario_id,
        hospitals=placed,
        resources=resources,
        casualties=casualties,
        incidents=medical_incidents,
        assumptions=[
            "Facilities are real named hospitals. Coordinates prefer OpenStreetMap.",
            "Bed numbers are published approximations or are left unpublished. They are not a live bed board.",
            "Casualty groups are synthetic aggregates. No person-level record is stored.",
            "The stock row is a scenario shortage, not the hospital's inventory.",
        ],
    )


def attach_city_osm(store) -> str:
    """Load the gitignored city extract. Tests skip this unless RESCUE_LOAD_OSM=1."""
    import os

    if os.environ.get("VERCEL"):
        return "OSM city extract is local-only. Vercel serves the schematic catalog."
    if "pytest" in sys.modules and os.environ.get("RESCUE_LOAD_OSM") != "1":
        return "skipped during tests"
    path = DATA_DIR / "raw" / "skopje-city.osm"
    if not path.is_file():
        return "Skopje OSM extract is not on disk. The schematic twin remains."
    network, record = load_osm_file(path, "skopje-osm", "Skopje from OpenStreetMap", list(SKOPJE_CITY_BBOX))
    network = prepare_network(network)
    scenarios = build_named_scenarios(network)
    store.networks[network.id] = network
    for scenario in scenarios:
        store.scenarios[scenario.id] = scenario
    store.manifests[network.id] = record
    return f"loaded {len(network.nodes)} nodes, {len(network.edges)} edges, {len(scenarios)} named scenarios"
