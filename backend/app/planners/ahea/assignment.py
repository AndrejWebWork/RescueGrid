"""Capacity-constrained assignment.

People are nonnegative integers. Unserved demand is an explicit variable, so a
feasible solution always exists: serve nobody. Hard closures are excluded before
an option is created.
"""

from __future__ import annotations

import math
from collections import defaultdict
from dataclasses import dataclass

from app.domain.models import (
    Assignment,
    Network,
    PlannerConfig,
    ReplannableUnit,
    Scenario,
    Shelter,
    Snapshot,
    TransportMode,
    Weights,
)
from app.domain.traversal import NetworkIndex, failure_domains, route_travel_ticks, travel_seconds
from app.planners.ahea.candidate_paths import k_shortest
from app.planners.ahea.reserves import label_routes
from app.planners.ahea.risk_model import edge_penalty_minutes
from app.planners.interface import LoadSlot, PlanRequest, ShelterHold


@dataclass
class Option:
    unit_id: str
    route: tuple[str, ...]
    shelter_id: str
    mode: TransportMode
    departure: int
    arrival: int
    domains: tuple[str, ...]
    role: str
    cost_min: float
    travel_min: float
    exposure_min: float
    entries: tuple[tuple[str, int], ...]
    churn: bool
    domain_overlap: int = 0


@dataclass
class SolveResult:
    assignments: list[Assignment]
    unserved: dict[str, int]
    status: str
    note: str
    units_in_solver: list[str]
    reserve_jaccard: dict[str, float]
    option_counts: dict[str, int]
    alternatives: list | None = None


def _scaled(shelter: Shelter, snapshot: Snapshot) -> tuple[int, int]:
    factor = snapshot.shelter_capacity_factor.get(shelter.id, 1.0)
    total = int(math.floor(shelter.total_capacity * factor))
    access = min(total, int(math.floor(shelter.accessible_capacity * factor)))
    return total, access


def _holds(holds: list[ShelterHold]) -> dict[str, ShelterHold]:
    merged: dict[str, ShelterHold] = {}
    for hold in holds:
        current = merged.get(hold.shelter_id)
        if current is None:
            merged[hold.shelter_id] = hold
        else:
            merged[hold.shelter_id] = ShelterHold(
                shelter_id=hold.shelter_id,
                total=current.total + hold.total,
                accessible=current.accessible + hold.accessible,
            )
    return merged


