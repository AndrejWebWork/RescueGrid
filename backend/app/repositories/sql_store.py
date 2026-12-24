"""Portable SQLAlchemy writer used by the SQLite tests.

The API does not call this module. When DATABASE_URL reaches PostGIS, the
process uses app.repositories.postgres. Without that connection it keeps the
in-memory catalog.
"""

from __future__ import annotations

import json

from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from app.domain.medical import MedicalCase
from app.domain.models import Network, Scenario
from app.repositories.schema import (
    Base,
    CasualtyGroupRow,
    DemandGroupRow,
    HospitalRow,
    IncidentRow,
    MedicalAssignmentRow,
    MedicalResourceRow,
    NetworkRow,
    NodeRow,
    RoadEdgeRow,
    ScenarioRow,
    ShelterRow,
    SourceManifestRow,
)


def save_network(url: str, network: Network) -> None:
    engine = create_engine(url)
    Base.metadata.create_all(engine)
    with Session(engine) as session:
        session.merge(
            NetworkRow(
                id=network.id,
                name=network.name,
                city=network.city,
                graph_version=network.graph_version,
                crs=network.crs,
                bbox=json.dumps(network.bbox),
                limitations={"notes": network.limitations},
            )
        )
        for node in network.nodes:
            session.merge(
                NodeRow(
                    network_id=network.id,
                    id=node.id,
                    name=node.name,
                    kind=node.kind,
                    lon=node.lon,
                    lat=node.lat,
                )
            )
        for edge in network.edges:
            session.merge(
                RoadEdgeRow(
                    id=f"{network.id}:{edge.id}",
                    network_id=network.id,
                    from_node=edge.from_node,
                    to_node=edge.to_node,
                    length_m=edge.length_m,
                    capacity_per_min=edge.capacity_per_min,
                    failure_domain=edge.failure_domain,
                    geometry_geojson=json.dumps({"type": "LineString", "coordinates": list(edge.geometry)}),
                    estimated=1 if edge.estimated else 0,
                )
            )
        session.commit()


def save_scenario(url: str, scenario: Scenario) -> None:
    """Insert a sealed scenario. A second write with the same id and version is refused."""
    engine = create_engine(url)
    Base.metadata.create_all(engine)
    with Session(engine) as session:
        existing = session.get(ScenarioRow, scenario.id)
        if existing is not None and existing.version == scenario.version and existing.content_hash != scenario.content_hash:
            raise ValueError(f"Scenario {scenario.id} version {scenario.version} already has a different hash")
        if existing is not None and existing.version > scenario.version:
            raise ValueError(f"Scenario {scenario.id} is already at version {existing.version}")
        session.merge(
            ScenarioRow(
                id=scenario.id,
                network_id=scenario.network_id,
                family=scenario.family,
                seed=scenario.seed,
                content_hash=scenario.content_hash,
                version=scenario.version,
                body=scenario.model_dump(mode="json"),
            )
        )
        for group in scenario.groups:
            session.merge(
                DemandGroupRow(
                    scenario_id=scenario.id,
                    id=group.id,
                    zone=group.zone,
                    origin_node=group.origin_node,
                    people=group.count,
                    assistance=1 if group.assistance else 0,
                )
            )
        for shelter in scenario.shelters:
            session.merge(
                ShelterRow(
                    scenario_id=scenario.id,
                    id=shelter.id,
                    node_id=shelter.node,
                    total_capacity=shelter.total_capacity,
                    accessible_capacity=shelter.accessible_capacity,
                    verification_label=shelter.verification_label,
                )
            )
        for incident in scenario.incidents:
            session.merge(
                IncidentRow(
                    scenario_id=scenario.id,
                    id=incident.id,
                    type=incident.type.value,
                    effective_at_s=incident.effective_at_s,
                    report_at_s=incident.report_at_s,
                    simulation_only=1,
                )
            )
        session.commit()


def save_medical_case(url: str, case: MedicalCase, assignments: list | None = None, plan_id: str = "") -> None:
    engine = create_engine(url)
    Base.metadata.create_all(engine)
    with Session(engine) as session:
        for hospital in case.hospitals:
            session.merge(
                HospitalRow(
                    scenario_id=case.scenario_id,
                    id=hospital.id,
                    node_id=hospital.node,
                    beds=hospital.beds,
                    icu=hospital.icu,
                    staff=hospital.staff,
                    status=hospital.status.value,
                    failure_mode=hospital.failure_mode.value,
                    verification_label=hospital.verification_label,
                    city=hospital.city,
                    country=hospital.country,
                    trauma_level=hospital.trauma_level,
                    helicopter=1 if hospital.helicopter else 0,
                    theatres=hospital.theatres,
                    readiness=hospital.readiness.value,
                    specialties=[item.model_dump(mode="json") for item in hospital.specialties],
                )
            )
        for stock in case.resources:
            session.merge(
                MedicalResourceRow(
                    scenario_id=case.scenario_id,
                    id=stock.id,
                    hospital_id=stock.hospital_id,
                    kind=stock.kind,
                    quantity=stock.quantity,
                    minimum=stock.minimum,
                )
            )
        for group in case.casualties:
            session.merge(
                CasualtyGroupRow(
                    scenario_id=case.scenario_id,
                    id=group.id,
                    origin_node=group.origin_node,
                    people=group.count,
                    severity=group.severity.value,
                    injury_type=group.injury_type.value,
                    needs_icu=group.needs_icu,
                )
            )
        for seq, row in enumerate(assignments or []):
            session.merge(
                MedicalAssignmentRow(
                    plan_id=plan_id or case.id,
                    seq=seq,
                    group_id=row.group_id,
                    hospital_id=row.hospital_id,
                    people=row.count,
                    route_edge_ids=row.route_edge_ids,
                    reason=row.reason,
                    matched_specialty=row.matched_specialty,
                    cross_border=1 if row.cross_border else 0,
                )
            )
        session.commit()


def save_manifest(url: str, manifest_id: str, record: dict) -> None:
    engine = create_engine(url)
    Base.metadata.create_all(engine)
    with Session(engine) as session:
        session.merge(
            SourceManifestRow(
                id=manifest_id,
                sha256=record["sha256"],
                license=record["license"],
                content_hash=record.get("content_hash", ""),
                body=record,
            )
        )
        session.commit()
