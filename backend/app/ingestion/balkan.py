"""Coarse Balkan corridor graph.

City coordinates are rounded public city-centre estimates. Edge lengths are
haversine, not a road survey. The graph exists so specialty routing can leave
one city for another, including across a border. It is not a navigation network.
"""

from __future__ import annotations

from app.domain.models import (
    DemandGroup,
    Network,
    Node,
    Resources,
    RoadEdge,
    Scenario,
    Shelter,
    TransportMode,
    Weights,
    seal_scenario,
)
from app.domain.traversal import haversine_m
from app.ingestion.validate import validate_network, validate_scenario

MODES = [TransportMode.vehicle, TransportMode.accessible_vehicle]

# id, name, country, lon, lat. Rounded city centres, not campus surveys.
CITIES: list[tuple[str, str, str, float, float]] = [
    ("skopje", "Skopje", "North Macedonia", 21.43, 41.99),
    ("bitola", "Bitola", "North Macedonia", 21.33, 41.03),
    ("kumanovo", "Kumanovo", "North Macedonia", 21.71, 42.13),
    ("tetovo", "Tetovo", "North Macedonia", 20.97, 42.01),
    ("ohrid", "Ohrid", "North Macedonia", 20.80, 41.12),
    ("stip", "Stip", "North Macedonia", 22.20, 41.74),
    ("gevgelija", "Gevgelija", "North Macedonia", 22.51, 41.14),
    ("strumica", "Strumica", "North Macedonia", 22.64, 41.44),
    ("belgrade", "Belgrade", "Serbia", 20.46, 44.82),
    ("nis", "Nis", "Serbia", 21.90, 43.32),
    ("novi_sad", "Novi Sad", "Serbia", 19.83, 45.25),
    ("kragujevac", "Kragujevac", "Serbia", 20.92, 44.01),
    ("subotica", "Subotica", "Serbia", 19.67, 46.10),
    ("sofia", "Sofia", "Bulgaria", 23.32, 42.70),
    ("plovdiv", "Plovdiv", "Bulgaria", 24.75, 42.15),
    ("varna", "Varna", "Bulgaria", 27.91, 43.21),
    ("blagoevgrad", "Blagoevgrad", "Bulgaria", 23.10, 42.02),
    ("thessaloniki", "Thessaloniki", "Greece", 22.94, 40.64),
    ("athens", "Athens", "Greece", 23.73, 37.98),
    ("kozani", "Kozani", "Greece", 21.79, 40.30),
    ("tirana", "Tirana", "Albania", 19.82, 41.33),
    ("durres", "Durres", "Albania", 19.44, 41.32),
    ("korca", "Korce", "Albania", 20.78, 40.62),
    ("pristina", "Pristina", "Kosovo", 21.17, 42.67),
    ("prizren", "Prizren", "Kosovo", 20.74, 42.21),
    ("podgorica", "Podgorica", "Montenegro", 19.26, 42.44),
    ("sarajevo", "Sarajevo", "Bosnia and Herzegovina", 18.41, 43.86),
    ("banja_luka", "Banja Luka", "Bosnia and Herzegovina", 17.19, 44.77),
    ("mostar", "Mostar", "Bosnia and Herzegovina", 17.81, 43.34),
    ("zagreb", "Zagreb", "Croatia", 15.98, 45.81),
    ("split", "Split", "Croatia", 16.44, 43.51),
    ("rijeka", "Rijeka", "Croatia", 14.44, 45.33),
    ("osijek", "Osijek", "Croatia", 18.69, 45.55),
    ("ljubljana", "Ljubljana", "Slovenia", 14.51, 46.06),
    ("maribor", "Maribor", "Slovenia", 15.65, 46.55),
    ("bucharest", "Bucharest", "Romania", 26.10, 44.43),
    ("timisoara", "Timisoara", "Romania", 21.23, 45.75),
    ("craiova", "Craiova", "Romania", 23.80, 44.32),
]