def enumerate_options(
    index: NetworkIndex,
    scenario: Scenario,
    snapshot: Snapshot,
    units: list[ReplannableUnit],
    config: PlannerConfig,
    shelters: dict[str, Shelter],
    hold_map: dict[str, ShelterHold],
) -> tuple[dict[str, list[Option]], dict[str, float]]:
    weights = scenario.weights
    k = weights.candidate_k if config.candidate_k is None else config.candidate_k
    excluded = set(scenario.excluded_edge_ids)
    horizon = scenario.horizon_s // scenario.tick_s
    by_unit: dict[str, list[Option]] = {}
    jaccard_offered: dict[str, float] = {}
    for unit in units:
        options: list[Option] = []
        offered_domains: list[list[str]] = []
        for mode in unit.modes:
            for shelter in shelters.values():
                if not _shelter_allows(shelter, unit, snapshot, config):
                    continue
                total, access = _scaled(shelter, snapshot)
                held = hold_map.get(shelter.id, ShelterHold(shelter_id=shelter.id, total=0, accessible=0))
                if total - shelter.occupancy - held.total <= 0:
                    continue
                if unit.assistance and config.enforce_accessibility:
                    if access - shelter.accessible_occupancy - held.accessible <= 0:
                        continue

                def cost_of(edge, mode=mode):
                    return edge_penalty_minutes(
                        edge,
                        mode,
                        snapshot,
                        weights,
                        use_uncertainty=config.use_uncertainty,
                        excluded=excluded,
                    )

                paths = k_shortest(index, unit.origin_node, shelter.node, k, cost_of)
                raw = []
                for path in paths:
                    if path is None:
                        continue
                    if unit.origin_node != shelter.node and len(path) == 0:
                        continue
                    domains = failure_domains(index, list(path))
                    cost = 0.0
                    travel = 0.0
                    exposure = 0.0
                    blocked = False
                    for edge_id in path:
                        edge = index.edge(edge_id)
                        step = cost_of(edge)
                        if step is None:
                            blocked = True
                            break
                        minutes = travel_seconds(edge, mode) / 60.0
                        travel += minutes
                        exposure += minutes * snapshot.exposure.get(edge_id, edge.base_exposure)
                        cost += step
                    if blocked:
                        continue
                    ticks = route_travel_ticks(index, list(path), mode, scenario.tick_s)
                    raw.append(
                        {
                            "path": path,
                            "mode": TransportMode(mode),
                            "shelter": shelter,
                            "domains": domains,
                            "cost": cost,
                            "travel": travel,
                            "exposure": exposure,
                            "ticks": ticks,
                        }
                    )
                raw.sort(key=lambda item: (item["cost"], item["ticks"], item["path"]))
                trimmed = raw[:k]
                packed = [
                    {"path": item["path"], "domains": item["domains"], "payload": item}
                    for item in trimmed
                ]
                if config.use_reserve_diversity:
                    labeled = label_routes(packed)
                else:
                    labeled = [
                        {**row, "role": "primary" if i == 0 else "alternate"}
                        for i, row in enumerate(packed)
                    ]
                if labeled:
                    primary = labeled[0]["domains"]
                    reserve = next((row for row in labeled if row["role"] == "reserve"), None)
                    if reserve is not None:
                        from app.domain.traversal import jaccard

                        jaccard_offered[f"{unit.id}:{shelter.id}"] = jaccard(primary, reserve["domains"])
                primary_domains = labeled[0]["domains"] if labeled else []
                for row in labeled:
                    item = row["payload"]
                    overlap = 0
                    if config.use_reserve_diversity and row["role"] != "primary":
                        from app.domain.traversal import jaccard

                        overlap = int(round(jaccard(primary_domains, row["domains"]) * 100))
                    _add_departures(
                        options,
                        unit,
                        item,
                        row["role"],
                        snapshot.tick,
                        horizon,
                        scenario,
                        index,
                        overlap,
                    )
                    offered_domains.append(item["domains"])
        by_unit[unit.id] = options
    return by_unit, jaccard_offered


def _add_departures(options, unit, item, role, now_tick, horizon, scenario, index, overlap=0):
    earliest = max(unit.earliest_tick, now_tick)
    ticks = item["ticks"]
    departures: list[int] = []
    departure = earliest
    while departure + ticks <= horizon and len(departures) < 8:
        departures.append(departure)
        departure += 2
    if not departures and earliest + ticks <= horizon:
        departures.append(earliest)
    previous = tuple(unit.previous_route)
    for departure in departures:
        arrival = departure + ticks
        arrival_s = arrival * scenario.tick_s
        depart_s = departure * scenario.tick_s
        shelter: Shelter = item["shelter"]
        if depart_s < shelter.open_from_s:
            continue
        if shelter.open_until_s is not None and arrival_s > shelter.open_until_s:
            continue
        entries = []
        cursor = departure
        for edge_id in item["path"]:
            entries.append((edge_id, cursor))
            from app.domain.traversal import travel_ticks

            cursor += travel_ticks(index.edge(edge_id), item["mode"], scenario.tick_s)
        signature = (item["path"], shelter.id)
        churn = bool(previous) and signature != (previous, unit.previous_shelter)
        options.append(
            Option(
                unit_id=unit.id,
                route=tuple(item["path"]),
                shelter_id=shelter.id,
                mode=item["mode"],
                departure=departure,
                arrival=arrival,
                domains=tuple(item["domains"]),
                role=role if departure == departures[0] else "alternate",
                cost_min=item["cost"],
                travel_min=item["travel"],
                exposure_min=item["exposure"],
                entries=tuple(entries),
                churn=churn,
                domain_overlap=overlap,
            )
        )


