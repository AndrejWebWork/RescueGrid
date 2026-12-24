"""HTTP API. Every mutation is a simulation mutation."""

from __future__ import annotations

import json
import threading
import time
from collections import defaultdict
from typing import Literal

from fastapi import APIRouter, Header, HTTPException, Query, Request, WebSocket, WebSocketDisconnect
from fastapi.responses import JSONResponse
from pydantic import BaseModel, ConfigDict, Field

from app import __version__
from app.domain.models import Incident, IncidentType
from app.domain.water import WaterSource
from app.fire.catalog import apply_drought
from app.fire.pickups import geojson, recommend
from app.ingestion.critical import critical_edges
from app.ingestion.validate import DataError, validate_network, validate_scenario
from app.medical.catalog import case_for
from app.medical.service import medical_for_run
from app.metrics.benchmark import run_benchmark
from app.planners.interface import PLANNER_NAMES
from app.simulation.engine import FlowSimulation
from app.store import RunRecord, get_store

router = APIRouter(prefix="/api/v1")
_LIVE: dict[str, "LiveRun"] = {}
_LIVE_LOCK = threading.Lock()
_HITS: dict[str, list[float]] = defaultdict(list)


class PlanBody(BaseModel):
    planner: str = "ahea"
    budget_s: float = Field(default=2.0, gt=0, le=10)


class RunBody(BaseModel):
    scenario_id: str
    planner: str = "ahea"
    sync: bool = False
    speed_ms: int = Field(default=400, ge=0, le=5000)
    extra_incidents: list[Incident] = Field(default_factory=list)


class ControlBody(BaseModel):
    action: str
    speed_ms: int | None = Field(default=None, ge=0, le=5000)


class AckBody(BaseModel):
    reviewer_acknowledged: bool
    reviewer_note: str = ""


class ScenarioPatch(BaseModel):
    version: int
    seed: int | None = None
    horizon_s: int | None = None
    shelter_capacity: dict[str, int] | None = None
    shelter_accessible_capacity: dict[str, int] | None = None
    group_counts: dict[str, int] | None = None
    alpha_exposure_min: float | None = Field(default=None, ge=0)
    beta_uncertainty_min: float | None = Field(default=None, ge=0)
    gamma_congestion_min: float | None = Field(default=None, ge=0)
    candidate_k: int | None = Field(default=None, ge=1, le=8)


class ForkBody(BaseModel):
    name: str = ""
    seed: int | None = Field(default=None, ge=0)
    horizon_s: int | None = Field(default=None, gt=0)


class BenchmarkBody(BaseModel):
    families: list[str] = Field(default_factory=lambda: ["S00", "S01", "S03", "S06", "S08"])
    planners: list[str] = Field(default_factory=lambda: ["b1", "b2", "ahea"])
    seeds: list[int] = Field(default_factory=lambda: [1])
    jitter: bool = False
    city: str = "toy"


class ImportBody(BaseModel):
    network: dict


class OsmImportBody(BaseModel):
    model_config = ConfigDict(extra="forbid")

    file: str
    network_id: str = "skopje-centar-osm"
    name: str = "Skopje Centar OSM extract"
    bbox: list[float] | None = None


def _limit(request: Request) -> None:
    now = time.monotonic()
    key = request.client.host if request.client else "local"
    hits = [stamp for stamp in _HITS[key] if now - stamp < 60]
    if len(hits) >= 60:
        raise HTTPException(429, "Too many requests for this local prototype.")
    hits.append(now)
    _HITS[key] = hits


def _planner(name: str) -> str:
    if name not in PLANNER_NAMES:
        raise HTTPException(400, f"Unknown planner. Choose one of: {', '.join(PLANNER_NAMES)}")
    return name


def _scenario_or_404(scenario_id: str):
    store = get_store()
    scenario = store.scenarios.get(scenario_id)
    if scenario is None:
        raise HTTPException(404, "Scenario not found")
    return scenario


