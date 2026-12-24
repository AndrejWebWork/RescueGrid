"""Independent check of medical assignments.

This module does not import the solver or the evacuation planner.
"""

from __future__ import annotations

from collections import defaultdict

from app.domain.medical import MedicalAssignment, MedicalCase
from app.domain.models import TransportMode, ValidationIssue, ValidationReport
from app.domain.traversal import NetworkIndex, path_nodes, route_travel_ticks
from app.medical.status import MedicalWorld


def validate_medical(
    case: MedicalCase,
    assignments: list[MedicalAssignment],
    world: MedicalWorld,
    index: NetworkIndex,
    tick_s: int,
    closed: set[str],
) -> ValidationReport:
    issues: list[ValidationIssue] = []
    groups = {group.id: group for group in case.casualties}
    used = defaultdict(int)
    icu_used = defaultdict(int)
    for row in assignments:
        group = groups.get(row.group_id)
        if group is None:
            issues.append(ValidationIssue(code="unknown_casualty", message=f"Unknown casualty group {row.group_id}."))
            continue
        if row.hospital_id not in world.hospitals:
            issues.append(ValidationIssue(code="unknown_hospital", message=f"Unknown hospital {row.hospital_id}.", unit_id=row.group_id))
            continue
        if world.beds_open(row.hospital_id) <= 0:
            issues.append(ValidationIssue(code="hospital_closed", message=f"{row.hospital_id} has no open beds in the reported state.", unit_id=row.group_id))
        try:
            nodes = path_nodes(index, group.origin_node, row.route_edge_ids)
        except ValueError:
            nodes = []
        if not row.route_edge_ids and group.origin_node != world.hospitals[row.hospital_id].node:
            issues.append(ValidationIssue(code="broken_route", message="Empty medical route does not start at the hospital.", unit_id=row.group_id))
        elif row.route_edge_ids and (not nodes or nodes[0] != group.origin_node or nodes[-1] != world.hospitals[row.hospital_id].node):
            issues.append(ValidationIssue(code="broken_route", message="Medical route does not connect the origin to the hospital.", unit_id=row.group_id))
        for edge_id in row.route_edge_ids:
            if edge_id in closed:
                issues.append(ValidationIssue(code="closed_edge", message=f"{edge_id} is closed for the medical route.", unit_id=row.group_id))
            edge = index.edges.get(edge_id)
            if edge is not None and TransportMode.vehicle not in edge.modes:
                issues.append(ValidationIssue(code="mode_forbidden", message=f"{edge_id} does not allow a vehicle.", unit_id=row.group_id))
        if row.route_edge_ids:
            travel = route_travel_ticks(index, row.route_edge_ids, TransportMode.vehicle, tick_s)
            if row.arrival_tick != row.departure_tick + travel:
                issues.append(ValidationIssue(code="time_mismatch", message="Medical arrival tick does not match travel time.", unit_id=row.group_id))
        used[row.hospital_id] += row.count
        if group.severity.value == "critical":
            icu_used[row.hospital_id] += row.count
        used_group = sum(item.count for item in assignments if item.group_id == group.id)
        if used_group > group.count + world.extra.get(group.id, 0):
            issues.append(ValidationIssue(code="casualty_over", message=f"{group.id} is assigned more people than the aggregate.", unit_id=group.id))
    for hospital_id, count in used.items():
        if count > world.beds_open(hospital_id):
            issues.append(ValidationIssue(code="beds_over", message=f"{hospital_id} assignments exceed open beds."))
    for hospital_id, count in icu_used.items():
        if count > world.icu_open(hospital_id):
            issues.append(ValidationIssue(code="icu_over", message=f"{hospital_id} assignments exceed open ICU places."))
    population = sum(group.count + world.extra.get(group.id, 0) for group in case.casualties)
    return ValidationReport(
        valid=not issues,
        issues=issues,
        checked_population=population,
        scope="reported_medical_snapshot",
        disclaimer=(
            "A valid medical assignment satisfies the synthetic bed, ICU and route rules. "
            "It is not a clinical decision and not a dispatch order."
        ),
    )