def _shelter_allows(shelter: Shelter, unit: ReplannableUnit, snapshot: Snapshot, config: PlannerConfig) -> bool:
    if shelter.closed or shelter.id in snapshot.shelter_closed:
        return False
    if not set(unit.modes) & set(shelter.modes):
        return False
    if unit.assistance and config.enforce_accessibility and shelter.accessible_capacity <= 0:
        return False
    return True


def edge_capacities(
    index: NetworkIndex,
    scenario: Scenario,
    snapshot: Snapshot,
    options: list[Option],
    moving: list[LoadSlot],
) -> dict[tuple[str, int], int]:
    needed = {entry for option in options for entry in option.entries}
    for slot in moving:
        needed.add((slot.edge_id, slot.tick))
    caps: dict[tuple[str, int], int] = {}
    for edge_id, tick in needed:
        edge = index.edges.get(edge_id)
        if edge is None:
            caps[(edge_id, tick)] = 0
            continue
        per_min = scenario.edge_capacity_per_min.get(edge_id, edge.capacity_per_min)
        factor = snapshot.capacity_factors.get(edge_id, 1.0)
        per_tick = per_min * (scenario.tick_s / 60.0) * factor
        caps[(edge_id, tick)] = max(0, int(math.floor(per_tick + 1e-9)))
    return caps


def solve_assignment(
    request: PlanRequest,
    config: PlannerConfig,
    units: list[ReplannableUnit],
    *,
    extra_holds: list[ShelterHold] | None = None,
    extra_load: list[LoadSlot] | None = None,
) -> SolveResult:
    index = NetworkIndex(request.network)
    shelters = {shelter.id: shelter for shelter in request.scenario.shelters}
    holds = _holds(list(request.shelter_holds) + list(extra_holds or []))
    moving = list(request.moving_load) + list(extra_load or [])
    options_by_unit, jaccard_offered = enumerate_options(
        index, request.scenario, request.snapshot, units, config, shelters, holds
    )
    flat = [option for options in options_by_unit.values() for option in options]
    status, chosen, note = _solve_cpsat(
        request, config, units, flat, options_by_unit, shelters, holds, moving, index
    )
    assignments: list[Assignment] = []
    unserved = {unit.id: unit.count for unit in units}
    for option, count in chosen:
        if count <= 0:
            continue
        unserved[option.unit_id] -= count
        assignments.append(
            Assignment(
                unit_id=option.unit_id,
                group_id=next(unit.group_id for unit in units if unit.id == option.unit_id),
                count=count,
                origin_node=next(unit.origin_node for unit in units if unit.id == option.unit_id),
                route_edge_ids=list(option.route),
                shelter_id=option.shelter_id,
                mode=option.mode,
                departure_tick=option.departure,
                arrival_tick=option.arrival,
                failure_domains=list(option.domains),
                route_role=option.role if option.role in {"primary", "reserve", "alternate"} else "alternate",
                cost_min=round(option.cost_min, 3),
            )
        )
    for unit_id, count in list(unserved.items()):
        if count < 0:
            note += " Negative unserved corrected to zero."
            unserved[unit_id] = 0
    chosen_keys = {
        (option.unit_id, option.route, option.shelter_id)
        for option, count in chosen
        if count > 0
    }
    alternatives = []
    seen_alt: set[tuple] = set()
    for option in flat:
        if option.role != "reserve":
            continue
        key = (option.unit_id, option.route, option.shelter_id)
        if key in chosen_keys or key in seen_alt:
            continue
        seen_alt.add(key)
        alternatives.append(option)
    return SolveResult(
        assignments=assignments,
        unserved=unserved,
        status=status,
        note=note,
        units_in_solver=[unit.id for unit in units],
        reserve_jaccard=jaccard_offered,
        option_counts={unit_id: len(options) for unit_id, options in options_by_unit.items()},
        alternatives=alternatives,
    )


