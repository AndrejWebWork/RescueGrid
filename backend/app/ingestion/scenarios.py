"""Scenario families S00–S09. Seeds change timing only when jitter is requested."""

from __future__ import annotations

from app.domain.models import (
    DemandGroup,
    Incident,
    IncidentType,
    Resources,
    Scenario,
    Shelter,
    TransportMode,
    Weights,
    seal_scenario,
)
from app.ingestion.toy import build_access_network, build_toy_network
from app.ingestion.validate import validate_scenario

VEHICLE = [TransportMode.vehicle, TransportMode.accessible_vehicle]
ASSIST = [TransportMode.accessible_vehicle]


def _toy_groups() -> list[DemandGroup]:
    return [
        DemandGroup(
            id="early",
            zone="origin",
            label="Early departure",
            origin_node="O",
            count=50,
            modes=list(VEHICLE),
            earliest_departure_s=0,
        ),
        DemandGroup(
            id="late",
            zone="origin",
            label="Late departure",
            origin_node="O",
            count=50,
            modes=list(VEHICLE),
            earliest_departure_s=6 * 60,
        ),
        DemandGroup(
            id="stable",
            zone="south",
            label="South group",
            origin_node="B",
            count=30,
            modes=list(VEHICLE),
            earliest_departure_s=6 * 60,
        ),
    ]


def _toy_shelters() -> list[Shelter]:
    return [
        Shelter(
            id="north",
            name="North hall (synthetic)",
            node="S1",
            total_capacity=200,
            accessible_capacity=80,
            modes=list(VEHICLE),
        ),
        Shelter(
            id="south",
            name="South hall (synthetic)",
            node="S2",
            total_capacity=200,
            accessible_capacity=80,
            modes=list(VEHICLE),
        ),
    ]


def _incident(idn: str, **kwargs) -> Incident:
    return Incident(id=idn, simulation_only=True, source="scenario_generator", **kwargs)


def _jitter(seed: int, tick: int, enabled: bool) -> int:
    if not enabled:
        return tick
    return tick + (seed % 3)


def build_toy_scenario(family: str, seed: int = 1, *, jitter: bool = False) -> Scenario:
    network = build_toy_network()
    groups = _toy_groups()
    shelters = _toy_shelters()
    incidents: list[Incident] = []
    overrides: dict[str, int] = {}
    assumptions = [
        "Toy timings use a 60 s tick and a vehicle speed of 10 m/s.",
        "600 m takes one tick. The north bridge takes three ticks. The south road takes five.",
        "Planners do not observe an incident before its report time.",
        "A closure retreats a cohort to the upstream node. It does not complete the crossing.",
    ]
    description = family

    def at(tick: int) -> int:
        return _jitter(seed, tick, jitter) * 60

    if family == "S00":
        description = "No disruption. Capacity-feasible reference."
    elif family == "S01":
        description = "North bridge closes after the early group has entered it."
        incidents = [
            _incident(
                "close_bridge",
                type=IncidentType.road_closure,
                edge_ids=["e_as", "e_as_alt"],
                effective_at_s=at(2),
                report_at_s=at(2),
                confidence=0.95,
                note="Both spans share the stone_bridge failure domain.",
            )
        ]
    elif family == "S02":
        description = "Bridge closure followed by a south-road capacity cut."
        incidents = [
            _incident(
                "close_bridge",
                type=IncidentType.road_closure,
                edge_ids=["e_as", "e_as_alt"],
                effective_at_s=at(2),
                report_at_s=at(2),
                confidence=0.95,
            ),
            _incident(
                "cut_south",
                type=IncidentType.capacity_reduction,
                edge_ids=["e_bs"],
                effective_at_s=at(9),
                report_at_s=at(9),
                capacity_factor=0.25,
                confidence=0.9,
            ),
        ]
    elif family == "S03":
        description = "North shelter closes after the early group has arrived."
        incidents = [
            _incident(
                "close_north",
                type=IncidentType.shelter_closure,
                shelter_id="north",
                effective_at_s=at(5),
                report_at_s=at(5),
                confidence=1.0,
            )
        ]
    elif family == "S04":
        description = "Correlated closure of the bridge domain and then the south road."
        incidents = [
            _incident(
                "close_domain",
                type=IncidentType.road_closure,
                edge_ids=["e_as", "e_as_alt"],
                effective_at_s=at(2),
                report_at_s=at(2),
                confidence=0.92,
                note="Every edge in failure domain stone_bridge.",
            ),
            _incident(
                "close_south",
                type=IncidentType.road_closure,
                edge_ids=["e_bs"],
                effective_at_s=at(10),
                report_at_s=at(10),
                confidence=0.9,
            ),
        ]
    elif family == "S05":
        description = "Demand surge with a tight entry capacity on the roads out of the origin."
        groups = [
            group.model_copy(update={"count": group.count * 4}) if group.id != "stable" else group
            for group in groups
        ]
        overrides = {"e_oa": 30, "e_ob": 30}
        assumptions.append("Origin link capacity is cut to 30 people per minute as a scenario assumption.")
    elif family == "S06":
        description = "The bridge fails physically before a delayed, contradictory report arrives."
        incidents = [
            _incident(
                "physical_close",
                type=IncidentType.road_closure,
                edge_ids=["e_as", "e_as_alt"],
                effective_at_s=at(2),
                report_at_s=at(6),
                confidence=0.9,
                note="Report is late relative to the physical closure.",
            ),
            _incident(
                "false_open",
                type=IncidentType.contradictory_open,
                edge_ids=["e_as", "e_as_alt"],
                effective_at_s=at(6),
                report_at_s=at(6),
                confidence=0.55,
                note="Contradicts the closure report. Planner must not treat the road as verified open or verified closed.",
            ),
        ]
    elif family == "S08":
        description = "Every road closes at the start. No feasible route."
        incidents = [
            _incident(
                "close_all",
                type=IncidentType.road_closure,
                edge_ids=["e_oa", "e_as", "e_as_alt", "e_ob", "e_bs"],
                effective_at_s=0,
                report_at_s=0,
                confidence=1.0,
            )
        ]
    elif family == "S09":
        description = "Combined stress: delayed bridge report, shelter loss, and a modest surge."
        groups = [group.model_copy(update={"count": group.count * 2}) for group in groups]
        incidents = [
            _incident(
                "late_bridge",
                type=IncidentType.road_closure,
                edge_ids=["e_as", "e_as_alt"],
                effective_at_s=at(2),
                report_at_s=at(5),
                confidence=0.85,
            ),
            _incident(
                "lose_south",
                type=IncidentType.shelter_capacity_loss,
                shelter_id="south",
                effective_at_s=at(8),
                report_at_s=at(8),
                capacity_factor=0.2,
                confidence=0.8,
            ),
        ]
    else:
        raise ValueError(f"Unknown toy family {family}")

    scenario = Scenario(
        id=f"toy-{family.lower()}-s{seed}",
        name=f"Toy {family}",
        family=family,
        network_id=network.id,
        network_version=network.graph_version,
        seed=seed,
        horizon_s=16 * 60,
        tick_s=60,
        groups=groups,
        shelters=shelters,
        incidents=incidents,
        weights=Weights(),
        resources=Resources(accessible_seats=500),
        edge_capacity_per_min=overrides,
        description=description,
        assumptions=assumptions,
    )
    scenario = seal_scenario(scenario)
    validate_scenario(scenario, network)
    return scenario


