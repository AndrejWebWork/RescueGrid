"""Separate physical events from the reports a planner is allowed to see."""

from __future__ import annotations

from app.domain.models import Incident, IncidentType, Scenario, Snapshot


class PhysicalWorld:
    """Ground truth. Hidden future events live here, not in the planner snapshot."""

    def __init__(self) -> None:
        self.closed: set[str] = set()
        self.capacity_factors: dict[str, float] = {}
        self.shelter_closed: set[str] = set()
        self.shelter_factors: dict[str, float] = {}
        self.exposure: dict[str, float] = {}
        self.applied: set[str] = set()

    def apply(self, incident: Incident) -> None:
        if incident.id in self.applied:
            return
        self.applied.add(incident.id)
        kind = incident.type
        if kind in {IncidentType.road_closure, IncidentType.blocked_road, IncidentType.fire_area, IncidentType.flood_area}:
            self.closed.update(incident.edge_ids)
        elif kind == IncidentType.damaged_bridge:
            self.closed.update(incident.edge_ids)
            value = incident.exposure if incident.exposure is not None else max(incident.severity, 0.6)
            for edge_id in incident.edge_ids:
                self.exposure[edge_id] = max(self.exposure.get(edge_id, 0.0), value)
        elif kind == IncidentType.collapsed_building:
            factor = 0.4 if incident.capacity_factor is None else incident.capacity_factor
            value = incident.exposure if incident.exposure is not None else incident.severity
            for edge_id in incident.edge_ids:
                self.capacity_factors[edge_id] = min(self.capacity_factors.get(edge_id, 1.0), factor)
                self.exposure[edge_id] = max(self.exposure.get(edge_id, 0.0), value)
        elif kind == IncidentType.road_reopen:
            self.closed.difference_update(incident.edge_ids)
        elif kind == IncidentType.hospital_capacity_loss:
            return
        elif kind == IncidentType.capacity_reduction:
            factor = 0.0 if incident.capacity_factor is None else incident.capacity_factor
            for edge_id in incident.edge_ids:
                self.capacity_factors[edge_id] = min(self.capacity_factors.get(edge_id, 1.0), factor)
        elif kind == IncidentType.shelter_closure:
            if incident.shelter_id:
                self.shelter_closed.add(incident.shelter_id)
        elif kind == IncidentType.shelter_capacity_loss:
            if incident.shelter_id:
                factor = 0.0 if incident.capacity_factor is None else incident.capacity_factor
                current = self.shelter_factors.get(incident.shelter_id, 1.0)
                self.shelter_factors[incident.shelter_id] = min(current, factor)
        elif kind == IncidentType.exposure:
            value = incident.exposure if incident.exposure is not None else incident.severity
            for edge_id in incident.edge_ids:
                self.exposure[edge_id] = max(self.exposure.get(edge_id, 0.0), value)
        elif kind == IncidentType.contradictory_open:
            return
        else:
            return


def build_snapshot(scenario: Scenario, visible: list[Incident], time_s: int, tick: int) -> Snapshot:
    """Fold reported incidents. Contradictions are flagged, not silently resolved as closed."""
    closures: dict[str, list[Incident]] = {}
    opens: dict[str, list[Incident]] = {}
    del scenario  # The scenario object is the audit context; geometry comes from the network.
    factors: dict[str, float] = {}
    shelter_closed: set[str] = set()
    shelter_factors: dict[str, float] = {}
    exposure: dict[str, float] = {}
    flags: list[str] = []

    for incident in visible:
        if incident.expires_at_s is not None and time_s >= incident.expires_at_s:
            flags.append(
                f"Report {incident.id} expired at {incident.expires_at_s}s and is not treated as current."
            )
            continue
        if incident.type in {
            IncidentType.road_closure,
            IncidentType.blocked_road,
            IncidentType.fire_area,
            IncidentType.flood_area,
            IncidentType.damaged_bridge,
        }:
            for edge_id in incident.edge_ids:
                closures.setdefault(edge_id, []).append(incident)
        elif incident.type == IncidentType.contradictory_open:
            for edge_id in incident.edge_ids:
                opens.setdefault(edge_id, []).append(incident)
        elif incident.type in {IncidentType.capacity_reduction, IncidentType.collapsed_building}:
            factor = 0.4 if incident.capacity_factor is None and incident.type == IncidentType.collapsed_building else (
                0.0 if incident.capacity_factor is None else incident.capacity_factor
            )
            for edge_id in incident.edge_ids:
                factors[edge_id] = min(factors.get(edge_id, 1.0), factor)
        elif incident.type == IncidentType.shelter_closure and incident.shelter_id:
            shelter_closed.add(incident.shelter_id)
        elif incident.type == IncidentType.shelter_capacity_loss and incident.shelter_id:
            factor = 0.0 if incident.capacity_factor is None else incident.capacity_factor
            shelter_factors[incident.shelter_id] = min(
                shelter_factors.get(incident.shelter_id, 1.0), factor
            )
        elif incident.type == IncidentType.exposure:
            value = incident.exposure if incident.exposure is not None else incident.severity
            for edge_id in incident.edge_ids:
                exposure[edge_id] = max(exposure.get(edge_id, 0.0), value)

    closed: set[str] = set()
    uncertainty: dict[str, float] = {}
    for edge_id, reports in closures.items():
        rival = opens.get(edge_id, [])
        close_conf = max(item.confidence for item in reports)
        open_conf = max((item.confidence for item in rival), default=0.0)
        if rival and close_conf >= 0.5 and open_conf >= 0.5:
            uncertainty[edge_id] = 1.0
            flags.append(
                f"Contradictory observations on {edge_id} "
                f"(close {close_conf:.2f}, open {open_conf:.2f}). "
                "Not treated as a verified closure."
            )
        elif close_conf >= 0.75:
            closed.add(edge_id)
        else:
            uncertainty[edge_id] = max(uncertainty.get(edge_id, 0.0), 1.0 - close_conf)
            flags.append(
                f"Low-confidence closure report on {edge_id} ({close_conf:.2f}). "
                "Left open and marked uncertain."
            )

    return Snapshot(
        time_s=time_s,
        tick=tick,
        closed_edges=sorted(closed),
        capacity_factors=factors,
        shelter_closed=sorted(shelter_closed),
        shelter_capacity_factor=shelter_factors,
        exposure=exposure,
        uncertainty=uncertainty,
        review_flags=flags,
        visible_incident_ids=[incident.id for incident in visible],
    )


def snapshot_with_network_exposure(snapshot: Snapshot, network_edges) -> Snapshot:
    exposure = {edge.id: edge.base_exposure for edge in network_edges}
    exposure.update(snapshot.exposure)
    return snapshot.model_copy(update={"exposure": exposure})
