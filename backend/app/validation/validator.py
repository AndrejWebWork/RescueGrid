"""Independent checker.

It rebuilds travel times, entry loads and admissions from the plan text.
It does not import the solver.
"""

from __future__ import annotations

import math
from collections import defaultdict

from app.domain.models import (
    Plan,
    PlannerConfig,
    Shelter,
    ValidationIssue,
    ValidationReport,
)
from app.domain.traversal import (
    NetworkIndex,
    path_nodes,
    route_travel_ticks,
    travel_ticks,
)
from app.planners.interface import PlanRequest
from app.validation.integrity import population_issues


def _scaled(shelter: Shelter, factor: float) -> tuple[int, int]:
    total = int(math.floor(shelter.total_capacity * factor))
    access = min(total, int(math.floor(shelter.accessible_capacity * factor)))
    return total, access


def validate_plan(plan: Plan, request: PlanRequest, config: PlannerConfig | None = None) -> ValidationReport:
    issues: list[ValidationIssue] = []
    index = NetworkIndex(request.network)
    units = {unit.id: unit for unit in request.units}
    if len(units) != len(request.units):
        issues.append(ValidationIssue(code="duplicate_unit", message="Duplicate replannable unit ids."))

    assigned = defaultdict(int)
    for row in plan.assignments:
        if row.count < 0:
            issues.append(ValidationIssue(code="negative", message="Negative assignment.", unit_id=row.unit_id))
            continue
        unit = units.get(row.unit_id)
        if unit is None:
            issues.append(ValidationIssue(code="unknown_unit", message=f"Unknown unit {row.unit_id}.", unit_id=row.unit_id))
            continue
        assigned[row.unit_id] += row.count
        if row.count == 0:
            continue
        if row.departure_tick < max(unit.earliest_tick, request.snapshot.tick):
            issues.append(
                ValidationIssue(
                    code="early_departure",
                    message="Departure is earlier than the group allows or earlier than the snapshot.",
                    unit_id=row.unit_id,
                )
            )
        if row.mode not in unit.modes:
            issues.append(ValidationIssue(code="mode_forbidden", message="Mode is not available to the group.", unit_id=row.unit_id))
        try:
            nodes = path_nodes(index, unit.origin_node, row.route_edge_ids)
        except ValueError:
            issues.append(ValidationIssue(code="broken_route", message="Route is disconnected or cites an unknown edge.", unit_id=row.unit_id))
            continue
        if not row.route_edge_ids and nodes != [unit.origin_node]:
            issues.append(ValidationIssue(code="broken_route", message="Empty route does not start at the origin.", unit_id=row.unit_id))
        shelter = next((item for item in request.scenario.shelters if item.id == row.shelter_id), None)
        if shelter is None:
            issues.append(ValidationIssue(code="unknown_shelter", message="Unknown shelter.", unit_id=row.unit_id))
            continue
        if nodes[-1] != shelter.node:
            issues.append(ValidationIssue(code="broken_route", message="Route does not end at the shelter node.", unit_id=row.unit_id))
        expected = route_travel_ticks(index, row.route_edge_ids, row.mode, request.scenario.tick_s)
        if row.arrival_tick != row.departure_tick + expected:
            issues.append(
                ValidationIssue(
                    code="time_mismatch",
                    message="Arrival tick does not match link travel times.",
                    unit_id=row.unit_id,
                )
            )
        if row.arrival_tick > request.scenario.horizon_s // request.scenario.tick_s:
            issues.append(ValidationIssue(code="beyond_horizon", message="Arrival is outside the horizon.", unit_id=row.unit_id))
        for edge_id in row.route_edge_ids:
            edge = index.edges[edge_id]
            if edge_id in request.snapshot.closed_edges or request.snapshot.capacity_factors.get(edge_id, 1.0) <= 0:
                issues.append(ValidationIssue(code="closed_edge", message=f"{edge_id} is closed in the snapshot.", unit_id=row.unit_id))
            if row.mode not in edge.modes:
                issues.append(ValidationIssue(code="mode_forbidden", message=f"{edge_id} does not allow {row.mode}.", unit_id=row.unit_id))
        if shelter.closed or shelter.id in request.snapshot.shelter_closed:
            issues.append(ValidationIssue(code="shelter_closed", message=f"{shelter.id} is closed in the snapshot.", unit_id=row.unit_id))
        if unit.assistance and shelter.accessible_capacity <= 0:
            issues.append(
                ValidationIssue(
                    code="accessible_shelter",
                    message=f"{shelter.id} has no accessible places.",
                    unit_id=row.unit_id,
                )
            )

    issues.extend(population_issues(plan, units, assigned))

    load = defaultdict(int)
    for slot in request.moving_load:
        load[(slot.edge_id, slot.tick)] += slot.count
    for row in plan.assignments:
        if row.count <= 0:
            continue
        cursor = row.departure_tick
        for edge_id in row.route_edge_ids:
            edge = index.edges.get(edge_id)
            if edge is None:
                continue
            load[(edge_id, cursor)] += row.count
            cursor += travel_ticks(edge, row.mode, request.scenario.tick_s)
    for (edge_id, _tick), people in load.items():
        edge = index.edges.get(edge_id)
        if edge is None:
            issues.append(ValidationIssue(code="unknown_edge", message=f"Load cites unknown edge {edge_id}."))
            continue
        per_min = request.scenario.edge_capacity_per_min.get(edge_id, edge.capacity_per_min)
        factor = request.snapshot.capacity_factors.get(edge_id, 1.0)
        cap = max(0, int(math.floor(per_min * (request.scenario.tick_s / 60.0) * factor + 1e-9)))
        if people > cap:
            issues.append(
                ValidationIssue(
                    code="road_over",
                    message=f"{edge_id} entry load {people} exceeds capacity {cap}.",
                )
            )

    shelter_load = defaultdict(int)
    access_load = defaultdict(int)
    for row in plan.assignments:
        shelter_load[row.shelter_id] += row.count
        unit = units.get(row.unit_id)
        if unit and unit.assistance:
            access_load[row.shelter_id] += row.count
    for hold in request.shelter_holds:
        shelter_load[hold.shelter_id] += hold.total
        access_load[hold.shelter_id] += hold.accessible
    assisted_assigned = 0
    for shelter in request.scenario.shelters:
        factor = request.snapshot.shelter_capacity_factor.get(shelter.id, 1.0)
        total, access = _scaled(shelter, factor)
        if shelter.occupancy + shelter_load[shelter.id] > total:
            issues.append(
                ValidationIssue(
                    code="shelter_over",
                    message=f"{shelter.id} admissions exceed remaining capacity.",
                )
            )
        if shelter.accessible_occupancy + access_load[shelter.id] > access:
            issues.append(
                ValidationIssue(
                    code="accessible_over",
                    message=f"{shelter.id} accessible admissions exceed remaining accessible places.",
                )
            )
    for row in plan.assignments:
        unit = units.get(row.unit_id)
        if unit and unit.assistance:
            assisted_assigned += row.count
    seats_left = max(0, request.scenario.resources.accessible_seats - request.seats_used)
    if assisted_assigned > seats_left:
        issues.append(
            ValidationIssue(
                code="seat_over",
                message=f"Assisted assignments {assisted_assigned} exceed remaining accessible seats {seats_left}.",
            )
        )

    checked = sum(unit.count for unit in request.units)
    return ValidationReport(valid=not issues, issues=issues, checked_population=checked)
