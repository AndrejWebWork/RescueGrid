"""One-step overload indicator.

Projected load is people already counted plus people assigned and not yet arrived.
It is not a clinical forecast and it has no confidence interval.
"""

from __future__ import annotations

from app.domain.medical import HospitalView


def flag(views: list[HospitalView]) -> list[str]:
    return [
        f"{view.id} projected utilization {view.projected_utilization:.2f} on synthetic beds."
        for view in views
        if view.overload_risk == "high"
    ]
