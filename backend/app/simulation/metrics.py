"""End-of-run metrics. Values come from the frames and plans, not from a target."""

from __future__ import annotations

from app.domain.models import MetricPoint, Plan


def plan_churn_fraction(plans: list[Plan]) -> float:
    """Share of people on the latest plan whose route or shelter differs from the previous plan."""
    if len(plans) < 2:
        return 0.0
    previous = {
        row.unit_id: (tuple(row.route_edge_ids), row.shelter_id)
        for row in plans[-2].assignments
        if row.count > 0
    }
    changed = 0
    pending = 0
    for row in plans[-1].assignments:
        if row.count <= 0:
            continue
        pending += row.count
        prior = previous.get(row.unit_id)
        if prior is not None and prior != (tuple(row.route_edge_ids), row.shelter_id):
            changed += row.count
    if pending == 0:
        return 0.0
    return round(changed / pending, 4)


def collect_metrics(
    *,
    initial: int,
    arrived: int,
    stranded: int,
    assisted_initial: int,
    assisted_arrived: int,
    exposure_person_min: float,
    queue_person_min: float,
    plans: list[Plan],
    replan_ms: list[float],
    time_to_90_s: int | None,
    time_to_95_s: int | None,
    clearance_s: int | None,
) -> list[MetricPoint]:
    pop = initial or 1
    metrics = [
        MetricPoint(name="service_rate", value=arrived / pop, units="fraction"),
        MetricPoint(name="unserved_people", value=initial - arrived, units="people"),
        MetricPoint(name="arrived_people", value=arrived, units="people"),
        MetricPoint(name="stranded_people", value=stranded, units="people"),
        MetricPoint(name="exposure_person_min", value=round(exposure_person_min, 3), units="person-minutes"),
        MetricPoint(name="queue_person_min", value=round(queue_person_min, 3), units="person-minutes"),
        MetricPoint(
            name="assisted_service_rate",
            value=(assisted_arrived / assisted_initial) if assisted_initial else 1.0,
            units="fraction",
            group="assisted",
        ),
        MetricPoint(
            name="plan_churn_fraction",
            value=plan_churn_fraction(plans),
            units="fraction",
        ),
        MetricPoint(
            name="validated_plans",
            value=sum(1 for plan in plans if plan.validation and plan.validation.valid),
            units="count",
        ),
        MetricPoint(
            name="rejected_plans",
            value=sum(1 for plan in plans if plan.validation and not plan.validation.valid),
            units="count",
        ),
        MetricPoint(name="replanning_latency_p50_ms", value=_percentile(replan_ms, 50), units="milliseconds"),
        MetricPoint(name="replanning_latency_p95_ms", value=_percentile(replan_ms, 95), units="milliseconds"),
        MetricPoint(name="time_to_90_reached", value=1.0 if time_to_90_s is not None else 0.0, units="flag"),
        MetricPoint(name="time_to_95_reached", value=1.0 if time_to_95_s is not None else 0.0, units="flag"),
        MetricPoint(name="clearance_reached", value=1.0 if clearance_s is not None else 0.0, units="flag"),
    ]
    if time_to_90_s is not None:
        metrics.append(MetricPoint(name="time_to_90_s", value=time_to_90_s, units="seconds"))
    if time_to_95_s is not None:
        metrics.append(MetricPoint(name="time_to_95_s", value=time_to_95_s, units="seconds"))
    if clearance_s is not None:
        metrics.append(MetricPoint(name="clearance_s", value=clearance_s, units="seconds"))
    return metrics


def _percentile(values: list[float], pct: float) -> float:
    if not values:
        return 0.0
    ordered = sorted(values)
    index = min(len(ordered) - 1, max(0, int(round((pct / 100) * (len(ordered) - 1)))))
    return round(ordered[index], 3)
