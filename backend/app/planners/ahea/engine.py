"""AHEA and the joint baselines B3 and B4. The difference is the config flags."""

from __future__ import annotations

import time
import uuid

from app.domain.models import (
    Explanation,
    ObjectiveReport,
    Plan,
    PlannerConfig,
)
from app.domain.traversal import jaccard
from app.planners.ahea.repair import repair
from app.planners.interface import PlanRequest


def plan_joint(request: PlanRequest, config: PlannerConfig) -> Plan:
    started = time.perf_counter()
    result, retained, mode = repair(request, config)
    assignments = list(result.assignments) + list(retained)
    unserved = dict(result.unserved)
    for unit in request.units:
        unserved.setdefault(unit.id, 0)
    objectives = _objectives(request, assignments, unserved, result.reserve_jaccard)
    explanations = _explain(request, assignments, unserved, mode, objectives, result.alternatives or [])
    assumptions = _assumptions(request, config)
    elapsed = (time.perf_counter() - started) * 1000
    return Plan(
        id=f"plan-{uuid.uuid4().hex[:12]}",
        scenario_id=request.scenario.id,
        snapshot_time_s=request.snapshot.time_s,
        planner=config.name,
        version=1,
        assignments=assignments,
        unserved=unserved,
        objectives=objectives,
        solver_status=result.status,
        solver_note=result.note,
        explanations=explanations,
        assumptions=assumptions,
        validation=None,
        units_in_solver=result.units_in_solver,
        repair_mode=mode,  # type: ignore[arg-type]
        weights=request.scenario.weights,
        wall_time_ms=round(elapsed, 3),
    )


def _objectives(request, assignments, unserved, offered: dict[str, float]) -> ObjectiveReport:
    assisted = {unit.id for unit in request.units if unit.assistance}
    exposure = 0.0
    travel = 0.0
    churn = 0
    previous = {unit.id: (tuple(unit.previous_route), unit.previous_shelter) for unit in request.units}
    for row in assignments:
        travel += row.count * row.cost_min
        # Separate raw exposure is carried inside cost. Recompute from the route via cost split
        # is not available here, so exposure_person_min uses the scenario edge priors below.
        exposure += _exposure(request, row)
        signature = (tuple(row.route_edge_ids), row.shelter_id)
        if previous[row.unit_id][0] and signature != previous[row.unit_id]:
            churn += row.count
    return ObjectiveReport(
        unserved_people=sum(unserved.get(unit.id, 0) for unit in request.units),
        assisted_unserved_people=sum(unserved.get(unit.id, 0) for unit in request.units if unit.id in assisted),
        exposure_person_min=round(exposure, 3),
        travel_person_min=round(travel, 3),
        churn_people=churn,
        mean_reserve_jaccard=(
            round(sum(offered.values()) / len(offered), 3) if offered else None
        ),
    )


def _exposure(request, row) -> float:
    edges = {edge.id: edge for edge in request.network.edges}
    total = 0.0
    for edge_id in row.route_edge_ids:
        edge = edges[edge_id]
        minutes = edge.length_m / 600.0
        if row.mode.value == "walk":
            minutes = edge.length_m / 75.0
        weight = request.snapshot.exposure.get(edge_id, edge.base_exposure)
        total += row.count * minutes * weight
    return total


def _explain(request, assignments, unserved, mode: str, objectives: ObjectiveReport, alternatives) -> list[Explanation]:
    notes: list[Explanation] = []
    by_unit: dict[str, list] = {}
    for row in assignments:
        by_unit.setdefault(row.unit_id, []).append(row)
    for unit in request.units:
        rows = by_unit.get(unit.id, [])
        if unserved.get(unit.id, 0) and not rows:
            notes.append(
                Explanation(
                    code="no_feasible_route",
                    en=(
                        f"{unit.label}: no route is feasible under the information available "
                        f"at t={request.snapshot.time_s}s. {unserved[unit.id]} people stay unresolved."
                    ),
                    params={"unit": unit.id, "count": unserved[unit.id]},
                )
            )
            continue
        for row in rows:
            changed = tuple(row.route_edge_ids) != tuple(unit.previous_route)
            if row.route_role == "reserve":
                code = "reserve_selected"
                text = (
                    f"{unit.label}: assigned to the reserve toward {row.shelter_id} "
                    f"({', '.join(row.failure_domains) or 'no shared domain'})."
                )
            elif unit.previous_route and changed:
                code = "rerouted"
                text = (
                    f"{unit.label}: route changed after the reported snapshot at "
                    f"t={request.snapshot.time_s}s. Repair mode: {mode}."
                )
            elif mode == "retained":
                code = "retained"
                text = f"{unit.label}: previous route still matches the reported snapshot and was kept."
            else:
                code = "assigned"
                text = (
                    f"{unit.label}: {row.count} people via {row.shelter_id}, "
                    f"depart tick {row.departure_tick}, arrive tick {row.arrival_tick}."
                )
            notes.append(Explanation(code=code, en=text, params={"unit": unit.id, "shelter": row.shelter_id}))
        if unserved.get(unit.id, 0):
            notes.append(
                Explanation(
                    code="partial_unserved",
                    en=f"{unit.label}: {unserved[unit.id]} people have no feasible slot inside the horizon.",
                    params={"unit": unit.id, "count": unserved[unit.id]},
                )
            )
        for row in rows:
            notes.extend(_route_notes(request, unit, row))
    notes.extend(_shared_and_capacity(request, assignments))
    for option in alternatives:
        notes.append(
            Explanation(
                code="alternative",
                en=(
                    f"Unchosen reserve for {option.unit_id} toward {option.shelter_id} "
                    f"via {', '.join(option.route) or 'holding'}. "
                    f"Failure-domain overlap with the primary is {option.domain_overlap}. "
                    "It does not hold capacity."
                ),
                params={"unit": option.unit_id, "role": option.role, "overlap": option.domain_overlap},
            )
        )
    notes.append(
        Explanation(
            code="objectives",
            en=(
                f"Unserved {objectives.unserved_people}. "
                f"Assisted unserved {objectives.assisted_unserved_people}. "
                f"Exposure {objectives.exposure_person_min} person-min. "
                f"Augmented travel {objectives.travel_person_min} person-min. "
                f"Churn {objectives.churn_people}. "
                f"Mean reserve overlap {objectives.mean_reserve_jaccard}."
            ),
            params={
                "unserved": objectives.unserved_people,
                "assisted_unserved": objectives.assisted_unserved_people,
                "exposure": objectives.exposure_person_min,
                "travel": objectives.travel_person_min,
                "churn": objectives.churn_people,
            },
        )
    )
    for flag in request.snapshot.review_flags:
        notes.append(Explanation(code="observation_flag", en=flag, params={}))
    if mode == "full_fallback":
        notes.append(
            Explanation(
                code="full_fallback",
                en="Targeted repair could not place every routable group, so every waiting group was reoptimized.",
                params={},
            )
        )
    _ = jaccard
    return notes