def _solve_cpsat(request, config, units, flat, options_by_unit, shelters, holds, moving, index):
    if all(unit.count == 0 for unit in units):
        return "OPTIMAL", [], "No replannable people."
    try:
        from ortools.sat.python import cp_model
    except ImportError:
        return _solve_greedy(config, units, options_by_unit, shelters, holds, moving, request)

    model = cp_model.CpModel()
    variables = []
    for i, option in enumerate(flat):
        variables.append(model.NewIntVar(0, _unit_count(units, option.unit_id), f"x{i}"))
    unserved = {
        unit.id: model.NewIntVar(0, unit.count, f"u_{unit.id}")
        for unit in units
    }
    for unit in units:
        terms = [variables[i] for i, option in enumerate(flat) if option.unit_id == unit.id]
        model.Add(sum(terms) + unserved[unit.id] == unit.count)

    caps = edge_capacities(index, request.scenario, request.snapshot, flat, moving)
    fixed: dict[tuple[str, int], int] = defaultdict(int)
    for slot in moving:
        fixed[(slot.edge_id, slot.tick)] += slot.count
    for key, cap in caps.items():
        terms = [variables[i] for i, option in enumerate(flat) if key in option.entries]
        room = cap - fixed[key]
        if terms:
            model.Add(sum(terms) <= max(0, room))

    for shelter in shelters.values():
        total, access = _scaled(shelter, request.snapshot)
        held = holds.get(shelter.id, ShelterHold(shelter_id=shelter.id, total=0, accessible=0))
        total_room = max(0, total - shelter.occupancy - held.total)
        access_room = max(0, access - shelter.accessible_occupancy - held.accessible)
        terms = [variables[i] for i, option in enumerate(flat) if option.shelter_id == shelter.id]
        if terms:
            model.Add(sum(terms) <= total_room)
        assisted_terms = [
            variables[i]
            for i, option in enumerate(flat)
            if option.shelter_id == shelter.id and _assisted(units, option.unit_id)
        ]
        if assisted_terms and config.enforce_accessibility:
            model.Add(sum(assisted_terms) <= access_room)

    if config.enforce_accessibility:
        seats = max(0, request.scenario.resources.accessible_seats - request.seats_used)
        assisted_terms = [
            variables[i] for i, option in enumerate(flat) if _assisted(units, option.unit_id)
        ]
        if assisted_terms:
            model.Add(sum(assisted_terms) <= seats)

    solver = cp_model.CpSolver()
    solver.parameters.num_search_workers = 1
    solver.parameters.random_seed = request.scenario.seed
    budget = max(0.05, request.budget_s / 4.0)
    solver.parameters.max_time_in_seconds = budget

    people = sum(unit.count for unit in units)
    total_expr = model.NewIntVar(0, people, "total_unserved")
    model.Add(total_expr == sum(unserved.values()))
    model.Minimize(total_expr)
    status = solver.Solve(model)
    status_name = solver.StatusName(status)
    if status_name not in {"OPTIMAL", "FEASIBLE"}:
        return status_name, [], "No incumbent. The safe fallback is to assign nobody new."

    best_unserved = int(solver.Value(total_expr))
    model.Add(total_expr <= best_unserved)
    assisted_expr = sum(var for unit_id, var in unserved.items() if _assisted(units, unit_id))
    # Sum of an empty set is 0.
    assisted_value = 0
    if any(_assisted(units, unit.id) for unit in units):
        model.Minimize(assisted_expr)
        status = solver.Solve(model)
        status_name = solver.StatusName(status)
        if status_name in {"OPTIMAL", "FEASIBLE"}:
            assisted_value = int(solver.Value(assisted_expr))
            model.Add(assisted_expr <= assisted_value)
        if config.use_uncertainty:
            _pin_worst_assisted(model, solver, variables, flat, units, index, request.snapshot, assisted_value, budget)

    cost_expr = sum(
        variables[i] * (int(round(option.cost_min * 1000)) + option.departure)
        for i, option in enumerate(flat)
    )
    model.Minimize(cost_expr)
    status = solver.Solve(model)
    status_name = solver.StatusName(status)
    if status_name in {"OPTIMAL", "FEASIBLE"} and flat:
        model.Add(cost_expr <= int(solver.Value(cost_expr)))
    churn_expr = sum(variables[i] for i, option in enumerate(flat) if option.churn)
    overlap_expr = sum(variables[i] * option.domain_overlap for i, option in enumerate(flat))
    if config.use_reserve_diversity:
        model.Minimize(churn_expr * 1000 + overlap_expr)
    else:
        model.Minimize(churn_expr)
    status = solver.Solve(model)
    status_name = solver.StatusName(status)
    if status_name not in {"OPTIMAL", "FEASIBLE"}:
        return status_name, [], "Search failed before a feasible incumbent was confirmed."
    chosen = [(flat[i], int(solver.Value(variables[i]))) for i in range(len(flat))]
    gap = _relative_gap(solver)
    note = (
        f"CP-SAT {status_name}. Stages: unserved, assisted unserved, "
        "worst-case assisted disruption, augmented minutes, churn and reserve overlap. "
        f"Last-stage gap {gap:.4f}."
    )
    if status_name != "OPTIMAL":
        note += " Time limit reached; incumbent is feasible, not proven optimal."
    return status_name, chosen, note