def _public_run(record: RunRecord) -> dict:
    body = {
        "id": record.id,
        "scenario_id": record.scenario_id,
        "planner": record.planner,
        "status": record.status,
        "sync": record.sync,
        "error": record.error,
        "simulation_only": True,
        "reviewer_acknowledged": record.reviewer_acknowledged,
    }
    if record.payload:
        body.update(record.payload)
    return body


class LiveRun:
    def __init__(self, scenario, network, planner: str, speed_ms: int, extras: list[Incident]):
        self.sim = FlowSimulation(network, scenario, planner)
        for incident in extras:
            self.sim.inject(incident)
        self.speed_ms = speed_ms
        self.status = "running"
        self.error: str | None = None
        self.paused = False
        self.cancel = False
        self.step_once = False
        self.lock = threading.Lock()
        self.frames: list[dict] = []

    def loop(self) -> None:
        last = self.sim.scenario.horizon_s // self.sim.scenario.tick_s
        try:
            while True:
                with self.lock:
                    if self.cancel:
                        self.status = "cancelled"
                        return
                    waiting = self.paused and not self.step_once
                if waiting:
                    time.sleep(0.05)
                    continue
                with self.lock:
                    if self.sim.tick > last:
                        self.status = "completed"
                        return
                    frame = self.sim.step()
                    self.frames.append(frame.model_dump(mode="json"))
                    self.step_once = False
                if self.speed_ms:
                    time.sleep(self.speed_ms / 1000)
        except Exception as exc:  # noqa: BLE001 — recorded on the run, not hidden
            with self.lock:
                self.status = "failed"
                self.error = str(exc)


def _execute_sync(scenario, network, planner: str, extras: list[Incident]) -> dict:
    sim = FlowSimulation(network, scenario, planner)
    for incident in extras:
        sim.inject(incident)
    result = sim.run()
    payload = _result_payload(result)
    return _attach_medical(scenario, network, payload, result.frames)


def _result_payload(result) -> dict:
    return {
        "simulation_only": True,
        "disclaimer": result.final["disclaimer"],
        "scenario_hash": result.scenario_hash,
        "seed": result.seed,
        "frames": [frame.model_dump(mode="json") for frame in result.frames],
        "plans": [plan.model_dump(mode="json") for plan in result.plans],
        "metrics": [point.model_dump(mode="json") for point in result.metrics],
        "final": result.final,
        "conservation_ok": result.conservation_ok,
    }


@router.get("/health")
def health():
    store = get_store()
    return {
        "status": "ok",
        "version": __version__,
        "mode": "simulation",
        "dispatch": False,
        "live_alerts": False,
        "database": {
            "connected": store.database_connected,
            "backend": store.database_backend,
            "postgis": store.postgis_version,
            "detail": store.database_detail,
        },
    }


