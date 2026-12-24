"""In-memory catalog. Scenario state is a copy; source networks stay unchanged."""

from __future__ import annotations

import threading
import uuid
from dataclasses import dataclass, field

from app.config import settings
from app.domain.models import Network, Plan, Scenario, seal_scenario
from app.domain.water import WaterSource, Wildfire
from app.fire.catalog import baseline_fires, baseline_sources
from app.ingestion.scenarios import (
    SKOPJE_FAMILIES,
    TOY_FAMILIES,
    build_access_scenario,
    build_skopje_scenario,
    build_toy_scenario,
)
from app.ingestion.balkan import build_balkan_network, build_balkan_scenario
from app.ingestion.skopje import build_skopje_network
from app.ingestion.toy import build_access_network, build_toy_network
from app.ingestion.validate import validate_scenario


@dataclass
class RunRecord:
    id: str
    scenario_id: str
    planner: str
    status: str
    sync: bool
    error: str | None = None
    payload: dict | None = None
    idempotency_key: str | None = None
    reviewer_acknowledged: bool = False
    reviewer_note: str = ""
    durable: bool = False


@dataclass
class Store:
    networks: dict[str, Network] = field(default_factory=dict)
    scenarios: dict[str, Scenario] = field(default_factory=dict)
    plans: dict[str, Plan] = field(default_factory=dict)
    runs: dict[str, RunRecord] = field(default_factory=dict)
    idempotency: dict[str, str] = field(default_factory=dict)
    manifests: dict[str, dict] = field(default_factory=dict)
    water_sources: dict[str, WaterSource] = field(default_factory=dict)
    wildfires: dict[str, Wildfire] = field(default_factory=dict)
    lock: threading.Lock = field(default_factory=threading.Lock)
    repository: object | None = None
    database_backend: str = "memory"
    database_connected: bool = False
    database_detail: str = "DATABASE_URL is empty. The catalog is in memory."
    postgis_version: str | None = None

    def seed(self) -> None:
        for network in (build_toy_network(), build_access_network(), build_skopje_network(), build_balkan_network()):
            self.networks[network.id] = network
        for family in TOY_FAMILIES:
            scenario = build_toy_scenario(family, seed=1)
            self.scenarios[scenario.id] = scenario
        self.scenarios[build_access_scenario().id] = build_access_scenario()
        for family in SKOPJE_FAMILIES:
            scenario = build_skopje_scenario(family, seed=1)
            self.scenarios[scenario.id] = scenario
        self.scenarios[build_balkan_scenario().id] = build_balkan_scenario()
        if not self.water_sources:
            for source in baseline_sources():
                self.water_sources[source.id] = source
            for fire in baseline_fires():
                self.wildfires[fire.id] = fire
        if self.repository is not None:
            self.repository.persist_catalog(self)

    def network_for(self, scenario: Scenario) -> Network:
        network = self.networks.get(scenario.network_id)
        if network is None:
            raise KeyError(scenario.network_id)
        return network

    def save_network(self, network: Network) -> Network:
        if self.repository is not None:
            self.repository.save_network(network)
        self.networks[network.id] = network
        return network

    def save_scenario(self, scenario: Scenario) -> Scenario:
        sealed = seal_scenario(scenario)
        validate_scenario(sealed, self.network_for(sealed))
        if self.repository is not None:
            self.repository.save_scenario(sealed)
        self.scenarios[sealed.id] = sealed
        return sealed

    def save_plan(self, plan: Plan) -> Plan:
        if self.repository is not None:
            self.repository.save_plan(plan)
        self.plans[plan.id] = plan
        return plan

    def save_run(self, record: RunRecord) -> RunRecord:
        if self.repository is not None:
            self.repository.save_run(record)
        self.runs[record.id] = record
        if record.idempotency_key:
            self.idempotency[record.idempotency_key] = record.id
        return record

    def new_id(self, prefix: str) -> str:
        return f"{prefix}-{uuid.uuid4().hex[:12]}"


def build_store() -> Store:
    """Open Postgres when it answers. Otherwise seed the in-memory catalog."""
    store = Store()
    url = settings.database_url.strip()
    if not url:
        store.seed()
        return store
    try:
        from app.repositories.postgres import PostgresRepository

        repository = PostgresRepository(url)
        version = repository.probe()
        store.repository = repository
        store.database_connected = True
        store.database_backend = "postgres"
        store.postgis_version = version
        store.database_detail = f"Connected. PostGIS {version}."
        if repository.scenario_count() == 0:
            store.seed()
        else:
            repository.hydrate(store)
            if not store.scenarios:
                store.seed()
    except Exception:
        store.repository = None
        store.database_connected = False
        store.database_backend = "memory"
        store.database_detail = "Database unavailable. Using the in-memory catalog."
        store.postgis_version = None
        store.networks.clear()
        store.scenarios.clear()
        store.plans.clear()
        store.runs.clear()
        store.idempotency.clear()
        store.water_sources.clear()
        store.wildfires.clear()
        store.seed()
    return store


STORE = build_store()


def get_store() -> Store:
    return STORE