LINKS = [
    ("skopje", "kumanovo"), ("skopje", "tetovo"), ("skopje", "stip"), ("skopje", "bitola"),
    ("skopje", "pristina"), ("skopje", "nis"), ("skopje", "sofia"),
    ("bitola", "ohrid"), ("bitola", "gevgelija"), ("bitola", "korca"), ("bitola", "kozani"),
    ("gevgelija", "thessaloniki"), ("gevgelija", "strumica"), ("strumica", "blagoevgrad"),
    ("blagoevgrad", "sofia"), ("sofia", "plovdiv"), ("plovdiv", "varna"), ("sofia", "nis"),
    ("sofia", "bucharest"), ("kumanovo", "nis"), ("nis", "belgrade"), ("belgrade", "novi_sad"),
    ("novi_sad", "subotica"), ("belgrade", "kragujevac"), ("belgrade", "timisoara"),
    ("belgrade", "osijek"), ("tetovo", "pristina"), ("pristina", "prizren"), ("pristina", "nis"),
    ("prizren", "tirana"), ("prizren", "podgorica"), ("ohrid", "korca"), ("korca", "tirana"),
    ("tirana", "durres"), ("podgorica", "sarajevo"), ("sarajevo", "mostar"), ("sarajevo", "banja_luka"),
    ("mostar", "split"), ("banja_luka", "zagreb"), ("sarajevo", "zagreb"), ("split", "zagreb"),
    ("zagreb", "rijeka"), ("zagreb", "ljubljana"), ("zagreb", "osijek"), ("ljubljana", "maribor"),
    ("maribor", "zagreb"), ("thessaloniki", "athens"), ("thessaloniki", "kozani"),
    ("bucharest", "craiova"), ("craiova", "sofia"), ("varna", "bucharest"),
]


def build_balkan_network() -> Network:
    nodes = [
        Node(id=city_id, name=name, lon=lon, lat=lat, kind="junction", country=country)
        for city_id, name, country, lon, lat in CITIES
    ]
    by_id = {node.id: node for node in nodes}
    edges: list[RoadEdge] = []
    for left, right in LINKS:
        a, b = by_id[left], by_id[right]
        length = max(80.0, haversine_m(a.lon, a.lat, b.lon, b.lat))
        domain = "corridor:" + ":".join(sorted((left, right)))
        for start, end in ((a, b), (b, a)):
            edges.append(
                RoadEdge(
                    id=f"e_{start.id}__{end.id}",
                    name=f"{start.name} – {end.name} corridor",
                    from_node=start.id,
                    to_node=end.id,
                    geometry=[(start.lon, start.lat), (end.lon, end.lat)],
                    modes=list(MODES),
                    length_m=length,
                    capacity_per_min=120,
                    failure_domain=domain,
                    estimated=True,
                    oneway=False,
                    base_exposure=0.05,
                )
            )
    lons = [node.lon for node in nodes]
    lats = [node.lat for node in nodes]
    network = Network(
        id="balkan-corridors",
        name="Balkan research corridors",
        city="Regional",
        country="",
        source_manifest="synthetic:balkan-corridors",
        bbox=[min(lons) - 0.3, min(lats) - 0.3, max(lons) + 0.3, max(lats) + 0.3],
        graph_version="balkan-corridors-1",
        distance_method="haversine city-centre estimates, EPSG:4326",
        nodes=nodes,
        edges=edges,
        limitations=[
            "City-centre coordinates rounded for a research sketch. Not campus locations.",
            "Corridors are straight haversine links, not the road or border network.",
            "A cross-border assignment is a model choice, not permission to move patients.",
            "Capacities are placeholders so the flow model can run.",
        ],
    )
    validate_network(network)
    return network


def build_balkan_scenario(seed: int = 1) -> Scenario:
    """Small evacuation on the corridor graph. Medical casualties are a separate case."""
    network = build_balkan_network()
    scenario = Scenario(
        id=f"balkan-b01-s{seed}",
        name="Balkan B01 specialty diversion",
        family="B01",
        network_id=network.id,
        network_version=network.graph_version,
        seed=seed,
        horizon_s=36 * 600,
        tick_s=600,
        groups=[
            DemandGroup(
                id="bitola_general",
                zone="bitola",
                label="Bitola general aggregate",
                origin_node="bitola",
                count=20,
                modes=[TransportMode.vehicle],
            )
        ],
        shelters=[
            Shelter(
                id="skopje_hall",
                name="Skopje synthetic hall",
                node="skopje",
                total_capacity=200,
                accessible_capacity=40,
                modes=[TransportMode.vehicle, TransportMode.accessible_vehicle],
            ),
            Shelter(
                id="thessaloniki_hall",
                name="Thessaloniki synthetic hall",
                node="thessaloniki",
                total_capacity=200,
                accessible_capacity=40,
                modes=[TransportMode.vehicle, TransportMode.accessible_vehicle],
            ),
        ],
        weights=Weights(),
        incidents=[],
        resources=Resources(accessible_seats=40),
        description=(
            "Quiet corridors. The medical case, not this evacuation, closes the Skopje stand-in "
            "and sends burn aggregates toward the nearest open specialty centre."
        ),
        assumptions=[
            "Tick is 10 minutes so regional distances fit the 120-tick bound.",
            "Vehicle speed stays 10 m/s. That understates motorway speed on purpose.",
            "Shelters are synthetic scenario rooms, not real reception sites.",
        ],
    )
    scenario = seal_scenario(scenario)
    validate_scenario(scenario, network)
    return scenario
