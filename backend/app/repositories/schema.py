"""Portable tables plus a PostGIS geometry column when the server supports it."""

from sqlalchemy import JSON, Float, Integer, String, Text
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column


class Base(DeclarativeBase):
    pass


class NetworkRow(Base):
    __tablename__ = "networks"
    id: Mapped[str] = mapped_column(String(80), primary_key=True)
    name: Mapped[str] = mapped_column(String(200))
    city: Mapped[str] = mapped_column(String(120))
    graph_version: Mapped[str] = mapped_column(String(80))
    crs: Mapped[str] = mapped_column(String(32), default="EPSG:4326")
    bbox: Mapped[str] = mapped_column(Text)
    limitations: Mapped[dict] = mapped_column(JSON)


class RoadEdgeRow(Base):
    __tablename__ = "road_edges"
    id: Mapped[str] = mapped_column(String(120), primary_key=True)
    network_id: Mapped[str] = mapped_column(String(80), index=True)
    from_node: Mapped[str] = mapped_column(String(80))
    to_node: Mapped[str] = mapped_column(String(80))
    length_m: Mapped[float] = mapped_column(Float)
    capacity_per_min: Mapped[int] = mapped_column(Integer)
    failure_domain: Mapped[str] = mapped_column(String(120))
    geometry_geojson: Mapped[str] = mapped_column(Text)
    estimated: Mapped[int] = mapped_column(Integer, default=1)


class ScenarioRow(Base):
    __tablename__ = "scenarios"
    id: Mapped[str] = mapped_column(String(80), primary_key=True)
    network_id: Mapped[str] = mapped_column(String(80), index=True)
    family: Mapped[str] = mapped_column(String(16))
    seed: Mapped[int] = mapped_column(Integer)
    content_hash: Mapped[str] = mapped_column(String(64))
    version: Mapped[int] = mapped_column(Integer)
    body: Mapped[dict] = mapped_column(JSON)


class NodeRow(Base):
    __tablename__ = "nodes"
    network_id: Mapped[str] = mapped_column(String(80), primary_key=True)
    id: Mapped[str] = mapped_column(String(80), primary_key=True)
    name: Mapped[str] = mapped_column(String(200))
    kind: Mapped[str] = mapped_column(String(32))
    lon: Mapped[float] = mapped_column(Float)
    lat: Mapped[float] = mapped_column(Float)


class DemandGroupRow(Base):
    __tablename__ = "demand_groups"
    scenario_id: Mapped[str] = mapped_column(String(80), primary_key=True)
    id: Mapped[str] = mapped_column(String(80), primary_key=True)
    zone: Mapped[str] = mapped_column(String(80))
    origin_node: Mapped[str] = mapped_column(String(80))
    people: Mapped[int] = mapped_column(Integer)
    assistance: Mapped[int] = mapped_column(Integer)


class ShelterRow(Base):
    __tablename__ = "shelters"
    scenario_id: Mapped[str] = mapped_column(String(80), primary_key=True)
    id: Mapped[str] = mapped_column(String(80), primary_key=True)
    node_id: Mapped[str] = mapped_column(String(80))
    total_capacity: Mapped[int] = mapped_column(Integer)
    accessible_capacity: Mapped[int] = mapped_column(Integer)
    verification_label: Mapped[str] = mapped_column(String(64))


class IncidentRow(Base):
    __tablename__ = "incidents"
    scenario_id: Mapped[str] = mapped_column(String(80), primary_key=True)
    id: Mapped[str] = mapped_column(String(80), primary_key=True)
    type: Mapped[str] = mapped_column(String(40))
    effective_at_s: Mapped[int] = mapped_column(Integer)
    report_at_s: Mapped[int] = mapped_column(Integer)
    simulation_only: Mapped[int] = mapped_column(Integer)


class HospitalRow(Base):
    __tablename__ = "hospitals"
    scenario_id: Mapped[str] = mapped_column(String(80), primary_key=True)
    id: Mapped[str] = mapped_column(String(80), primary_key=True)
    node_id: Mapped[str] = mapped_column(String(80))
    beds: Mapped[int] = mapped_column(Integer)
    icu: Mapped[int] = mapped_column(Integer)
    staff: Mapped[int] = mapped_column(Integer)
    status: Mapped[str] = mapped_column(String(32))
    failure_mode: Mapped[str] = mapped_column(String(32))
    verification_label: Mapped[str] = mapped_column(String(64))
    city: Mapped[str] = mapped_column(String(80), default="")
    country: Mapped[str] = mapped_column(String(80), default="")
    trauma_level: Mapped[str] = mapped_column(String(16), default="unspecified")
    helicopter: Mapped[int] = mapped_column(Integer, default=0)
    theatres: Mapped[int] = mapped_column(Integer, default=0)
    readiness: Mapped[str] = mapped_column(String(32), default="functional")
    specialties: Mapped[dict] = mapped_column(JSON, default=list)


class MedicalResourceRow(Base):
    __tablename__ = "medical_resources"
    scenario_id: Mapped[str] = mapped_column(String(80), primary_key=True)
    id: Mapped[str] = mapped_column(String(80), primary_key=True)
    hospital_id: Mapped[str] = mapped_column(String(80))
    kind: Mapped[str] = mapped_column(String(80))
    quantity: Mapped[int] = mapped_column(Integer)
    minimum: Mapped[int] = mapped_column(Integer)


class CasualtyGroupRow(Base):
    __tablename__ = "casualty_groups"
    scenario_id: Mapped[str] = mapped_column(String(80), primary_key=True)
    id: Mapped[str] = mapped_column(String(80), primary_key=True)
    origin_node: Mapped[str] = mapped_column(String(80))
    people: Mapped[int] = mapped_column(Integer)
    severity: Mapped[str] = mapped_column(String(32))
    injury_type: Mapped[str] = mapped_column(String(32), default="General")
    needs_icu: Mapped[int] = mapped_column(Integer)


class MedicalAssignmentRow(Base):
    __tablename__ = "medical_assignments"
    plan_id: Mapped[str] = mapped_column(String(80), primary_key=True)
    seq: Mapped[int] = mapped_column(Integer, primary_key=True)
    group_id: Mapped[str] = mapped_column(String(80))
    hospital_id: Mapped[str] = mapped_column(String(80))
    people: Mapped[int] = mapped_column(Integer)
    route_edge_ids: Mapped[dict] = mapped_column(JSON)
    reason: Mapped[str] = mapped_column(String(400), default="")
    matched_specialty: Mapped[str] = mapped_column(String(32), default="")
    cross_border: Mapped[int] = mapped_column(Integer, default=0)


class SourceManifestRow(Base):
    __tablename__ = "source_manifests"
    id: Mapped[str] = mapped_column(String(80), primary_key=True)
    sha256: Mapped[str] = mapped_column(String(64))
    license: Mapped[str] = mapped_column(String(80))
    content_hash: Mapped[str] = mapped_column(String(64))
    body: Mapped[dict] = mapped_column(JSON)
