"""Read and write the PostGIS catalog.

The process still serves the command center from memory. This repository is
the durable copy when DATABASE_URL reaches PostgreSQL and PostGIS answers.
A refused connection never becomes a half-written catalog: the caller keeps
the in-memory seed.
"""

from __future__ import annotations

import hashlib
import json
from typing import Any

from sqlalchemy import create_engine, text
from sqlalchemy.engine import Engine

from app.domain.models import Network, Plan, Scenario

SCHEMA = (
    "CREATE EXTENSION IF NOT EXISTS postgis",
    """
    CREATE TABLE IF NOT EXISTS source_manifests (
        id text PRIMARY KEY,
        dataset text NOT NULL,
        source_url text NOT NULL,
        retrieved_at timestamptz NOT NULL,
        license text NOT NULL,
        sha256 text NOT NULL CHECK (char_length(sha256) = 64),
        bytes integer NOT NULL CHECK (bytes >= 0),
        crs text NOT NULL DEFAULT 'EPSG:4326',
        projected_crs text NOT NULL,
        bbox jsonb NOT NULL,
        transformations jsonb NOT NULL,
        missing_data_notes jsonb NOT NULL,
        content_hash text,
        graph_version text
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS networks (
        id text PRIMARY KEY,
        name text NOT NULL,
        city text NOT NULL,
        graph_version text NOT NULL,
        crs text NOT NULL DEFAULT 'EPSG:4326',
        bbox jsonb NOT NULL,
        source_manifest text NOT NULL,
        limitations jsonb NOT NULL,
        country text NOT NULL DEFAULT '',
        distance_method text NOT NULL DEFAULT '',
        projected_crs text NOT NULL DEFAULT 'EPSG:32634',
        content_hash text NOT NULL DEFAULT '',
        source_id text REFERENCES source_manifests(id),
        body jsonb
    )
    """,
    "ALTER TABLE networks ADD COLUMN IF NOT EXISTS country text NOT NULL DEFAULT ''",
    "ALTER TABLE networks ADD COLUMN IF NOT EXISTS distance_method text NOT NULL DEFAULT ''",
    "ALTER TABLE networks ADD COLUMN IF NOT EXISTS projected_crs text NOT NULL DEFAULT 'EPSG:32634'",
    "ALTER TABLE networks ADD COLUMN IF NOT EXISTS content_hash text NOT NULL DEFAULT ''",
    "ALTER TABLE networks ADD COLUMN IF NOT EXISTS source_id text",
    "ALTER TABLE networks ADD COLUMN IF NOT EXISTS body jsonb",
    """
    CREATE TABLE IF NOT EXISTS nodes (
        network_id text NOT NULL REFERENCES networks(id),
        id text NOT NULL,
        name text NOT NULL,
        kind text NOT NULL CHECK (kind IN ('junction', 'demand', 'shelter', 'other')),
        osm_id bigint,
        geom geometry(Point, 4326) NOT NULL,
        PRIMARY KEY (network_id, id)
    )
    """,
    "CREATE INDEX IF NOT EXISTS nodes_geom_gix ON nodes USING GIST (geom)",
    """
    CREATE TABLE IF NOT EXISTS road_edges (
        id text PRIMARY KEY,
        network_id text NOT NULL REFERENCES networks(id),
        from_node text NOT NULL,
        to_node text NOT NULL,
        name text NOT NULL,
        modes jsonb NOT NULL,
        length_m double precision NOT NULL CHECK (length_m > 0),
        capacity_per_min integer NOT NULL CHECK (capacity_per_min >= 0),
        failure_domain text NOT NULL,
        estimated boolean NOT NULL,
        bridge boolean NOT NULL,
        oneway boolean NOT NULL DEFAULT false,
        base_exposure double precision NOT NULL DEFAULT 0,
        osm_way_id bigint,
        highway text NOT NULL DEFAULT '',
        geom geometry(LineString, 4326) NOT NULL
    )
    """,
    "ALTER TABLE road_edges ADD COLUMN IF NOT EXISTS oneway boolean NOT NULL DEFAULT false",
    "ALTER TABLE road_edges ADD COLUMN IF NOT EXISTS bridge boolean NOT NULL DEFAULT false",
    "ALTER TABLE road_edges ADD COLUMN IF NOT EXISTS base_exposure double precision NOT NULL DEFAULT 0",
    "ALTER TABLE road_edges ADD COLUMN IF NOT EXISTS osm_way_id bigint",
    "ALTER TABLE road_edges ADD COLUMN IF NOT EXISTS highway text NOT NULL DEFAULT ''",
    "CREATE INDEX IF NOT EXISTS road_edges_geom_gix ON road_edges USING GIST (geom)",
    "CREATE INDEX IF NOT EXISTS road_edges_network_idx ON road_edges (network_id)",
    """
    CREATE TABLE IF NOT EXISTS scenarios (
        id text PRIMARY KEY,
        network_id text NOT NULL REFERENCES networks(id),
        family text NOT NULL,
        seed integer NOT NULL,
        horizon_s integer NOT NULL CHECK (horizon_s > 0),
        tick_s integer NOT NULL CHECK (tick_s > 0),
        content_hash text NOT NULL,
        version integer NOT NULL,
        body jsonb NOT NULL
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS demand_groups (
        scenario_id text NOT NULL REFERENCES scenarios(id),
        id text NOT NULL,
        zone text NOT NULL,
        label text NOT NULL,
        origin_node text NOT NULL,
        people integer NOT NULL CHECK (people >= 0),
        modes jsonb NOT NULL,
        assistance boolean NOT NULL DEFAULT false,
        earliest_departure_s integer NOT NULL CHECK (earliest_departure_s >= 0),
        PRIMARY KEY (scenario_id, id)
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS shelters (
        scenario_id text NOT NULL REFERENCES scenarios(id),
        id text NOT NULL,
        node_id text NOT NULL,
        name text NOT NULL,
        total_capacity integer NOT NULL CHECK (total_capacity >= 0),
        accessible_capacity integer NOT NULL CHECK (accessible_capacity >= 0),
        occupancy integer NOT NULL CHECK (occupancy >= 0),
        accessible_occupancy integer NOT NULL CHECK (accessible_occupancy >= 0),
        open_from_s integer NOT NULL CHECK (open_from_s >= 0),
        open_until_s integer,
        closed boolean NOT NULL DEFAULT false,
        verification_label text NOT NULL DEFAULT 'scenario_only_synthetic'
            CHECK (verification_label = 'scenario_only_synthetic'),
        modes jsonb NOT NULL,
        PRIMARY KEY (scenario_id, id),
        CHECK (accessible_capacity <= total_capacity),
        CHECK (occupancy <= total_capacity),
        CHECK (accessible_occupancy <= accessible_capacity)
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS incidents (
        scenario_id text NOT NULL REFERENCES scenarios(id),
        id text NOT NULL,
        type text NOT NULL,
        effective_at_s integer NOT NULL CHECK (effective_at_s >= 0),
        report_at_s integer NOT NULL CHECK (report_at_s >= 0),
        confidence double precision NOT NULL CHECK (confidence >= 0 AND confidence <= 1),
        severity double precision NOT NULL CHECK (severity >= 0 AND severity <= 1),
        source text NOT NULL,
        simulation_only boolean NOT NULL CHECK (simulation_only),
        edge_ids jsonb NOT NULL DEFAULT '[]',
        shelter_id text,
        capacity_factor double precision,
        note text NOT NULL DEFAULT '',
        PRIMARY KEY (scenario_id, id)
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS plans (
        id text PRIMARY KEY,
        scenario_id text NOT NULL,
        planner text NOT NULL,
        snapshot_time_s integer NOT NULL,
        solver_status text NOT NULL,
        valid boolean,
        body jsonb NOT NULL,
        scenario_hash text NOT NULL DEFAULT '',
        plan_version integer NOT NULL DEFAULT 1,
        repair_mode text NOT NULL DEFAULT '',
        simulation_only boolean NOT NULL DEFAULT true CHECK (simulation_only)
    )
    """,
    "ALTER TABLE plans ADD COLUMN IF NOT EXISTS scenario_hash text NOT NULL DEFAULT ''",
    "ALTER TABLE plans ADD COLUMN IF NOT EXISTS plan_version integer NOT NULL DEFAULT 1",
    "ALTER TABLE plans ADD COLUMN IF NOT EXISTS repair_mode text NOT NULL DEFAULT ''",
    "ALTER TABLE plans ADD COLUMN IF NOT EXISTS simulation_only boolean NOT NULL DEFAULT true",
    """
    CREATE TABLE IF NOT EXISTS plan_assignments (
        plan_id text NOT NULL REFERENCES plans(id),
        seq integer NOT NULL CHECK (seq >= 0),
        unit_id text NOT NULL,
        group_id text NOT NULL,
        people integer NOT NULL CHECK (people >= 0),
        origin_node text NOT NULL,
        route_edge_ids jsonb NOT NULL,
        shelter_id text NOT NULL,
        mode text NOT NULL,
        departure_tick integer NOT NULL CHECK (departure_tick >= 0),
        arrival_tick integer NOT NULL CHECK (arrival_tick >= departure_tick),
        route_role text NOT NULL,
        failure_domains jsonb NOT NULL,
        PRIMARY KEY (plan_id, seq)
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS validation_reports (
        plan_id text PRIMARY KEY REFERENCES plans(id),
        valid boolean NOT NULL,
        issues jsonb NOT NULL,
        checked_population integer NOT NULL CHECK (checked_population >= 0),
        scope text NOT NULL,
        disclaimer text NOT NULL
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS runs (
        id text PRIMARY KEY,
        scenario_hash text NOT NULL,
        planner text NOT NULL,
        seed integer NOT NULL,
        status text NOT NULL,
        body jsonb NOT NULL,
        scenario_id text,
        algorithm_version text NOT NULL DEFAULT '',
        wall_time_ms double precision
    )
    """,
    "ALTER TABLE runs ADD COLUMN IF NOT EXISTS scenario_id text",
    "ALTER TABLE runs ADD COLUMN IF NOT EXISTS algorithm_version text NOT NULL DEFAULT ''",
    "ALTER TABLE runs ADD COLUMN IF NOT EXISTS wall_time_ms double precision",
    """
    CREATE TABLE IF NOT EXISTS metrics (
        id bigserial PRIMARY KEY,
        run_id text NOT NULL REFERENCES runs(id),
        name text NOT NULL,
        value double precision NOT NULL,
        units text NOT NULL,
        group_name text NOT NULL DEFAULT 'all',
        time_s integer
    )
    """,
    "ALTER TABLE metrics ADD COLUMN IF NOT EXISTS group_name text NOT NULL DEFAULT 'all'",
)


