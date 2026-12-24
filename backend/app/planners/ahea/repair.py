"""Targeted repair, then a full reoptimization of everyone still waiting.

Frozen cohorts are not in the replannable set. The caller passes only people
who have not entered a link.
"""

from __future__ import annotations

from app.domain.models import Assignment
from app.domain.traversal import NetworkIndex, unit_route_blocked
from app.planners.ahea.assignment import (
    SolveResult,
    assignments_from_retained,
    retained_load,
    solve_assignment,
)
from app.planners.interface import PlanRequest


def repair(request: PlanRequest, config) -> tuple[SolveResult, list[Assignment], str]:
    index = NetworkIndex(request.network)
    history = any(unit.previous_route for unit in request.units)
    if not history:
        result = solve_assignment(request, config, request.units)
        return result, [], "initial"
    if not config.use_targeted_repair:
        result = solve_assignment(request, config, request.units)
        return result, [], "full"

    affected = [unit for unit in request.units if unit_route_blocked(unit, request.snapshot)]
    retained_preview = [unit for unit in request.units if unit not in affected]
    broader = _broader_reason(request, affected, retained_preview)
    if broader:
        result = solve_assignment(request, config, request.units)
        result.note = f"Broader repair ({broader}). " + result.note
        return result, [], "full"
    retained = [unit for unit in request.units if unit not in affected]
    if not affected:
        kept = assignments_from_retained(retained, request.scenario, index, request.snapshot.tick)
        empty = SolveResult(
            assignments=[],
            unserved={unit.id: 0 for unit in retained},
            status="OPTIMAL",
            note="No waiting assignment was invalidated by the new report.",
            units_in_solver=[],
            reserve_jaccard={},
            option_counts={},
        )
        return empty, kept, "retained"

    extra_load, extra_holds = retained_load(index, request.scenario, retained, request.snapshot.tick)
    targeted = solve_assignment(
        request,
        config,
        affected,
        extra_holds=extra_holds,
        extra_load=extra_load,
    )
    if _acceptable(targeted, affected):
        kept = assignments_from_retained(retained, request.scenario, index, request.snapshot.tick)
        targeted.unserved.update({unit.id: 0 for unit in retained})
        return targeted, kept, "targeted"

    full = solve_assignment(request, config, request.units)
    full.note = "Targeted repair left a routable group unserved. Full pending reoptimization was used. " + full.note
    return full, [], "full_fallback"


def _broader_reason(request: PlanRequest, affected, retained) -> str | None:
    """Full reoptimization for an unfair split or a retained route that lost capacity.

    A route that is only closed still uses targeted repair. A capacity factor of 1
    is not degraded service.
    """
    assisted_hit = [unit for unit in affected if unit.assistance and unit.previous_route]
    general_kept = [unit for unit in retained if not unit.assistance and unit.previous_route]
    if assisted_hit and general_kept:
        return "unfair assisted load"
    for unit in retained:
        for edge_id in unit.previous_route:
            if request.snapshot.capacity_factors.get(edge_id, 1.0) < 1.0:
                return "degraded link capacity"
    return None


def _acceptable(result: SolveResult, affected) -> bool:
    if result.status not in {"OPTIMAL", "FEASIBLE", "HEURISTIC"}:
        return False
    for unit in affected:
        if result.unserved.get(unit.id, unit.count) > 0 and result.option_counts.get(unit.id, 0) > 0:
            return False
    return True
