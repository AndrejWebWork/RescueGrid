"""Fold reported medical incidents into hospital and stock state."""

from __future__ import annotations

import math

from app.domain.medical import (
    FailureMode,
    Hospital,
    HospitalStatus,
    HospitalView,
    MedicalIncident,
    MedicalResource,
    Readiness,
)


class MedicalWorld:
    def __init__(self, hospitals: list[Hospital], resources: list[MedicalResource]) -> None:
        self.hospitals = {hospital.id: hospital.model_copy(deep=True) for hospital in hospitals}
        self.resources = {resource.id: resource.model_copy(deep=True) for resource in resources}
        self.bed_factor = {hospital.id: 1.0 for hospital in hospitals}
        self.icu_factor = {hospital.id: 1.0 for hospital in hospitals}
        self.extra = {group_id: 0 for group_id in []}
        self.seen: set[str] = set()

    def apply(self, incident: MedicalIncident) -> None:
        if incident.id in self.seen:
            return
        self.seen.add(incident.id)
        hospital = self.hospitals.get(incident.hospital_id or "")
        if incident.type == "hospital_failure" and hospital is not None:
            hospital.failure_mode = incident.failure_mode
            if incident.failure_mode == FailureMode.access or incident.bed_factor == 0:
                hospital.status = HospitalStatus.closed
                hospital.readiness = Readiness.nonfunctional
            else:
                hospital.status = HospitalStatus.degraded
                hospital.readiness = Readiness.partial
            if incident.bed_factor is not None:
                self.bed_factor[hospital.id] = min(self.bed_factor[hospital.id], incident.bed_factor)
            if incident.icu_factor is not None:
                self.icu_factor[hospital.id] = min(self.icu_factor[hospital.id], incident.icu_factor)
            if incident.failure_mode == FailureMode.icu and incident.icu_factor is None:
                self.icu_factor[hospital.id] = 0.0
            if incident.failure_mode == FailureMode.beds and incident.bed_factor is None:
                self.bed_factor[hospital.id] = 0.0
        elif incident.type == "resource_shortage" and incident.resource_id in self.resources:
            stock = self.resources[incident.resource_id]
            if incident.bed_factor is not None:
                stock.quantity = int(math.floor(stock.quantity * incident.bed_factor))
            else:
                stock.quantity = 0
        elif incident.type == "casualty_surge" and incident.casualty_group_id:
            self.extra[incident.casualty_group_id] = self.extra.get(incident.casualty_group_id, 0) + incident.extra_count

    def beds_open(self, hospital_id: str) -> int:
        hospital = self.hospitals[hospital_id]
        if hospital.status == HospitalStatus.closed or hospital.failure_mode == FailureMode.access:
            return 0
        return int(math.floor(hospital.beds * self.bed_factor[hospital_id]))

    def icu_open(self, hospital_id: str) -> int:
        hospital = self.hospitals[hospital_id]
        if hospital.status == HospitalStatus.closed or hospital.failure_mode in {FailureMode.access, FailureMode.icu}:
            return 0
        return int(math.floor(hospital.icu * self.icu_factor[hospital_id]))


def views(
    world: MedicalWorld,
    occupied: dict[str, int],
    icu_occupied: dict[str, int],
    incoming: dict[str, int],
) -> list[HospitalView]:
    rows = []
    for hospital in world.hospitals.values():
        beds = world.beds_open(hospital.id)
        icu = world.icu_open(hospital.id)
        used = occupied.get(hospital.id, 0)
        icu_used = icu_occupied.get(hospital.id, 0)
        projected = used + incoming.get(hospital.id, 0)
        utilization = (used / beds) if beds else (1.0 if used else 0.0)
        projected_utilization = (projected / beds) if beds else (1.0 if projected else 0.0)
        status = hospital.status
        if beds == 0 and hospital.failure_mode != FailureMode.none:
            status = HospitalStatus.closed
        elif projected > beds:
            status = HospitalStatus.overloaded
        elif hospital.failure_mode != FailureMode.none or utilization >= 0.9:
            status = HospitalStatus.degraded if status != HospitalStatus.closed else status
        rows.append(
            HospitalView(
                id=hospital.id,
                name=hospital.name,
                status=status,
                failure_mode=hospital.failure_mode,
                beds=beds,
                icu=icu,
                beds_available=max(0, beds - used),
                icu_available=max(0, icu - icu_used),
                occupied=used,
                icu_occupied=icu_used,
                utilization=round(utilization, 4),
                projected_utilization=round(projected_utilization, 4),
                overload_risk="high" if projected_utilization >= 0.9 else "low",
                city=hospital.city,
                country=hospital.country,
                trauma_level=hospital.trauma_level,
                helicopter=hospital.helicopter,
                readiness=hospital.readiness,
                specialties=[item.specialty.value for item in hospital.specialties],
                ownership=hospital.ownership,
                lon=hospital.lon,
                lat=hospital.lat,
                beds_published=hospital.beds_published,
                capacity_source=hospital.capacity_source,
                note=hospital.note,
            )
        )
    return rows