def build_access_scenario(seed: int = 1) -> Scenario:
    network = build_access_network()
    scenario = Scenario(
        id=f"access-s07-s{seed}",
        name="Toy S07 accessible capacity",
        family="S07",
        network_id=network.id,
        network_version=network.graph_version,
        seed=seed,
        horizon_s=12 * 60,
        tick_s=60,
        groups=[
            DemandGroup(
                id="assisted",
                zone="origin",
                label="Assisted group",
                origin_node="O",
                count=20,
                modes=list(ASSIST),
                assistance=True,
                earliest_departure_s=0,
            ),
            DemandGroup(
                id="general",
                zone="origin",
                label="General group",
                origin_node="O",
                count=80,
                modes=[TransportMode.vehicle],
                assistance=False,
                earliest_departure_s=0,
            ),
        ],
        shelters=[
            Shelter(
                id="general_hall",
                name="Short hall (synthetic, no accessible places)",
                node="SG",
                total_capacity=200,
                accessible_capacity=0,
                modes=[TransportMode.vehicle, TransportMode.accessible_vehicle],
            ),
            Shelter(
                id="access_hall",
                name="Long hall (synthetic, accessible places)",
                node="SA",
                total_capacity=50,
                accessible_capacity=50,
                modes=[TransportMode.vehicle, TransportMode.accessible_vehicle],
            ),
        ],
        incidents=[],
        resources=Resources(accessible_seats=40, notes="40 synthetic accessible seats."),
        description="Limited accessible shelter places. The nearer hall has none.",
        assumptions=[
            "Assisted groups require an accessible vehicle and an accessible place.",
            "The short hall is closer by four minutes and has zero accessible capacity.",
        ],
    )
    scenario = seal_scenario(scenario)
    validate_scenario(scenario, network)
    return scenario