def _pin_worst_assisted(model, solver, variables, flat, units, index, snapshot, assisted_unserved, budget):
    """Minimize assisted people whose route fails in a high-uncertainty failure domain.

    At most four domains are modeled. The constraint does not raise total unserved
    or assisted unserved, which are already pinned.
    """
    from ortools.sat.python import cp_model

    domains: dict[str, set[str]] = {}
    for edge_id, value in snapshot.uncertainty.items():
        if value < 0.5 or edge_id not in index.edges:
            continue
        domains.setdefault(index.edge(edge_id).failure_domain, set()).add(edge_id)
    ranked = sorted(domains.items(), key=lambda item: -max(snapshot.uncertainty[e] for e in item[1]))[:4]
    if not ranked:
        return
    people = sum(unit.count for unit in units if unit.assistance)
    worst = model.NewIntVar(0, people, "worst_assisted")
    for offset, (_domain, edges) in enumerate(ranked):
        broken = [
            variables[i]
            for i, option in enumerate(flat)
            if _assisted(units, option.unit_id) and any(edge_id in edges for edge_id in option.route)
        ]
        if broken:
            model.Add(worst >= assisted_unserved + sum(broken))
        else:
            model.Add(worst >= assisted_unserved)
        _ = offset
    model.Minimize(worst)
    solver.parameters.max_time_in_seconds = budget
    status = solver.Solve(model)
    if solver.StatusName(status) in {"OPTIMAL", "FEASIBLE"}:
        model.Add(worst <= int(solver.Value(worst)))


def _relative_gap(solver) -> float:
    objective = solver.ObjectiveValue()
    bound = solver.BestObjectiveBound()
    return abs(objective - bound) / max(1.0, abs(objective))