def _connect_args(url: str) -> dict[str, Any]:
    if url.startswith("postgresql"):
        return {"connect_timeout": 20}
    return {}


def _json(value: Any) -> str:
    return json.dumps(value, default=str)


def _line(edge_geometry: list[tuple[float, float]]) -> str:
    return _json({"type": "LineString", "coordinates": [[lon, lat] for lon, lat in edge_geometry]})


def _point(lon: float, lat: float) -> str:
    return _json({"type": "Point", "coordinates": [lon, lat]})


class PostgresRepository:
    def __init__(self, url: str):
        self.url = url
        self.engine: Engine = create_engine(url, pool_pre_ping=True, connect_args=_connect_args(url))
        self.postgis_version: str | None = None

    def probe(self) -> str:
        with self.engine.connect() as connection:
            connection.execute(text("SELECT 1"))
            connection.commit()
        self.ensure_schema()
        with self.engine.connect() as connection:
            version = connection.execute(text("SELECT PostGIS_Version()")).scalar()
            connection.commit()
        self.postgis_version = str(version) if version else None
        if not self.postgis_version:
            raise RuntimeError("PostGIS_Version returned nothing")
        return self.postgis_version

    def ensure_schema(self) -> None:
        with self.engine.begin() as connection:
            for statement in SCHEMA:
                connection.execute(text(statement))

    def scenario_count(self) -> int:
        with self.engine.connect() as connection:
            count = connection.execute(text("SELECT COUNT(*) FROM scenarios")).scalar()
        return int(count or 0)

    def persist_catalog(self, store) -> None:
        for network in store.networks.values():
            self.save_network(network)
        for scenario in store.scenarios.values():
            self.save_scenario(scenario)

    def save_network(self, network: Network) -> None:
        digest = hashlib.sha256(network.model_dump_json().encode()).hexdigest()
        with self.engine.begin() as connection:
            connection.execute(
                text(
                    """
                    INSERT INTO networks (
                        id, name, city, graph_version, crs, bbox, source_manifest, limitations,
                        country, distance_method, projected_crs, content_hash, body
                    ) VALUES (
                        :id, :name, :city, :graph_version, :crs, CAST(:bbox AS jsonb), :source_manifest,
                        CAST(:limitations AS jsonb), :country, :distance_method, :projected_crs,
                        :content_hash, CAST(:body AS jsonb)
                    )
                    ON CONFLICT (id) DO UPDATE SET
                        name = EXCLUDED.name,
                        city = EXCLUDED.city,
                        graph_version = EXCLUDED.graph_version,
                        crs = EXCLUDED.crs,
                        bbox = EXCLUDED.bbox,
                        source_manifest = EXCLUDED.source_manifest,
                        limitations = EXCLUDED.limitations,
                        country = EXCLUDED.country,
                        distance_method = EXCLUDED.distance_method,
                        projected_crs = EXCLUDED.projected_crs,
                        content_hash = EXCLUDED.content_hash,
                        body = EXCLUDED.body
                    """
                ),
                {
                    "id": network.id,
                    "name": network.name,
                    "city": network.city,
                    "graph_version": network.graph_version,
                    "crs": network.crs,
                    "bbox": _json(network.bbox),
                    "source_manifest": network.source_manifest,
                    "limitations": _json(network.limitations),
                    "country": network.country,
                    "distance_method": network.distance_method,
                    "projected_crs": "EPSG:32634",
                    "content_hash": digest,
                    "body": network.model_dump_json(),
                },
            )
            connection.execute(text("DELETE FROM road_edges WHERE network_id = :id"), {"id": network.id})
            connection.execute(text("DELETE FROM nodes WHERE network_id = :id"), {"id": network.id})
            connection.execute(
                text(
                    """
                    INSERT INTO nodes (network_id, id, name, kind, geom)
                    VALUES (:network_id, :id, :name, :kind, ST_SetSRID(ST_GeomFromGeoJSON(:geom), 4326))
                    """
                ),
                [
                    {
                        "network_id": network.id,
                        "id": node.id,
                        "name": node.name,
                        "kind": node.kind,
                        "geom": _point(node.lon, node.lat),
                    }
                    for node in network.nodes
                ],
            )
            connection.execute(
                text(
                    """
                    INSERT INTO road_edges (
                        id, network_id, from_node, to_node, name, modes, length_m, capacity_per_min,
                        failure_domain, estimated, bridge, oneway, base_exposure, highway, geom
                    ) VALUES (
                        :id, :network_id, :from_node, :to_node, :name, CAST(:modes AS jsonb), :length_m,
                        :capacity_per_min, :failure_domain, :estimated, :bridge, :oneway, :base_exposure,
                        :highway, ST_SetSRID(ST_GeomFromGeoJSON(:geom), 4326)
                    )
                    """
                ),
                [
                    {
                        "id": f"{network.id}:{edge.id}",
                        "network_id": network.id,
                        "from_node": edge.from_node,
                        "to_node": edge.to_node,
                        "name": edge.name,
                        "modes": _json([mode.value for mode in edge.modes]),
                        "length_m": edge.length_m,
                        "capacity_per_min": edge.capacity_per_min,
                        "failure_domain": edge.failure_domain,
                        "estimated": edge.estimated,
                        "bridge": edge.bridge,
                        "oneway": edge.oneway,
                        "base_exposure": edge.base_exposure,
                        "highway": "",
                        "geom": _line(edge.geometry),
                    }
                    for edge in network.edges
                ],
            )

    def save_scenario(self, scenario: Scenario) -> None:
        with self.engine.begin() as connection:
            existing = connection.execute(
                text("SELECT version, content_hash FROM scenarios WHERE id = :id"),
                {"id": scenario.id},
            ).one_or_none()
            if existing is not None and existing.version == scenario.version and existing.content_hash != scenario.content_hash:
                raise ValueError(f"Scenario {scenario.id} version {scenario.version} already has a different hash")
            if existing is not None and existing.version > scenario.version:
                raise ValueError(f"Scenario {scenario.id} is already at version {existing.version}")
            connection.execute(
                text(
                    """
                    INSERT INTO scenarios (
                        id, network_id, family, seed, horizon_s, tick_s, content_hash, version, body
                    ) VALUES (
                        :id, :network_id, :family, :seed, :horizon_s, :tick_s, :content_hash, :version,
                        CAST(:body AS jsonb)
                    )
                    ON CONFLICT (id) DO UPDATE SET
                        network_id = EXCLUDED.network_id,
                        family = EXCLUDED.family,
                        seed = EXCLUDED.seed,
                        horizon_s = EXCLUDED.horizon_s,
                        tick_s = EXCLUDED.tick_s,
                        content_hash = EXCLUDED.content_hash,
                        version = EXCLUDED.version,
                        body = EXCLUDED.body
                    """
                ),
                {
                    "id": scenario.id,
                    "network_id": scenario.network_id,
                    "family": scenario.family,
                    "seed": scenario.seed,
                    "horizon_s": scenario.horizon_s,
                    "tick_s": scenario.tick_s,
                    "content_hash": scenario.content_hash,
                    "version": scenario.version,
                    "body": scenario.model_dump_json(),
                },
            )
            connection.execute(text("DELETE FROM demand_groups WHERE scenario_id = :id"), {"id": scenario.id})
            connection.execute(text("DELETE FROM shelters WHERE scenario_id = :id"), {"id": scenario.id})
            connection.execute(text("DELETE FROM incidents WHERE scenario_id = :id"), {"id": scenario.id})
            if scenario.groups:
                connection.execute(
                    text(
                        """
                        INSERT INTO demand_groups (
                            scenario_id, id, zone, label, origin_node, people, modes, assistance, earliest_departure_s
                        ) VALUES (
                            :scenario_id, :id, :zone, :label, :origin_node, :people, CAST(:modes AS jsonb),
                            :assistance, :earliest_departure_s
                        )
                        """
                    ),
                    [
                        {
                            "scenario_id": scenario.id,
                            "id": group.id,
                            "zone": group.zone,
                            "label": group.label,
                            "origin_node": group.origin_node,
                            "people": group.count,
                            "modes": _json([mode.value for mode in group.modes]),
                            "assistance": group.assistance,
                            "earliest_departure_s": group.earliest_departure_s,
                        }
                        for group in scenario.groups
                    ],
                )
            if scenario.shelters:
                connection.execute(
                    text(
                        """
                        INSERT INTO shelters (
                            scenario_id, id, node_id, name, total_capacity, accessible_capacity,
                            occupancy, accessible_occupancy, open_from_s, open_until_s, closed,
                            verification_label, modes
                        ) VALUES (
                            :scenario_id, :id, :node_id, :name, :total_capacity, :accessible_capacity,
                            :occupancy, :accessible_occupancy, :open_from_s, :open_until_s, :closed,
                            :verification_label, CAST(:modes AS jsonb)
                        )
                        """
                    ),
                    [
                        {
                            "scenario_id": scenario.id,
                            "id": shelter.id,
                            "node_id": shelter.node,
                            "name": shelter.name,
                            "total_capacity": shelter.total_capacity,
                            "accessible_capacity": shelter.accessible_capacity,
                            "occupancy": shelter.occupancy,
                            "accessible_occupancy": shelter.accessible_occupancy,
                            "open_from_s": shelter.open_from_s,
                            "open_until_s": shelter.open_until_s,
                            "closed": shelter.closed,
                            "verification_label": shelter.verification_label,
                            "modes": _json([mode.value for mode in shelter.modes]),
                        }
                        for shelter in scenario.shelters
                    ],
                )
            if scenario.incidents:
                connection.execute(
                    text(
                        """
                        INSERT INTO incidents (
                            scenario_id, id, type, effective_at_s, report_at_s, confidence, severity,
                            source, simulation_only, edge_ids, shelter_id, capacity_factor, note
                        ) VALUES (
                            :scenario_id, :id, :type, :effective_at_s, :report_at_s, :confidence, :severity,
                            :source, true, CAST(:edge_ids AS jsonb), :shelter_id, :capacity_factor, :note
                        )
                        """
                    ),
                    [
                        {
                            "scenario_id": scenario.id,
                            "id": incident.id,
                            "type": incident.type.value,
                            "effective_at_s": incident.effective_at_s,
                            "report_at_s": incident.report_at_s,
                            "confidence": incident.confidence,
                            "severity": incident.severity,
                            "source": incident.source,
                            "edge_ids": _json(incident.edge_ids),
                            "shelter_id": incident.shelter_id,
                            "capacity_factor": incident.capacity_factor,
                            "note": incident.note,
                        }
                        for incident in scenario.incidents
                    ],
                )

    def save_plan(self, plan: Plan) -> None:
        report = plan.validation
        with self.engine.begin() as connection:
            connection.execute(
                text(
                    """
                    INSERT INTO plans (
                        id, scenario_id, planner, snapshot_time_s, solver_status, valid, body,
                        scenario_hash, plan_version, repair_mode, simulation_only
                    ) VALUES (
                        :id, :scenario_id, :planner, :snapshot_time_s, :solver_status, :valid,
                        CAST(:body AS jsonb), '', :plan_version, :repair_mode, true
                    )
                    ON CONFLICT (id) DO UPDATE SET
                        scenario_id = EXCLUDED.scenario_id,
                        planner = EXCLUDED.planner,
                        snapshot_time_s = EXCLUDED.snapshot_time_s,
                        solver_status = EXCLUDED.solver_status,
                        valid = EXCLUDED.valid,
                        body = EXCLUDED.body,
                        plan_version = EXCLUDED.plan_version,
                        repair_mode = EXCLUDED.repair_mode
                    """
                ),
                {
                    "id": plan.id,
                    "scenario_id": plan.scenario_id,
                    "planner": plan.planner,
                    "snapshot_time_s": plan.snapshot_time_s,
                    "solver_status": plan.solver_status,
                    "valid": None if report is None else report.valid,
                    "body": plan.model_dump_json(),
                    "plan_version": plan.version,
                    "repair_mode": plan.repair_mode,
                },
            )
            connection.execute(text("DELETE FROM plan_assignments WHERE plan_id = :id"), {"id": plan.id})
            if plan.assignments:
                connection.execute(
                    text(
                        """
                        INSERT INTO plan_assignments (
                            plan_id, seq, unit_id, group_id, people, origin_node, route_edge_ids,
                            shelter_id, mode, departure_tick, arrival_tick, route_role, failure_domains
                        ) VALUES (
                            :plan_id, :seq, :unit_id, :group_id, :people, :origin_node, CAST(:route_edge_ids AS jsonb),
                            :shelter_id, :mode, :departure_tick, :arrival_tick, :route_role, CAST(:failure_domains AS jsonb)
                        )
                        """
                    ),
                    [
                        {
                            "plan_id": plan.id,
                            "seq": seq,
                            "unit_id": row.unit_id,
                            "group_id": row.group_id,
                            "people": row.count,
                            "origin_node": row.origin_node,
                            "route_edge_ids": _json(row.route_edge_ids),
                            "shelter_id": row.shelter_id,
                            "mode": row.mode.value,
                            "departure_tick": row.departure_tick,
                            "arrival_tick": row.arrival_tick,
                            "route_role": row.route_role,
                            "failure_domains": _json(row.failure_domains),
                        }
                        for seq, row in enumerate(plan.assignments)
                    ],
                )
            if report is not None:
                connection.execute(
                    text(
                        """
                        INSERT INTO validation_reports (plan_id, valid, issues, checked_population, scope, disclaimer)
                        VALUES (:plan_id, :valid, CAST(:issues AS jsonb), :checked_population, :scope, :disclaimer)
                        ON CONFLICT (plan_id) DO UPDATE SET
                            valid = EXCLUDED.valid,
                            issues = EXCLUDED.issues,
                            checked_population = EXCLUDED.checked_population,
                            scope = EXCLUDED.scope,
                            disclaimer = EXCLUDED.disclaimer
                        """
                    ),
                    {
                        "plan_id": plan.id,
                        "valid": report.valid,
                        "issues": _json([issue.model_dump(mode="json") for issue in report.issues]),
                        "checked_population": report.checked_population,
                        "scope": report.scope,
                        "disclaimer": report.disclaimer,
                    },
                )

    def save_run(self, record) -> None:
        payload = record.payload or {}
        body = {
            "scenario_id": record.scenario_id,
            "planner": record.planner,
            "status": record.status,
            "sync": record.sync,
            "error": record.error,
            "idempotency_key": record.idempotency_key,
            "reviewer_acknowledged": record.reviewer_acknowledged,
            "reviewer_note": record.reviewer_note,
            "payload": payload or None,
        }
        with self.engine.begin() as connection:
            connection.execute(
                text(
                    """
                    INSERT INTO runs (
                        id, scenario_hash, planner, seed, status, body, scenario_id, algorithm_version
                    ) VALUES (
                        :id, :scenario_hash, :planner, :seed, :status, CAST(:body AS jsonb), :scenario_id, ''
                    )
                    ON CONFLICT (id) DO UPDATE SET
                        scenario_hash = EXCLUDED.scenario_hash,
                        planner = EXCLUDED.planner,
                        seed = EXCLUDED.seed,
                        status = EXCLUDED.status,
                        body = EXCLUDED.body,
                        scenario_id = EXCLUDED.scenario_id
                    """
                ),
                {
                    "id": record.id,
                    "scenario_hash": str(payload.get("scenario_hash") or ""),
                    "planner": record.planner,
                    "seed": int(payload.get("seed") or 0),
                    "status": record.status,
                    "body": _json(body),
                    "scenario_id": record.scenario_id,
                },
            )
            connection.execute(text("DELETE FROM metrics WHERE run_id = :id"), {"id": record.id})
            metrics = payload.get("metrics") or []
            if metrics:
                connection.execute(
                    text(
                        """
                        INSERT INTO metrics (run_id, name, value, units, group_name, time_s)
                        VALUES (:run_id, :name, :value, :units, :group_name, :time_s)
                        """
                    ),
                    [
                        {
                            "run_id": record.id,
                            "name": point["name"],
                            "value": float(point["value"]),
                            "units": point.get("units") or "",
                            "group_name": point.get("group") or "all",
                            "time_s": point.get("time_s"),
                        }
                        for point in metrics
                        if isinstance(point, dict) and "name" in point and "value" in point
                    ],
                )

    def hydrate(self, store) -> None:
        from app.domain.models import Network, Plan, Scenario
        from app.store import RunRecord

        with self.engine.connect() as connection:
            networks = connection.execute(text("SELECT body FROM networks WHERE body IS NOT NULL")).scalars()
            for raw in networks:
                network = Network.model_validate(raw if isinstance(raw, dict) else json.loads(raw))
                store.networks[network.id] = network
            scenarios = connection.execute(text("SELECT body FROM scenarios")).scalars()
            for raw in scenarios:
                scenario = Scenario.model_validate(raw if isinstance(raw, dict) else json.loads(raw))
                store.scenarios[scenario.id] = scenario
            plans = connection.execute(text("SELECT body FROM plans")).scalars()
            for raw in plans:
                plan = Plan.model_validate(raw if isinstance(raw, dict) else json.loads(raw))
                store.plans[plan.id] = plan
            runs = connection.execute(text("SELECT id, body FROM runs")).mappings()
            for row in runs:
                raw = row["body"]
                body = raw if isinstance(raw, dict) else json.loads(raw)
                record = RunRecord(
                    id=row["id"],
                    scenario_id=body.get("scenario_id") or "",
                    planner=body.get("planner") or "",
                    status=body.get("status") or "unknown",
                    sync=bool(body.get("sync")),
                    error=body.get("error"),
                    payload=body.get("payload"),
                    idempotency_key=body.get("idempotency_key"),
                    reviewer_acknowledged=bool(body.get("reviewer_acknowledged")),
                    reviewer_note=body.get("reviewer_note") or "",
                )
                store.runs[record.id] = record
                if record.idempotency_key:
                    store.idempotency[record.idempotency_key] = record.id
                for plan in (record.payload or {}).get("plans") or []:
                    if isinstance(plan, dict) and plan.get("id") and plan["id"] not in store.plans:
                        store.plans[plan["id"]] = Plan.model_validate(plan)
