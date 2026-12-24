"""B1 and B2. Each group takes a shortest reported-feasible route. Roads are not jointly scheduled."""

from __future__ import annotations

import time
import uuid

from app.domain.models import (
    Assignment,
    Explanation,
    ObjectiveReport,
    Plan,
    PlannerConfig,
    Shelter,
    TransportMode,
)
from app.domain.traversal import NetworkIndex, failure_domains, route_travel_ticks, unit_route_blocked
from app.planners.ahea.assignment import _scaled, assignments_from_retained
from app.planners.ahea.candidate_paths import k_shortest
from app.planners.ahea.risk_model import edge_penalty_minutes
from app.planners.interface import PlanRequest, ShelterHold


def plan_independent(request: PlanRequest, config: PlannerConfig) -> Plan:
    started = time.perf_counter()
    index = NetworkIndex(request.network)
    shelters = {shelter.id: shelter for shelter in request.scenario.shelters}
    if config.use_targeted_repair and any(unit.previous_route for unit in request.units):
        affected = [unit for unit in request.units if unit_route_blocked(unit, request.snapshot)]
        retained_units = [unit for unit in request.units if unit not in affected]
        mode = "targeted" if affected else "retained"
    else:
        affected = list(request.units)
        retained_units = []
        mode = "initial" if not any(unit.previous_route for unit in request.units) else "independent"

    holds = {
        hold.shelter_id: ShelterHold(shelter_id=hold.shelter_id, total=hold.total, accessible=hold.accessible)
        for hold in request.shelter_holds
    }
    for unit in retained_units:
        if not unit.previous_shelter:
            continue
        hold = holds.get(unit.previous_shelter)
        access = unit.count if unit.assistance else 0
        if hold is None:
            holds[unit.previous_shelter] = ShelterHold(
                shelter_id=unit.previous_shelter, total=unit.count, accessible=access
            )
        else:
            holds[unit.previous_shelter] = ShelterHold(
                shelter_id=unit.previous_shelter,
                total=hold.total + unit.count,
                accessible=hold.accessible + access,
            )

    room_total, room_access = _rooms(shelters, request, holds)
    seats = max(0, request.scenario.resources.accessible_seats - request.seats_used)
    assignments: list[Assignment] = assignments_from_retained(
        retained_units, request.scenario, index, request.snapshot.tick
    )
    unserved = {unit.id: 0 for unit in retained_units}
    explanations: list[Explanation] = []
    order = sorted(affected, key=lambda unit: (not unit.assistance, unit.id))
    for unit in order:
        left = unit.count
        options = _options(index, request, config, unit, shelters, room_total, room_access)
        if not options:
            unserved[unit.id] = left
            explanations.append(
                Explanation(
                    code="no_feasible_route",
                    en=f"{unit.label}: no reported-feasible shelter route. {left} people stay unresolved.",
                    params={"unit": unit.id, "count": left},
                )
            )
            continue
        for option in options:
            if left <= 0:
                break
            room = room_total.get(option["shelter"].id, 0)
            if unit.assistance and config.enforce_accessibility:
                room = min(room, room_access.get(option["shelter"].id, 0), seats)
            take = min(left, room)
            if take <= 0:
                continue
            departure = max(unit.earliest_tick, request.snapshot.tick)
            ticks = option["ticks"]
            if departure + ticks > request.scenario.horizon_s // request.scenario.tick_s:
                continue
            assignments.append(
                Assignment(
                    unit_id=unit.id,
                    group_id=unit.group_id,
                    count=take,
                    origin_node=unit.origin_node,
                    route_edge_ids=list(option["path"]),
                    shelter_id=option["shelter"].id,
                    mode=option["mode"],
                    departure_tick=departure,
                    arrival_tick=departure + ticks,
                    failure_domains=option["domains"],
                    route_role="primary",
                    cost_min=round(option["cost"], 3),
                )
            )
            room_total[option["shelter"].id] -= take
            if unit.assistance and config.enforce_accessibility:
                room_access[option["shelter"].id] -= take
                seats -= take
            left -= take
        unserved[unit.id] = left
        if left == unit.count:
            explanations.append(
                Explanation(
                    code="no_feasible_route",
                    en=f"{unit.label}: shelters that can be reached have no remaining places.",
                    params={"unit": unit.id, "count": left},
                )
            )
        elif tuple(unit.previous_route) and any(
            row.route_edge_ids != unit.previous_route for row in assignments if row.unit_id == unit.id
        ):
            explanations.append(
                Explanation(
                    code="rerouted",
                    en=f"{unit.label}: independently rerouted from the latest reported snapshot.",
                    params={"unit": unit.id},
                )
            )
        else:
            explanations.append(
                Explanation(
                    code="assigned",
                    en=f"{unit.label}: shortest reported route, without a joint road schedule.",
                    params={"unit": unit.id},
                )
            )
    for flag in request.snapshot.review_flags:
        explanations.append(Explanation(code="observation_flag", en=flag))
    assisted_ids = {unit.id for unit in request.units if unit.assistance}
    objectives = ObjectiveReport(
        unserved_people=sum(unserved.values()),
        assisted_unserved_people=sum(count for unit_id, count in unserved.items() if unit_id in assisted_ids),
        exposure_person_min=0,
        travel_person_min=round(sum(row.count * row.cost_min for row in assignments), 3),
        churn_people=0,
        mean_reserve_jaccard=None,
    )
    return Plan(
        id=f"plan-{uuid.uuid4().hex[:12]}",
        scenario_id=request.scenario.id,
        snapshot_time_s=request.snapshot.time_s,
        planner=config.name,
        version=1,
        assignments=assignments,
        unserved=unserved,
        objectives=objectives,
        solver_status="INDEPENDENT",
        solver_note="Per-group shortest feasible route with shelter admission checks. Road capacity is not jointly planned.",
        explanations=explanations,
        assumptions=[
            "This is a simulated plan. It is not an instruction for a real evacuation.",
            "Independent routing can schedule more people into a link than it can accept in one tick.",
            "The simulator queues those people. The validator reports the overload and does not call the plan validated.",
            "The planner saw only incidents whose report time had arrived.",
        ],
        units_in_solver=[unit.id for unit in affected],
        repair_mode="independent" if mode == "independent" else mode,  # type: ignore[arg-type]
        weights=request.scenario.weights,
        wall_time_ms=round((time.perf_counter() - started) * 1000, 3),
    )


