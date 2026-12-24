from app.planners.ahea.engine import plan_joint
from app.planners.baselines.independent import plan_independent
from app.planners.interface import PHYSICAL_EXECUTION, PLANNER_NAMES, PlanRequest, preset


def plan(name: str, request: PlanRequest):
    """Every planner returns a plan the independent validator has already checked."""
    from app.validation.validator import validate_plan

    config = preset(name)
    if config.method == "joint":
        proposed = plan_joint(request, config)
    else:
        proposed = plan_independent(request, config)
    report = validate_plan(proposed, request, config)
    return proposed.model_copy(update={"validation": report})


__all__ = ["plan", "preset", "PLANNER_NAMES", "PHYSICAL_EXECUTION"]
