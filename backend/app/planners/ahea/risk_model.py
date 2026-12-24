"""Edge cost in equivalent minutes. Hard closures are not softened into a penalty."""

from __future__ import annotations

from app.domain.models import RoadEdge, Snapshot, TransportMode, Weights
from app.domain.traversal import travel_seconds


def edge_penalty_minutes(
    edge: RoadEdge,
    mode: TransportMode | str,
    snapshot: Snapshot,
    weights: Weights,
    *,
    use_uncertainty: bool,
    excluded: set[str] | None = None,
) -> float | None:
    if excluded and edge.id in excluded:
        return None
    if edge.id in snapshot.closed_edges:
        return None
    if snapshot.capacity_factors.get(edge.id, 1.0) <= 0:
        return None
    if TransportMode(mode) not in edge.modes:
        return None
    travel = travel_seconds(edge, mode) / 60.0
    exposure = snapshot.exposure.get(edge.id, edge.base_exposure)
    uncertainty = snapshot.uncertainty.get(edge.id, 0.0) if use_uncertainty else 0.0
    factor = snapshot.capacity_factors.get(edge.id, 1.0)
    congestion = max(0.0, 1.0 - factor)
    return (
        travel
        + weights.alpha_exposure_min * exposure
        + weights.beta_uncertainty_min * uncertainty
        + weights.gamma_congestion_min * congestion
    )