def _solve_greedy(config, units, options_by_unit, shelters, holds, moving, request):
    residual_edge: dict[tuple[str, int], int] = {}
    index = NetworkIndex(request.network)
    flat = [option for options in options_by_unit.values() for option in options]
    caps = edge_capacities(index, request.scenario, request.snapshot, flat, moving)
    for key, cap in caps.items():
        residual_edge[key] = cap
    for slot in moving:
        residual_edge[(slot.edge_id, slot.tick)] = max(
            0, residual_edge.get((slot.edge_id, slot.tick), 0) - slot.count
        )
    room_total = {}
    room_access = {}
    for shelter in shelters.values():
        total, access = _scaled(shelter, request.snapshot)
        held = holds.get(shelter.id, ShelterHold(shelter_id=shelter.id, total=0, accessible=0))
        room_total[shelter.id] = max(0, total - shelter.occupancy - held.total)
        room_access[shelter.id] = max(0, access - shelter.accessible_occupancy - held.accessible)
    seats = max(0, request.scenario.resources.accessible_seats - request.seats_used)
    chosen = []
    order = sorted(units, key=lambda unit: (not unit.assistance, unit.id))
    for unit in order:
        left = unit.count
        for option in sorted(options_by_unit.get(unit.id, []), key=lambda item: item.cost_min):
            if left <= 0:
                break
            room = room_total.get(option.shelter_id, 0)
            if unit.assistance and config.enforce_accessibility:
                room = min(room, room_access.get(option.shelter_id, 0), seats)
            edge_room = min((residual_edge.get(entry, 0) for entry in option.entries), default=room)
            take = min(left, room, edge_room)
            if take <= 0:
                continue
            chosen.append((option, take))
            left -= take
            room_total[option.shelter_id] -= take
            if unit.assistance and config.enforce_accessibility:
                room_access[option.shelter_id] -= take
                seats -= take
            for entry in option.entries:
                residual_edge[entry] = residual_edge.get(entry, 0) - take
    return "HEURISTIC", chosen, "OR-Tools is unavailable. Deterministic greedy fallback, not a global optimum."


def _unit_count(units: list[ReplannableUnit], unit_id: str) -> int:
    return next(unit.count for unit in units if unit.id == unit_id)


def _assisted(units: list[ReplannableUnit], unit_id: str) -> bool:
    return next(unit.assistance for unit in units if unit.id == unit_id)


def retained_load(
    index: NetworkIndex,
    scenario: Scenario,
    units: list[ReplannableUnit],
    now_tick: int,
) -> tuple[list[LoadSlot], list[ShelterHold]]:
    """Treat a still-valid route as fixed so a targeted repair does not move it."""
    loads: list[LoadSlot] = []
    by_shelter: dict[str, ShelterHold] = {}
    horizon = scenario.horizon_s // scenario.tick_s
    for unit in units:
        if not unit.previous_route or not unit.previous_shelter:
            continue
        mode = unit.modes[0]
        departure = max(unit.earliest_tick, now_tick)
        cursor = departure
        for edge_id in unit.previous_route:
            loads.append(LoadSlot(edge_id=edge_id, tick=cursor, count=unit.count))
            from app.domain.traversal import travel_ticks

            cursor += travel_ticks(index.edge(edge_id), mode, scenario.tick_s)
        if cursor > horizon:
            continue
        hold = by_shelter.get(unit.previous_shelter)
        access = unit.count if unit.assistance else 0
        if hold is None:
            by_shelter[unit.previous_shelter] = ShelterHold(
                shelter_id=unit.previous_shelter, total=unit.count, accessible=access
            )
        else:
            by_shelter[unit.previous_shelter] = ShelterHold(
                shelter_id=unit.previous_shelter,
                total=hold.total + unit.count,
                accessible=hold.accessible + access,
            )
    return loads, list(by_shelter.values())


def assignments_from_retained(
    units: list[ReplannableUnit],
    scenario: Scenario,
    index: NetworkIndex,
    now_tick: int,
) -> list[Assignment]:
    rows: list[Assignment] = []
    for unit in units:
        if not unit.previous_route or not unit.previous_shelter:
            continue
        mode = unit.modes[0]
        departure = max(unit.earliest_tick, now_tick)
        ticks = route_travel_ticks(index, unit.previous_route, mode, scenario.tick_s)
        rows.append(
            Assignment(
                unit_id=unit.id,
                group_id=unit.group_id,
                count=unit.count,
                origin_node=unit.origin_node,
                route_edge_ids=list(unit.previous_route),
                shelter_id=unit.previous_shelter,
                mode=mode,
                departure_tick=departure,
                arrival_tick=departure + ticks,
                failure_domains=failure_domains(index, unit.previous_route),
                route_role="primary",
                cost_min=0,
            )
        )
    return rows