def _route_notes(request, unit, row) -> list[Explanation]:
    edges = {edge.id: edge for edge in request.network.edges}
    points: list[str] = []
    uncertain = []
    for edge_id in row.route_edge_ids:
        edge = edges.get(edge_id)
        if edge is None:
            continue
        if not points:
            points.append(f"{edge.geometry[0][0]:.5f},{edge.geometry[0][1]:.5f}")
        points.append(f"{edge.geometry[-1][0]:.5f},{edge.geometry[-1][1]:.5f}")
        if request.snapshot.uncertainty.get(edge_id, 0.0) >= 0.5:
            uncertain.append(edge_id)
    notes = [
        Explanation(
            code="route_geometry",
            en=(
                f"{unit.label}: {row.count} people, {len(row.route_edge_ids)} links, "
                f"arrive tick {row.arrival_tick}, role {row.route_role}. "
                f"Geometry {'; '.join(points) or 'holding at origin'}."
            ),
            params={"unit": unit.id, "arrival_tick": row.arrival_tick, "role": row.route_role},
        )
    ]
    if uncertain:
        notes.append(
            Explanation(
                code="uncertain_edge",
                en=(
                    f"{unit.label}: uses {', '.join(uncertain)}, which is uncertain in this snapshot. "
                    "An unknown or contested edge is not treated as a verified open edge."
                ),
                params={"unit": unit.id},
            )
        )
    return notes


def _shared_and_capacity(request, assignments) -> list[Explanation]:
    edges = {edge.id: edge for edge in request.network.edges}
    by_domain: dict[str, set[str]] = {}
    load: dict[str, int] = {}
    for row in assignments:
        load_once = set(row.route_edge_ids)
        for edge_id in load_once:
            load[edge_id] = load.get(edge_id, 0) + row.count
        for domain in row.failure_domains:
            by_domain.setdefault(domain, set()).add(row.unit_id)
    notes: list[Explanation] = []
    shared = [domain for domain, units in by_domain.items() if len(units) > 1]
    if shared:
        notes.append(
            Explanation(
                code="shared_risk",
                en="These failure domains are shared by more than one assigned group: " + ", ".join(sorted(shared)) + ".",
                params={"domains": len(shared)},
            )
        )
    tight = []
    for edge_id, people in load.items():
        edge = edges.get(edge_id)
        if edge is None:
            continue
        cap = int(edge.capacity_per_min * (request.scenario.tick_s / 60.0))
        if cap and people > cap * 0.8:
            tight.append(f"{edge_id} {people}/{cap}")
    notes.append(
        Explanation(
            code="capacity_usage",
            en=(
                "Entry load versus nominal tick capacity. "
                + ("Tight links: " + ", ".join(tight) + "." if tight else "No link is above 80% of its nominal tick capacity.")
            ),
            params={},
        )
    )
    return notes


def _assumptions(request: PlanRequest, config: PlannerConfig) -> list[str]:
    weights = request.scenario.weights
    return [
        "This is a simulated plan. It is not an instruction for a real evacuation.",
        "The planner saw only incidents whose report time had arrived.",
        "Hard closures and excluded modes are constraints, not penalties.",
        (
            f"Penalty weights (equivalent minutes): exposure {weights.alpha_exposure_min}, "
            f"uncertainty {weights.beta_uncertainty_min}, congestion {weights.gamma_congestion_min}."
        ),
        f"Uncertainty penalty {'on' if config.use_uncertainty else 'off'}; "
        f"reserve diversity {'on' if config.use_reserve_diversity else 'off'}; "
        f"targeted repair {'on' if config.use_targeted_repair else 'off'}; "
        f"accessibility constraints {'on' if config.enforce_accessibility else 'off'}.",
        "Travel time is discretized to ticks of "
        f"{request.scenario.tick_s}s and each link takes at least one tick.",
        "Waiting is a later departure from the group's origin, which is its holding node.",
        "A reserve route does not reserve road or shelter capacity until people are assigned to it.",
        "Hard exclusion edges and expired reports are omitted. They are not given a penalty.",
        "Solver status is reported. A heuristic or a timed-out incumbent is not claimed to be optimal.",
    ]
