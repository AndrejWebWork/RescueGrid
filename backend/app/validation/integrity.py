"""Structural checks that do not depend on the solver or the simulator.

The full plan validator calls `population_issues` and then checks travel time
and capacity itself. A failure here is a broken plan record, not a routing
preference.
"""

from __future__ import annotations

from collections import defaultdict

from app.domain.models import Plan, ReplannableUnit, ValidationIssue


def population_issues(plan: Plan, units: dict[str, ReplannableUnit], assigned: dict[str, int]) -> list[ValidationIssue]:
    issues: list[ValidationIssue] = []
    for unit in units.values():
        leftover = plan.unserved.get(unit.id)
        if leftover is None or leftover < 0:
            issues.append(ValidationIssue(code="population_mismatch", message="Unserved count is missing or negative.", unit_id=unit.id))
            continue
        if assigned[unit.id] + leftover != unit.count:
            issues.append(
                ValidationIssue(
                    code="population_mismatch",
                    message=f"Assigned {assigned[unit.id]} plus unserved {leftover} does not equal {unit.count}.",
                    unit_id=unit.id,
                )
            )
    return issues


def assigned_counts(plan: Plan) -> dict[str, int]:
    assigned: dict[str, int] = defaultdict(int)
    for row in plan.assignments:
        assigned[row.unit_id] += row.count
    return assigned
