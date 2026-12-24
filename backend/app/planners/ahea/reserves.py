"""Label the lowest-overlap alternate as a reserve. It does not hold capacity."""

from __future__ import annotations

from app.domain.models import Assignment
from app.planners.ahea.failure_domains import reserve_index


def label_routes(routes: list[dict]) -> list[dict]:
    """routes are already sorted by augmented cost."""
    if not routes:
        return []
    domains = [route["domains"] for route in routes]
    reserve_at = reserve_index(domains)
    labeled = []
    for i, route in enumerate(routes):
        role = "primary" if i == 0 else "alternate"
        if reserve_at is not None and i == reserve_at:
            role = "reserve"
        labeled.append({**route, "role": role})
    return labeled


def mean_primary_reserve_jaccard(assignments: list[Assignment], offered: dict[str, float]) -> float | None:
    if not offered:
        return None
    return sum(offered.values()) / len(offered)
