"""Medical clock on the same ticks as the evacuation exercise.

Casualty counts are separate from the evacuation population. A diversion before
arrival restarts from the origin. The model does not track an ambulance mid-route.
"""

from __future__ import annotations

from pydantic import BaseModel, ConfigDict, Field

from app.domain.medical import HospitalView, MedicalAssignment, MedicalCase, MedicalTransfer, ResourceAlert
from app.domain.models import MetricPoint, Network, Scenario, ValidationReport
from app.domain.traversal import NetworkIndex
from app.medical.predict import flag
from app.medical.resources import alerts, suggestions
from app.medical.routing import assign_casualties
from app.medical.status import MedicalWorld, views
from app.validation.medical import validate_medical


class MedicalResult(BaseModel):
    model_config = ConfigDict(extra="forbid")

    simulation_only: bool = True
    hospitals: list[HospitalView]
    assignments: list[MedicalAssignment]
    transfers: list[MedicalTransfer]
    alerts: list[ResourceAlert]
    overload_flags: list[str]
    metrics: list[MetricPoint]
    validation: ValidationReport
    assumptions: list[str] = Field(default_factory=list)


def run_medical(
    network: Network,
    scenario: Scenario,
    case: MedicalCase,
    closed_by_tick: dict[int, list[str]] | None = None,
) -> MedicalResult:
    index = NetworkIndex(network)
    reported = MedicalWorld(case.hospitals, case.resources)
    counts = {group.id: group.count for group in case.casualties}
    assignments: list[MedicalAssignment] = []
    last_tick = scenario.horizon_s // scenario.tick_s
    for tick in range(last_tick + 1):
        time_s = tick * scenario.tick_s
        fresh = False
        for incident in case.incidents:
            if incident.report_at_s <= time_s and incident.id not in reported.seen:
                reported.apply(incident)
                fresh = True
        for group in case.casualties:
            counts[group.id] = group.count + reported.extra.get(group.id, 0)
        if tick == 0 or fresh:
            closed = set((closed_by_tick or {}).get(tick, []))
            assignments = assign_casualties(
                index=index,
                world=reported,
                groups=case.casualties,
                counts=counts,
                closed=closed,
                tick_s=scenario.tick_s,
                departure_tick=tick,
            )
    world = reported
    report = validate_medical(case, assignments, world, index, scenario.tick_s, set((closed_by_tick or {}).get(last_tick, [])))
    occupied: dict[str, int] = {}
    icu_occupied: dict[str, int] = {}
    for row in assignments:
        if row.arrival_tick <= last_tick:
            occupied[row.hospital_id] = occupied.get(row.hospital_id, 0) + row.count
            group = next(item for item in case.casualties if item.id == row.group_id)
            if group.severity.value == "critical":
                icu_occupied[row.hospital_id] = icu_occupied.get(row.hospital_id, 0) + row.count
    incoming = {}
    for row in assignments:
        if row.arrival_tick > last_tick:
            incoming[row.hospital_id] = incoming.get(row.hospital_id, 0) + row.count
    board = views(world, occupied, icu_occupied, incoming)
    found = alerts(world)
    proposed = suggestions(world, found)
    diverted = [
        MedicalTransfer(
            id=f"divert-{row.group_id}-{row.hospital_id}",
            from_hospital=row.diverted_from,
            to_hospital=row.hospital_id,
            casualty_group_id=row.group_id,
            count=row.count,
            reason="Hospital failure in the reported snapshot. Simulated diversion only.",
            suggestion=False,
        )
        for row in assignments
        if row.diverted_from
    ]
    demand = sum(counts.values())
    served = sum(row.count for row in assignments if row.arrival_tick <= last_tick)
    attempted = sum(row.count for row in assignments)
    flags = flag(board)
    metrics = [
        MetricPoint(name="hospital_utilization_max", value=max((view.utilization for view in board), default=0.0), units="fraction"),
        MetricPoint(name="unmet_medical_demand", value=max(0, demand - served), units="people"),
        MetricPoint(name="transfer_success", value=(served / attempted) if attempted else 1.0, units="fraction"),
        MetricPoint(name="icu_utilization_max", value=_icu_max(board), units="fraction"),
        MetricPoint(name="resource_shortages", value=len(found), units="count"),
        MetricPoint(name="overload_flags", value=len(flags), units="count"),
        MetricPoint(name="cross_border_people", value=sum(row.count for row in assignments if row.cross_border), units="people"),
        MetricPoint(
            name="specialty_matched_people",
            value=sum(row.count for row in assignments if row.matched_specialty),
            units="people",
        ),
    ]
    return MedicalResult(
        hospitals=board,
        assignments=assignments,
        transfers=[*diverted, *proposed],
        alerts=found,
        overload_flags=flags,
        metrics=metrics,
        validation=report,
        assumptions=[
            *case.assumptions,
            "Medical routing runs after the evacuation plan and does not change it.",
            "Diversion restarts from the casualty origin. Mid-route ambulance position is not modeled.",
            "Resource shifts are suggestions. They are not executed and they are not a dispatch.",
            "Overload risk is projected occupancy divided by open synthetic beds, flagged at 0.9.",
        ],
    )


def _icu_max(board: list[HospitalView]) -> float:
    ratios = []
    for view in board:
        if view.icu:
            ratios.append(view.icu_occupied / view.icu)
    return max(ratios, default=0.0)