def _rooms(shelters, request, holds):
    total, access = {}, {}
    for shelter in shelters.values():
        cap, acc = _scaled(shelter, request.snapshot)
        held = holds.get(shelter.id)
        held_total = held.total if held else 0
        held_access = held.accessible if held else 0
        total[shelter.id] = max(0, cap - shelter.occupancy - held_total)
        access[shelter.id] = max(0, acc - shelter.accessible_occupancy - held_access)
    return total, access


def _options(index, request, config, unit, shelters, room_total, room_access):
    found = []
    horizon = request.scenario.horizon_s // request.scenario.tick_s
    for mode in unit.modes:
        for shelter in shelters.values():
            if shelter.closed or shelter.id in request.snapshot.shelter_closed:
                continue
            if TransportMode(mode) not in shelter.modes:
                continue
            if unit.assistance and config.enforce_accessibility and room_access.get(shelter.id, 0) <= 0:
                continue
            if room_total.get(shelter.id, 0) <= 0 and config.enforce_accessibility:
                continue

            excluded = set(request.scenario.excluded_edge_ids)

            def cost_of(edge, mode=mode, excluded=excluded):
                return edge_penalty_minutes(
                    edge,
                    mode,
                    request.snapshot,
                    request.scenario.weights,
                    use_uncertainty=config.use_uncertainty,
                    excluded=excluded,
                )

            paths = k_shortest(index, unit.origin_node, shelter.node, 1, cost_of)
            if not paths:
                continue
            path = paths[0]
            ticks = route_travel_ticks(index, list(path), mode, request.scenario.tick_s)
            if max(unit.earliest_tick, request.snapshot.tick) + ticks > horizon:
                continue
            cost = 0.0
            for edge_id in path:
                step = cost_of(index.edge(edge_id))
                if step is None:
                    cost = None
                    break
                cost += step
            if cost is None:
                continue
            found.append(
                {
                    "path": path,
                    "mode": TransportMode(mode),
                    "shelter": shelter,
                    "domains": failure_domains(index, list(path)),
                    "ticks": ticks,
                    "cost": cost,
                }
            )
    found.sort(key=lambda item: (item["cost"], item["ticks"], item["shelter"].id))
    return found