class WaterDraft(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str = Field(min_length=1, max_length=80)
    lon: float = Field(ge=13, le=30)
    lat: float = Field(ge=36, le=48)
    type: Literal["lake", "reservoir", "pond", "river_section", "artificial_basin"] = "pond"
    ownership: Literal["state", "private", "municipal", "unknown"] = "unknown"
    usable_for_helicopter: bool = True
    capacity_class: Literal["small", "medium", "large"] = "small"
    access_notes: str = "Added by an operator during the exercise."


def _water_list(drought: bool) -> list[WaterSource]:
    sources = list(get_store().water_sources.values())
    return apply_drought(sources) if drought else sources


@router.get("/water-sources")
def list_water_sources(drought: bool = False):
    sources = _water_list(drought)
    return {
        "simulation_only": True,
        "disclaimer": "Simulated water status. Not a gauge reading and not clearance to scoop.",
        "drought": drought,
        "sources": [source.model_dump(mode="json") for source in sources],
        "geojson": geojson(sources),
    }


@router.post("/water-sources")
def add_water_source(body: WaterDraft):
    store = get_store()
    source = WaterSource(
        id=store.new_id("water"),
        name=body.name,
        lon=body.lon,
        lat=body.lat,
        type=body.type,
        ownership=body.ownership,
        usable_for_helicopter=body.usable_for_helicopter,
        capacity_class=body.capacity_class,
        access_notes=body.access_notes,
        status="available",
        last_updated="simulated-operator",
        temporary=True,
        region="operator",
    )
    store.water_sources[source.id] = source
    return {"simulation_only": True, "source": source.model_dump(mode="json")}


@router.get("/wildfires/{fire_id}/pickups")
def wildfire_pickups(fire_id: str, drought: bool = False):
    fire = get_store().wildfires.get(fire_id)
    if fire is None:
        raise HTTPException(404, "Simulated wildfire not found")
    sources = _water_list(drought)
    rows, metrics = recommend(fire, sources)
    return {
        "simulation_only": True,
        "disclaimer": "Pickup ranking is a research rule. It is not a flight order.",
        "drought": drought,
        "fire": fire.model_dump(mode="json"),
        "recommendations": [row.model_dump(mode="json") for row in rows],
        "metrics": metrics.model_dump(mode="json"),
    }


@router.get("/networks")
def list_networks():
    store = get_store()
    return {
        "simulation_only": True,
        "networks": [
            {
                "id": network.id,
                "name": network.name,
                "city": network.city,
                "graph_version": network.graph_version,
                "nodes": len(network.nodes),
                "edges": len(network.edges),
                "limitations": network.limitations,
            }
            for network in store.networks.values()
        ],
    }


@router.get("/networks/{network_id}")
def get_network(network_id: str):
    network = get_store().networks.get(network_id)
    if network is None:
        raise HTTPException(404, "Network not found")
    if len(network.edges) > 1500:
        from app.twin.model import DigitalTwin

        twin = DigitalTwin(network)
        return {
            "simulation_only": True,
            "network": {
                "id": network.id,
                "name": network.name,
                "city": network.city,
                "graph_version": network.graph_version,
                "distance_method": network.distance_method,
                "nodes": len(network.nodes),
                "edges": len(network.edges),
                "limitations": network.limitations,
            },
            "geojson": twin.display_geojson(),
        }
    features = []
    for edge in network.edges:
        features.append(
            {
                "type": "Feature",
                "geometry": {"type": "LineString", "coordinates": [list(point) for point in edge.geometry]},
                "properties": {
                    "id": edge.id,
                    "name": edge.name,
                    "from": edge.from_node,
                    "to": edge.to_node,
                    "modes": [mode.value for mode in edge.modes],
                    "length_m": edge.length_m,
                    "capacity_per_min": edge.capacity_per_min,
                    "failure_domain": edge.failure_domain,
                    "bridge": edge.bridge,
                    "estimated": edge.estimated,
                    "base_exposure": edge.base_exposure,
                    "kind": "road",
                },
            }
        )
    for node in network.nodes:
        features.append(
            {
                "type": "Feature",
                "geometry": {"type": "Point", "coordinates": [node.lon, node.lat]},
                "properties": {"id": node.id, "name": node.name, "kind": node.kind},
            }
        )
    return {
        "simulation_only": True,
        "network": network.model_dump(mode="json"),
        "geojson": {"type": "FeatureCollection", "features": features},
    }


@router.get("/networks/{network_id}/critical-edges")
def network_critical(network_id: str, limit: int = Query(default=8, ge=1, le=30)):
    network = get_store().networks.get(network_id)
    if network is None:
        raise HTTPException(404, "Network not found")
    return {
        "simulation_only": True,
        "disclaimer": "Betweenness on the modeled graph. Not a structural safety finding.",
        "edges": critical_edges(network, limit),
    }


@router.post("/networks/import")
def import_network(body: ImportBody):
    from app.domain.models import Network

    try:
        network = Network.model_validate(body.network)
        validate_network(network)
    except (DataError, Exception) as exc:
        raise HTTPException(422, str(exc)) from exc
    get_store().save_network(network)
    return {"id": network.id, "graph_version": network.graph_version, "simulation_only": True}


@router.post("/networks/import/osm")
def import_osm(body: OsmImportBody):
    """Load a prepared OSM XML extract from the data directory. No path may escape it."""
    from app.config import DATA_DIR
    from app.ingestion.osm import load_osm_file
    from app.ingestion.projection import assert_skopje_area
    from app.twin.model import DigitalTwin

    root = DATA_DIR.resolve()
    path = (root / body.file).resolve()
    if not path.is_relative_to(root) or path.suffix.lower() not in {".osm", ".xml"}:
        raise HTTPException(422, "OSM import must name a .osm or .xml file inside the data directory")
    if not path.is_file():
        raise HTTPException(404, "OSM extract is not in the data directory. Prepare it before import.")
    if body.bbox is not None:
        try:
            assert_skopje_area(body.bbox)
        except ValueError as exc:
            raise HTTPException(422, str(exc)) from exc
    try:
        network, record = load_osm_file(path, body.network_id, body.name, body.bbox)
    except (DataError, ValueError) as exc:
        raise HTTPException(422, str(exc)) from exc
    store = get_store()
    store.save_network(network)
    store.manifests[network.id] = record
    twin = DigitalTwin(network, record)
    return {
        "id": network.id,
        "graph_version": network.graph_version,
        "content_hash": twin.identity.content_hash,
        "nodes": len(network.nodes),
        "edges": len(network.edges),
        "sha256": record["sha256"],
        "license": record["license"],
        "distance_method": network.distance_method,
        "simulation_only": True,
        "persisted": False,
    }


@router.get("/scenarios")
def list_scenarios():
    scenarios = sorted(get_store().scenarios.values(), key=lambda item: (item.network_id, item.family))
    return {
        "simulation_only": True,
        "scenarios": [
            {
                "id": scenario.id,
                "name": scenario.name,
                "family": scenario.family,
                "network_id": scenario.network_id,
                "seed": scenario.seed,
                "horizon_s": scenario.horizon_s,
                "tick_s": scenario.tick_s,
                "people": sum(group.count for group in scenario.groups),
                "description": scenario.description,
                "version": scenario.version,
                "content_hash": scenario.content_hash,
            }
            for scenario in scenarios
        ],
    }


def _attach_medical(scenario, network, payload: dict, frames) -> dict:
    case = case_for(scenario.id, scenario.network_id)
    payload["medical"] = None
    if case is None:
        return payload
    medical = medical_for_run(network, scenario, case, frames)
    payload["medical"] = medical.model_dump(mode="json")
    payload["metrics"] = list(payload.get("metrics", [])) + [point.model_dump(mode="json") for point in medical.metrics]
    return payload


@router.get("/scenarios/{scenario_id}/medical")
def get_medical(scenario_id: str):
    scenario = _scenario_or_404(scenario_id)
    case = case_for(scenario.id, scenario.network_id)
    return {
        "simulation_only": True,
        "medical": None if case is None else case.model_dump(mode="json"),
        "integration": (
            "plan() assigns evacuation only. plan_with_medical calls plan() first, "
            "then routes synthetic casualties on the same network and reported closures."
        ),
    }


@router.get("/scenarios/{scenario_id}")
def get_scenario(scenario_id: str):
    scenario = _scenario_or_404(scenario_id)
    return {"simulation_only": True, "scenario": scenario.model_dump(mode="json")}


@router.patch("/scenarios/{scenario_id}")
def patch_scenario(scenario_id: str, body: ScenarioPatch):
    scenario = _scenario_or_404(scenario_id)
    if body.version != scenario.version:
        raise HTTPException(409, "Scenario version is stale. Reload and try again.")
    shelters = list(scenario.shelters)
    groups = list(scenario.groups)
    if body.shelter_capacity:
        shelters = [
            shelter.model_copy(update={"total_capacity": body.shelter_capacity[shelter.id]})
            if shelter.id in body.shelter_capacity
            else shelter
            for shelter in shelters
        ]
    if body.shelter_accessible_capacity:
        shelters = [
            shelter.model_copy(
                update={"accessible_capacity": body.shelter_accessible_capacity[shelter.id]}
            )
            if shelter.id in body.shelter_accessible_capacity
            else shelter
            for shelter in shelters
        ]
    if body.group_counts:
        groups = [
            group.model_copy(update={"count": body.group_counts[group.id]})
            if group.id in body.group_counts
            else group
            for group in groups
        ]
    weights = scenario.weights.model_copy(
        update={
            key: value
            for key, value in {
                "alpha_exposure_min": body.alpha_exposure_min,
                "beta_uncertainty_min": body.beta_uncertainty_min,
                "gamma_congestion_min": body.gamma_congestion_min,
                "candidate_k": body.candidate_k,
            }.items()
            if value is not None
        }
    )
    updated = scenario.model_copy(
        update={
            "seed": scenario.seed if body.seed is None else body.seed,
            "horizon_s": scenario.horizon_s if body.horizon_s is None else body.horizon_s,
            "shelters": shelters,
            "groups": groups,
            "weights": weights,
            "version": scenario.version + 1,
        }
    )
    try:
        stored = get_store().save_scenario(updated)
    except (DataError, Exception) as exc:
        raise HTTPException(422, str(exc)) from exc
    return {"simulation_only": True, "scenario": stored.model_dump(mode="json")}


@router.post("/scenarios/{scenario_id}/fork")
def fork_scenario(scenario_id: str, body: ForkBody):
    scenario = _scenario_or_404(scenario_id)
    store = get_store()
    copy = scenario.model_copy(
        update={
            "id": store.new_id("scenario"),
            "name": body.name.strip() or f"{scenario.name} copy",
            "seed": scenario.seed if body.seed is None else body.seed,
            "horizon_s": scenario.horizon_s if body.horizon_s is None else body.horizon_s,
            "version": 1,
            "content_hash": "",
            "description": (
                f"{scenario.description} Working copy created in the scenario builder. Still a simulation."
            ),
        }
    )
    try:
        stored = store.save_scenario(copy)
    except (DataError, Exception) as exc:
        raise HTTPException(422, str(exc)) from exc
    return {"simulation_only": True, "scenario": stored.model_dump(mode="json")}


@router.post("/scenarios/{scenario_id}/incidents")
def add_incident(scenario_id: str, incident: Incident, version: int = Query(...)):
    scenario = _scenario_or_404(scenario_id)
    if version != scenario.version:
        raise HTTPException(409, "Scenario version is stale. Reload and try again.")
    if any(item.id == incident.id for item in scenario.incidents):
        raise HTTPException(409, "Incident id already exists")
    updated = scenario.model_copy(
        update={"incidents": [*scenario.incidents, incident], "version": scenario.version + 1}
    )
    try:
        stored = get_store().save_scenario(updated)
    except (DataError, Exception) as exc:
        raise HTTPException(422, str(exc)) from exc
    return {"simulation_only": True, "scenario": stored.model_dump(mode="json")}


@router.post("/scenarios/{scenario_id}/plans")
def compute_plan(scenario_id: str, body: PlanBody, request: Request):
    _limit(request)
    _planner(body.planner)
    scenario = _scenario_or_404(scenario_id)
    network = get_store().network_for(scenario)
    payload = _execute_sync(scenario, network, body.planner, [])
    plan = payload["plans"][0]
    from app.domain.models import Plan

    stored = Plan.model_validate(plan)
    get_store().save_plan(stored)
    return {"simulation_only": True, "plan": plan, "metrics": payload["metrics"], "final": payload["final"]}


@router.get("/plans/{plan_id}")
def get_plan(plan_id: str):
    plan = get_store().plans.get(plan_id)
    if plan is None:
        raise HTTPException(404, "Plan not found")
    return {"simulation_only": True, "plan": plan.model_dump(mode="json")}


@router.post("/runs")
def start_run(
    body: RunBody,
    request: Request,
    idempotency_key: str | None = Header(default=None, alias="Idempotency-Key"),
):
    _limit(request)
    _planner(body.planner)
    store = get_store()
    if idempotency_key and idempotency_key in store.idempotency:
        existing = store.runs[store.idempotency[idempotency_key]]
        return JSONResponse(_public_run(existing), status_code=200)
    scenario = _scenario_or_404(body.scenario_id)
    network = store.network_for(scenario)
    ticks = scenario.horizon_s // scenario.tick_s
    if ticks > 120:
        raise HTTPException(422, "Horizon exceeds the bounded job limit")
    record = RunRecord(
        id=store.new_id("run"),
        scenario_id=scenario.id,
        planner=body.planner,
        status="running",
        sync=body.sync,
        idempotency_key=idempotency_key,
    )
    if body.sync:
        if ticks > 80:
            raise HTTPException(422, "Synchronous runs are limited to 80 ticks")
        try:
            record.payload = _execute_sync(scenario, network, body.planner, body.extra_incidents)
            record.status = "completed"
        except Exception as exc:  # noqa: BLE001
            record.status = "failed"
            record.error = str(exc)
        for plan in (record.payload or {}).get("plans", []):
            from app.domain.models import Plan

            store.save_plan(Plan.model_validate(plan))
    else:
        live = LiveRun(scenario, network, body.planner, body.speed_ms, body.extra_incidents)
        with _LIVE_LOCK:
            _LIVE[record.id] = live
        threading.Thread(target=live.loop, daemon=True).start()
    store.save_run(record)
    if record.status == "completed":
        record.durable = True
    status = 200 if body.sync else 202
    return JSONResponse(_public_run(record), status_code=status)


@router.get("/runs/{run_id}")
def get_run(run_id: str):
    record = get_store().runs.get(run_id)
    if record is None:
        raise HTTPException(404, "Run not found")
    with _LIVE_LOCK:
        live = _LIVE.get(run_id)
    pending = None
    if live is not None:
        with live.lock:
            record.status = live.status
            record.error = live.error
            if live.status == "completed" and not record.durable:
                finished = live.sim.result()
                record.payload = _attach_medical(
                    live.sim.scenario,
                    live.sim.network,
                    _result_payload(finished),
                    finished.frames,
                )
                pending = record
            elif live.frames and live.status != "completed":
                record.payload = {
                    "simulation_only": True,
                    "frames": list(live.frames),
                    "plans": [plan.model_dump(mode="json") for plan in live.sim.plans],
                    "metrics": [],
                    "partial": True,
                }
    if pending is not None:
        from app.domain.models import Plan

        for plan in pending.payload.get("plans", []):
            get_store().save_plan(Plan.model_validate(plan))
        get_store().save_run(pending)
        pending.durable = True
    return _public_run(record)


@router.post("/runs/{run_id}/controls")
def control_run(run_id: str, body: ControlBody):
    record = get_store().runs.get(run_id)
    if record is None:
        raise HTTPException(404, "Run not found")
    with _LIVE_LOCK:
        live = _LIVE.get(run_id)
    if live is None:
        raise HTTPException(409, "This run is not controllable. Synchronous runs finish before the response.")
    action = body.action
    with live.lock:
        if action == "pause":
            live.paused = True
            if live.status == "running":
                live.status = "paused"
        elif action == "resume":
            live.paused = False
            live.step_once = False
            if live.status == "paused":
                live.status = "running"
        elif action == "step":
            live.paused = True
            live.step_once = True
            live.status = "running"
        elif action == "cancel":
            live.cancel = True
        elif action == "speed":
            if body.speed_ms is None:
                raise HTTPException(400, "speed requires speed_ms")
            live.speed_ms = body.speed_ms
        else:
            raise HTTPException(400, "Action must be pause, resume, step, cancel, or speed")
        record.status = live.status
    return {"id": run_id, "status": record.status, "simulation_only": True}


@router.post("/runs/{run_id}/incidents")
def inject_run_incident(run_id: str, incident: Incident):
    with _LIVE_LOCK:
        live = _LIVE.get(run_id)
    if live is None:
        raise HTTPException(409, "Incidents can be injected into a live asynchronous run.")
    with live.lock:
        live.sim.inject(incident)
    return {"id": run_id, "incident": incident.id, "simulation_only": True}


@router.get("/runs/{run_id}/metrics")
def run_metrics(run_id: str):
    record = get_store().runs.get(run_id)
    if record is None or not record.payload:
        raise HTTPException(404, "Metrics are not available yet")
    return {
        "simulation_only": True,
        "metrics": record.payload.get("metrics", []),
        "final": record.payload.get("final"),
    }


@router.get("/runs/{run_id}/export")
def export_run(run_id: str, reviewer_acknowledged: bool = Query(default=False)):
    record = get_store().runs.get(run_id)
    if record is None or not record.payload:
        raise HTTPException(404, "Nothing to export yet")
    if not reviewer_acknowledged:
        raise HTTPException(
            409,
            "A person must acknowledge that this is a reviewed simulation before export.",
        )
    record.reviewer_acknowledged = True
    get_store().save_run(record)
    package = {
        "kind": "rescue-grid-evidence",
        "simulation_only": True,
        "label": "SIMULATION — NOT LIVE. Not an evacuation order.",
        "run_id": record.id,
        "scenario_id": record.scenario_id,
        "planner": record.planner,
        "reviewer_acknowledged": True,
        "result": record.payload,
        "limitations": [
            "Synthetic or schematic inputs.",
            "Model feasibility is not real-world safety.",
            "No alert was sent and no asset was dispatched.",
        ],
    }
    return package


@router.post("/benchmarks")
def benchmarks(body: BenchmarkBody, request: Request):
    _limit(request)
    for name in body.planners:
        _planner(name)
    jobs = len(body.families) * len(body.planners) * len(body.seeds)
    if jobs > 80 or jobs < 1:
        raise HTTPException(422, "Benchmark jobs must be between 1 and 80")
    if body.city not in {"toy", "skopje"}:
        raise HTTPException(400, "City must be toy or skopje")
    rows = run_benchmark(
        families=body.families,
        planners=body.planners,
        seeds=body.seeds,
        jitter=body.jitter,
        city=body.city,
    )
    return {
        "simulation_only": True,
        "disclaimer": "Toy or schematic results. Not a city-scale holdout and not a safety claim.",
        "rows": rows,
    }


@router.websocket("/runs/{run_id}/events")
async def run_events(websocket: WebSocket, run_id: str):
    await websocket.accept()
    sent = 0
    try:
        while True:
            record = get_store().runs.get(run_id)
            with _LIVE_LOCK:
                live = _LIVE.get(run_id)
            if record is None and live is None:
                await websocket.send_json({"type": "error", "message": "Run not found"})
                break
            frames: list[dict] = []
            status = record.status if record else "running"
            speed_ms = 0
            tick = 0
            if live is not None:
                with live.lock:
                    frames = list(live.frames)
                    status = live.status
                    speed_ms = live.speed_ms
                    tick = live.sim.tick
            elif record and record.payload:
                frames = record.payload.get("frames", [])
                status = record.status
                tick = len(frames)
            while sent < len(frames):
                await websocket.send_json(
                    {
                        "type": "frame",
                        "status": status,
                        "speed_ms": speed_ms,
                        "tick": tick,
                        "frame": frames[sent],
                    }
                )
                sent += 1
            if status in {"completed", "cancelled", "failed"}:
                await websocket.send_json({"type": "done", "status": status, "frames": sent})
                break
            await _asleep()
    except WebSocketDisconnect:
        return


async def _asleep() -> None:
    import asyncio

    await asyncio.sleep(0.2)


_ = json
_ = validate_scenario
_ = IncidentType