def build_skopje_scenario(family: str = "S02", seed: int = 1) -> Scenario:
    from app.ingestion.skopje import build_skopje_network

    network = build_skopje_network()
    shelters = [
        Shelter(
            id="karpos_hall",
            name="Karpos sports hall (synthetic)",
            node="karpos3",
            total_capacity=400,
            accessible_capacity=60,
            modes=list(VEHICLE) + [TransportMode.walk],
        ),
        Shelter(
            id="university_hall",
            name="Campus hall (synthetic)",
            node="university",
            total_capacity=500,
            accessible_capacity=80,
            modes=list(VEHICLE) + [TransportMode.walk],
        ),
        Shelter(
            id="park_hall",
            name="City Park hall (synthetic)",
            node="park",
            total_capacity=450,
            accessible_capacity=70,
            modes=list(VEHICLE) + [TransportMode.walk],
        ),
        Shelter(
            id="kisela_hall",
            name="Kisela Voda hall (synthetic)",
            node="kisela",
            total_capacity=350,
            accessible_capacity=40,
            modes=list(VEHICLE) + [TransportMode.walk],
        ),
        Shelter(
            id="aerodrom_hall",
            name="Aerodrom school hall (synthetic)",
            node="aerodrom",
            total_capacity=400,
            accessible_capacity=50,
            modes=list(VEHICLE) + [TransportMode.walk],
        ),
    ]
    groups = [
        DemandGroup(id="gjorce", zone="Gjorce Petrov", label="Gjorce sample", origin_node="gjorce", count=120, modes=list(VEHICLE), earliest_departure_s=0),
        DemandGroup(id="karpos", zone="Karpos", label="Karpos sample", origin_node="karpos2", count=160, modes=list(VEHICLE), earliest_departure_s=0),
        DemandGroup(id="tafta", zone="Taftalidze", label="Taftalidze sample", origin_node="taftalidze", count=90, modes=list(VEHICLE), earliest_departure_s=120),
        DemandGroup(id="chair", zone="Chair", label="Chair assisted sample", origin_node="chair", count=40, modes=list(ASSIST), assistance=True, earliest_departure_s=0),
        DemandGroup(id="bitpazar", zone="Bit Pazar", label="Bit Pazar sample", origin_node="bitpazar", count=110, modes=list(VEHICLE), earliest_departure_s=60),
        DemandGroup(id="debar", zone="Debar Maalo", label="Debar Maalo sample", origin_node="debar", count=100, modes=list(VEHICLE), earliest_departure_s=0),
        DemandGroup(id="vodno", zone="Vodno gate", label="Vodno sample", origin_node="vodno", count=80, modes=list(VEHICLE), earliest_departure_s=180),
        DemandGroup(id="lisice", zone="Novo Lisice", label="Lisice assisted sample", origin_node="lisice", count=36, modes=list(ASSIST), assistance=True, earliest_departure_s=0),
        DemandGroup(id="gazi", zone="Gazi Baba", label="Gazi Baba sample", origin_node="gazibaba", count=70, modes=list(VEHICLE), earliest_departure_s=60),
    ]
    incidents: list[Incident] = []
    if family == "S00":
        description = "Skopje schematic reference with no injected disruption."
    elif family == "S02":
        description = "Earthquake-inspired exercise: Stone Bridge closes, then the City Park hall loses capacity."
        incidents = [
            _incident(
                "stone_bridge",
                type=IncidentType.road_closure,
                edge_ids=["e_stone_s__stone_n", "e_stone_n__stone_s"],
                effective_at_s=180,
                report_at_s=240,
                confidence=0.9,
                note="Simulated closure of the Stone Bridge corridor. Not a structural assessment.",
            ),
            _incident(
                "park_loss",
                type=IncidentType.shelter_capacity_loss,
                shelter_id="park_hall",
                effective_at_s=420,
                report_at_s=480,
                capacity_factor=0.3,
                confidence=0.8,
                note="Synthetic remaining-capacity fraction. The hall is not a real shelter.",
            ),
        ]
    elif family == "S04":
        description = "Both schematic bridge corridors close."
        incidents = [
            _incident(
                "both_bridges",
                type=IncidentType.road_closure,
                edge_ids=[
                    "e_stone_s__stone_n",
                    "e_stone_n__stone_s",
                    "e_goce_n__goce_s",
                    "e_goce_s__goce_n",
                ],
                effective_at_s=300,
                report_at_s=360,
                confidence=0.88,
            )
        ]
    elif family == "S08":
        description = "All schematic links close. Used to confirm the planner does not invent a route."
        incidents = [
            _incident(
                "all_links",
                type=IncidentType.road_closure,
                edge_ids=[edge.id for edge in network.edges],
                effective_at_s=0,
                report_at_s=0,
                confidence=1.0,
            )
        ]
    else:
        raise ValueError(f"Skopje family {family} is not in the bundled set")

    scenario = Scenario(
        id=f"skopje-{family.lower()}-s{seed}",
        name=f"Skopje {family}",
        family=family,
        network_id=network.id,
        network_version=network.graph_version,
        seed=seed,
        horizon_s=40 * 60,
        tick_s=60,
        groups=groups,
        shelters=shelters,
        incidents=incidents,
        resources=Resources(accessible_seats=120),
        description=description,
        assumptions=[
            "Population counts are a synthetic district sample, not a census and not household locations.",
            "Shelters are scenario props. They are not official shelters.",
            "The hazard is an earthquake-inspired road and capacity scenario, not a ground-motion prediction.",
            "Travel time is length at 10 m/s for vehicles and 1.25 m/s for walking, rounded to 60 s ticks.",
            "Each link takes at least one tick, so short streets are slower here than in free-flow traffic.",
        ],
    )
    scenario = seal_scenario(scenario)
    validate_scenario(scenario, network)
    return scenario


TOY_FAMILIES = ["S00", "S01", "S02", "S03", "S04", "S05", "S06", "S08", "S09"]
SKOPJE_FAMILIES = ["S00", "S02", "S04", "S08"]
