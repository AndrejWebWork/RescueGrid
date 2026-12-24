"""Core entities. All disaster conditions in this prototype are simulated."""

from __future__ import annotations

import hashlib
import json
from enum import Enum
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


class TransportMode(str, Enum):
    walk = "walk"
    vehicle = "vehicle"
    accessible_vehicle = "accessible_vehicle"


VEHICLE_MPS = 10.0
WALK_MPS = 1.25


class Node(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: str
    name: str
    lon: float
    lat: float
    kind: Literal["junction", "demand", "shelter", "other"] = "junction"
    country: str = ""


class RoadEdge(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: str
    name: str
    from_node: str
    to_node: str
    geometry: list[tuple[float, float]] = Field(min_length=2)
    modes: list[TransportMode] = Field(min_length=1)
    length_m: float = Field(gt=0)
    capacity_per_min: int = Field(ge=0)
    failure_domain: str
    estimated: bool = True
    bridge: bool = False
    oneway: bool = False
    base_exposure: float = Field(default=0.0, ge=0, le=1)


class Shelter(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: str
    name: str
    node: str
    total_capacity: int = Field(ge=0)
    accessible_capacity: int = Field(ge=0)
    occupancy: int = Field(default=0, ge=0)
    accessible_occupancy: int = Field(default=0, ge=0)
    modes: list[TransportMode] = Field(min_length=1)
    open_from_s: int = Field(default=0, ge=0)
    open_until_s: int | None = None
    closed: bool = False
    verification_label: Literal["scenario_only_synthetic"] = "scenario_only_synthetic"
    note: str = (
        "Synthetic scenario shelter. Not an official shelter and not a statement "
        "that the building is safe."
    )


class DemandGroup(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: str
    zone: str
    label: str
    origin_node: str
    count: int = Field(ge=0)
    modes: list[TransportMode] = Field(min_length=1)
    assistance: bool = False
    earliest_departure_s: int = Field(default=0, ge=0)


class IncidentType(str, Enum):
    road_closure = "road_closure"
    capacity_reduction = "capacity_reduction"
    shelter_closure = "shelter_closure"
    shelter_capacity_loss = "shelter_capacity_loss"
    exposure = "exposure"
    contradictory_open = "contradictory_open"
    blocked_road = "blocked_road"
    damaged_bridge = "damaged_bridge"
    collapsed_building = "collapsed_building"
    fire_area = "fire_area"
    flood_area = "flood_area"
    hospital_capacity_loss = "hospital_capacity_loss"
    road_reopen = "road_reopen"


class Incident(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: str
    type: IncidentType
    edge_ids: list[str] = Field(default_factory=list)
    shelter_id: str | None = None
    effective_at_s: int = Field(ge=0)
    report_at_s: int = Field(ge=0)
    severity: float = Field(default=1.0, ge=0, le=1)
    confidence: float = Field(default=1.0, ge=0, le=1)
    source: str = "scenario_generator"
    simulation_only: Literal[True] = True
    capacity_factor: float | None = Field(default=None, ge=0, le=1)
    exposure: float | None = Field(default=None, ge=0, le=1)
    expires_at_s: int | None = Field(default=None, ge=0)
    note: str = ""
    hospital_id: str | None = None
    lon: float | None = None
    lat: float | None = None
    polygon: list[tuple[float, float]] = Field(default_factory=list)
    actor: str = ""
    instructor: bool = False
    radius_m: float | None = None


class RescueUnitSpec(BaseModel):
    """Synthetic labelled emergency vehicle. Not a real inventory."""

    model_config = ConfigDict(extra="forbid")

    id: str
    kind: Literal["police", "fire", "ambulance"]
    label_en: str
    label_mk: str
    base_node: str
    note: str = "Synthetic exercise unit. Not a real crew and not a dispatch."


class TrafficSignal(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: str
    osm_id: str
    node: str
    lon: float
    lat: float
    mode: Literal["cycle", "priority", "failed"] = "cycle"


class RescueUnitState(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: str
    kind: str
    label_en: str
    label_mk: str
    node: str
    lon: float
    lat: float
    phase: str
    held_by_instructor: bool
    edge_id: str | None = None
    cordon_edge_ids: list[str] = Field(default_factory=list)


class ActionLogEntry(BaseModel):
    model_config = ConfigDict(extra="forbid")

    time_s: int
    actor: str
    action: str


class Weights(BaseModel):
    """Penalty weights in equivalent minutes. Design defaults, not calibrated results."""

    model_config = ConfigDict(extra="forbid")

    alpha_exposure_min: float = Field(default=8.0, ge=0)
    beta_uncertainty_min: float = Field(default=6.0, ge=0)
    gamma_congestion_min: float = Field(default=4.0, ge=0)
    candidate_k: int = Field(default=3, ge=1, le=8)


class Resources(BaseModel):
    model_config = ConfigDict(extra="forbid")

    accessible_seats: int = Field(default=10_000, ge=0)
    notes: str = "Synthetic fleet assumption for this scenario, not a real inventory."


class Network(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: str
    name: str
    city: str
    country: str
    source_manifest: str
    bbox: list[float] = Field(min_length=4, max_length=4)
    graph_version: str
    crs: Literal["EPSG:4326"] = "EPSG:4326"
    distance_method: str
    tick_reference_s: int = 60
    nodes: list[Node]
    edges: list[RoadEdge]
    limitations: list[str]
    traffic_signals: list[TrafficSignal] = Field(default_factory=list)


class Scenario(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: str
    name: str
    family: str
    network_id: str
    network_version: str
    seed: int = Field(ge=0)
    horizon_s: int = Field(gt=0)
    tick_s: int = Field(gt=0)
    groups: list[DemandGroup]
    shelters: list[Shelter]
    incidents: list[Incident]
    rescue_units: list[RescueUnitSpec] = Field(default_factory=list)
    weights: Weights = Field(default_factory=Weights)
    resources: Resources = Field(default_factory=Resources)
    edge_capacity_per_min: dict[str, int] = Field(default_factory=dict)
    excluded_edge_ids: list[str] = Field(default_factory=list)
    description: str
    assumptions: list[str]
    version: int = 1
    simulation_only: Literal[True] = True
    content_hash: str = ""


class Snapshot(BaseModel):
    """What a planner is allowed to know at one simulated time."""

    model_config = ConfigDict(extra="forbid")

    time_s: int
    tick: int
    closed_edges: list[str]
    capacity_factors: dict[str, float]
    shelter_closed: list[str]
    shelter_capacity_factor: dict[str, float]
    exposure: dict[str, float]
    uncertainty: dict[str, float]
    review_flags: list[str]
    visible_incident_ids: list[str]


class Assignment(BaseModel):
    model_config = ConfigDict(extra="forbid")

    unit_id: str
    group_id: str
    count: int = Field(ge=0)
    origin_node: str
    route_edge_ids: list[str]
    shelter_id: str
    mode: TransportMode
    departure_tick: int = Field(ge=0)
    arrival_tick: int = Field(ge=0)
    failure_domains: list[str]
    route_role: Literal["primary", "alternate", "reserve"]
    cost_min: float


class Explanation(BaseModel):
    model_config = ConfigDict(extra="forbid")

    code: str
    en: str
    params: dict[str, str | int | float] = Field(default_factory=dict)


class ObjectiveReport(BaseModel):
    model_config = ConfigDict(extra="forbid")

    unserved_people: int
    assisted_unserved_people: int
    exposure_person_min: float
    travel_person_min: float
    churn_people: int
    mean_reserve_jaccard: float | None = None


class ValidationIssue(BaseModel):
    model_config = ConfigDict(extra="forbid")

    code: str
    message: str
    unit_id: str | None = None


class ValidationReport(BaseModel):
    model_config = ConfigDict(extra="forbid")

    valid: bool
    issues: list[ValidationIssue]
    checked_population: int
    scope: str = "reported_snapshot"
    disclaimer: str = (
        "Validity means the plan satisfies the model constraints under the information "
        "snapshot. It is not a statement about safety in the real world."
    )


class Plan(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: str
    scenario_id: str
    snapshot_time_s: int
    planner: str
    version: int
    assignments: list[Assignment]
    unserved: dict[str, int]
    objectives: ObjectiveReport
    solver_status: str
    solver_note: str
    explanations: list[Explanation]
    assumptions: list[str]
    validation: ValidationReport | None = None
    units_in_solver: list[str]
    repair_mode: Literal["initial", "targeted", "full", "full_fallback", "independent", "retained"]
    weights: Weights
    simulation_only: Literal[True] = True
    wall_time_ms: float = 0


class ReplannableUnit(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: str
    group_id: str
    label: str
    count: int = Field(ge=0)
    origin_node: str
    assistance: bool
    modes: list[TransportMode]
    earliest_tick: int
    previous_route: list[str] = Field(default_factory=list)
    previous_shelter: str | None = None


class PlannerConfig(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str
    # independent: per-group shortest path. joint: capacity assignment.
    method: Literal["independent", "joint"]
    use_uncertainty: bool
    use_reserve_diversity: bool
    use_targeted_repair: bool
    enforce_accessibility: bool
    replan_on_observation: bool
    candidate_k: int | None = None


class Frame(BaseModel):
    model_config = ConfigDict(extra="forbid")

    tick: int
    time_s: int
    arrived: int
    enroute: int
    waiting: int
    stranded: int
    assisted_arrived: int
    assisted_waiting: int
    assisted_stranded: int
    assisted_enroute: int
    population: int
    closed_edges: list[str]
    edge_entries: dict[str, int]
    shelter_occupancy: dict[str, int]
    shelter_accessible_occupancy: dict[str, int]
    new_reports: list[str]
    plan_id: str | None
    plan_status: str
    notes: list[str]
    rescue_units: list[RescueUnitState] = Field(default_factory=list)
    traffic_signals: list[TrafficSignal] = Field(default_factory=list)


class MetricPoint(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str
    value: float
    units: str
    group: str = "all"
    time_s: int | None = None


def canonical_hash(payload: dict) -> str:
    raw = json.dumps(payload, sort_keys=True, separators=(",", ":"), default=str)
    return hashlib.sha256(raw.encode()).hexdigest()


_HASH_SKIP_SCENARIO = ("content_hash", "version", "rescue_units")
_HASH_SKIP_INCIDENT = ("hospital_id", "lon", "lat", "polygon", "actor", "instructor", "radius_m")


def hash_scenario(scenario: Scenario) -> str:
    data = scenario.model_dump(mode="json")
    for key in _HASH_SKIP_SCENARIO:
        data.pop(key, None)
    for incident in data.get("incidents", []):
        for key in _HASH_SKIP_INCIDENT:
            incident.pop(key, None)
    return canonical_hash(data)


def seal_scenario(scenario: Scenario) -> Scenario:
    return scenario.model_copy(update={"content_hash": hash_scenario(scenario)})
