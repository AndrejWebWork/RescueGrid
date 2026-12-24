"""Synthetic medical entities. They are not a census of real hospitals or patients."""

from __future__ import annotations

from enum import Enum
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


class HospitalStatus(str, Enum):
    open = "open"
    degraded = "degraded"
    closed = "closed"
    overloaded = "overloaded"


class FailureMode(str, Enum):
    none = "none"
    beds = "beds"
    icu = "icu"
    staff = "staff"
    equipment = "equipment"
    access = "access"


class Severity(str, Enum):
    minor = "minor"
    moderate = "moderate"
    severe = "severe"
    critical = "critical"


class Specialty(str, Enum):
    trauma = "Trauma"
    burns = "Burns"
    pediatric = "Pediatric"
    cardiac = "Cardiac"
    stroke = "Stroke"
    icu = "ICU"
    general = "General"


class InjuryType(str, Enum):
    trauma = "Trauma"
    burns = "Burns"
    pediatric = "Pediatric"
    cardiac = "Cardiac"
    respiratory = "Respiratory"
    stroke = "Stroke"
    general = "General"
    mass_casualty = "MassCasualty"


class Readiness(str, Enum):
    functional = "functional"
    partial = "partial"
    nonfunctional = "nonfunctional"


class HospitalSpecialty(BaseModel):
    """Rough specialty split. Not a ward census and not a live bed count."""

    model_config = ConfigDict(extra="forbid")

    specialty: Specialty
    beds: int = Field(ge=0)
    icu: int = Field(default=0, ge=0)
    theatres: int = Field(default=0, ge=0)


class Hospital(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: str
    name: str
    node: str
    beds: int = Field(ge=0)
    icu: int = Field(ge=0)
    staff: int = Field(ge=0)
    equipment: dict[str, int] = Field(default_factory=dict)
    status: HospitalStatus = HospitalStatus.open
    failure_mode: FailureMode = FailureMode.none
    city: str = ""
    country: str = ""
    lon: float | None = None
    lat: float | None = None
    trauma_level: Literal["I", "II", "III", "unspecified"] = "unspecified"
    helicopter: bool = False
    theatres: int = Field(default=0, ge=0)
    readiness: Readiness = Readiness.functional
    specialties: list[HospitalSpecialty] = Field(default_factory=list)
    ownership: Literal["public", "private", "unspecified"] = "unspecified"
    beds_published: bool = True
    capacity_source: str = ""
    verification_label: Literal["scenario_only_synthetic"] = "scenario_only_synthetic"
    note: str = (
        "Synthetic hospital for the exercise. Not a real facility and not a statement "
        "that it can receive patients. Beds, ICU, theatres and helicopter flags are "
        "rough research estimates, not operational capacity."
    )


class MedicalResource(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: str
    kind: str
    hospital_id: str
    quantity: int = Field(ge=0)
    minimum: int = Field(ge=0)


class CasualtyGroup(BaseModel):
    """Aggregated casualties. The model does not store names or clinical records."""

    model_config = ConfigDict(extra="forbid")

    id: str
    label: str
    origin_node: str
    count: int = Field(ge=0)
    severity: Severity
    injury_type: InjuryType = InjuryType.general
    needs_icu: int = Field(ge=0)


class MedicalIncident(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: str
    type: Literal["hospital_failure", "casualty_surge", "resource_shortage"]
    hospital_id: str | None = None
    resource_id: str | None = None
    casualty_group_id: str | None = None
    effective_at_s: int = Field(ge=0)
    report_at_s: int = Field(ge=0)
    confidence: float = Field(default=1.0, ge=0, le=1)
    bed_factor: float | None = Field(default=None, ge=0, le=1)
    icu_factor: float | None = Field(default=None, ge=0, le=1)
    extra_count: int = Field(default=0, ge=0)
    failure_mode: FailureMode = FailureMode.none
    simulation_only: Literal[True] = True
    note: str = ""


class MedicalAssignment(BaseModel):
    model_config = ConfigDict(extra="forbid")

    group_id: str
    count: int = Field(ge=0)
    hospital_id: str
    route_edge_ids: list[str]
    departure_tick: int = Field(ge=0)
    arrival_tick: int = Field(ge=0)
    diverted_from: str | None = None
    reason: str = ""
    matched_specialty: str = ""
    cross_border: bool = False


class MedicalTransfer(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: str
    from_hospital: str | None = None
    to_hospital: str
    resource_id: str | None = None
    casualty_group_id: str | None = None
    count: int = Field(ge=0)
    reason: str
    suggestion: bool = False


class HospitalView(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: str
    name: str
    status: HospitalStatus
    failure_mode: FailureMode
    beds: int
    icu: int
    beds_available: int
    icu_available: int
    occupied: int
    icu_occupied: int
    utilization: float
    projected_utilization: float
    overload_risk: Literal["low", "high"]
    city: str = ""
    country: str = ""
    trauma_level: Literal["I", "II", "III", "unspecified"] = "unspecified"
    helicopter: bool = False
    readiness: Readiness = Readiness.functional
    specialties: list[str] = Field(default_factory=list)
    ownership: Literal["public", "private", "unspecified"] = "unspecified"
    lon: float | None = None
    lat: float | None = None
    beds_published: bool = True
    capacity_source: str = ""
    note: str = ""


class ResourceAlert(BaseModel):
    model_config = ConfigDict(extra="forbid")

    resource_id: str
    hospital_id: str
    kind: str
    on_hand: int
    minimum: int
    shortfall: int


class MedicalCase(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: str
    scenario_id: str
    hospitals: list[Hospital]
    resources: list[MedicalResource]
    casualties: list[CasualtyGroup]
    incidents: list[MedicalIncident] = Field(default_factory=list)
    simulation_only: Literal[True] = True
    assumptions: list[str] = Field(default_factory=list)
