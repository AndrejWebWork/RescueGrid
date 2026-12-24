"""Sequential medical routing.

AHEA (or a baseline) has already produced the evacuation plan. This step assigns
aggregated casualties to synthetic hospitals. It does not change the evacuation
assignments.

Specialty match and open capacity come first. Among feasible hospitals, rank is
degraded status, then trauma level and simulated helicopter availability when
travel times are close, then corridor time. A hospital in another country is
allowed when it is the better feasible match. The reason string records that choice.
"""

from __future__ import annotations

from app.domain.medical import CasualtyGroup, InjuryType, MedicalAssignment, Severity, Specialty
from app.domain.models import TransportMode
from app.domain.traversal import NetworkIndex, route_travel_ticks
from app.medical.matching import matched_specialty
from app.medical.status import MedicalWorld
from app.planners.ahea.candidate_paths import shortest_edges

SEVERITY_ORDER = {
    Severity.critical: 0,
    Severity.severe: 1,
    Severity.moderate: 2,
    Severity.minor: 3,
}

LEVEL_RANK = {"I": 0, "II": 1, "III": 2, "unspecified": 3}
NEAR_BAND = 1.25


def assign_casualties(
    *,
    index: NetworkIndex,
    world: MedicalWorld,
    groups: list[CasualtyGroup],
    counts: dict[str, int],
    closed: set[str],
    tick_s: int,
    departure_tick: int,
) -> list[MedicalAssignment]:
    beds_left = {hospital_id: world.beds_open(hospital_id) for hospital_id in world.hospitals}
    icu_left = {hospital_id: world.icu_open(hospital_id) for hospital_id in world.hospitals}
    specialty_left: dict[tuple[str, Specialty], int] = {}
    for hospital in world.hospitals.values():
        for item in hospital.specialties:
            specialty_left[(hospital.id, item.specialty)] = item.beds
    rows: list[MedicalAssignment] = []
    ordered = sorted(groups, key=lambda group: (SEVERITY_ORDER[group.severity], group.id))
    for group in ordered:
        remaining = counts.get(group.id, 0)
        icu_remaining = min(group.needs_icu, remaining)
        ideal = _choose(
            index, world, group, closed, tick_s,
            {hospital_id: 10**9 for hospital_id in world.hospitals},
            {hospital_id: 10**9 for hospital_id in world.hospitals},
            specialty_left,
            False,
            True,
        )
        while remaining > 0:
            choice = _choose(
                index, world, group, closed, tick_s, beds_left, icu_left, specialty_left, icu_remaining > 0, False,
            )
            if choice is None:
                break
            hospital_id, route, _seconds, specialty, alternative = choice
            room = beds_left[hospital_id]
            if hospital_id in specialty_left or any(key[0] == hospital_id for key in specialty_left):
                if specialty is not None and (hospital_id, specialty) in specialty_left:
                    room = min(room, specialty_left[(hospital_id, specialty)])
            if icu_remaining > 0:
                room = min(room, icu_left[hospital_id])
            take = min(remaining, room)
            if take <= 0:
                break
            travel = route_travel_ticks(index, list(route), TransportMode.vehicle, tick_s)
            nominal = ideal[0] if ideal else None
            hospital = world.hospitals[hospital_id]
            origin_country = _country(index, group.origin_node)
            cross = bool(origin_country and hospital.country and origin_country != hospital.country)
            rows.append(
                MedicalAssignment(
                    group_id=group.id,
                    count=take,
                    hospital_id=hospital_id,
                    route_edge_ids=list(route),
                    departure_tick=departure_tick,
                    arrival_tick=departure_tick + travel,
                    diverted_from=nominal if nominal and nominal != hospital_id else None,
                    matched_specialty="" if specialty is None else specialty.value,
                    cross_border=cross,
                    reason=_reason(group, hospital, nominal, alternative, travel, tick_s, cross, world),
                )
            )
            beds_left[hospital_id] -= take
            if specialty is not None and (hospital_id, specialty) in specialty_left:
                specialty_left[(hospital_id, specialty)] -= take
            if icu_remaining > 0:
                icu_left[hospital_id] -= take
                icu_remaining -= take
            remaining -= take
    return rows


def _choose(index, world, group, closed, tick_s, beds_left, icu_left, specialty_left, need_icu, ignore_capacity):
    found = []
    for hospital in world.hospitals.values():
        if not ignore_capacity and beds_left.get(hospital.id, 0) <= 0:
            continue
        if need_icu and not ignore_capacity and icu_left.get(hospital.id, 0) <= 0:
            continue
        if hospital.readiness.value == "nonfunctional" and not ignore_capacity:
            continue
        specialty = matched_specialty(hospital, group.injury_type, specialty_left, ignore_capacity=ignore_capacity)
        if specialty is None:
            continue
        route = shortest_edges(index, group.origin_node, hospital.node, lambda edge: _cost(edge, closed))
        if route is None:
            continue
        seconds = route_travel_ticks(index, list(route), TransportMode.vehicle, tick_s) * tick_s
        found.append((hospital, route, seconds, specialty))
    if not found:
        return None
    best_seconds = min(item[2] for item in found)
    def sort_key(item):
        hospital, _route, seconds, _specialty = item
        near = seconds <= best_seconds * NEAR_BAND
        priority = group.injury_type in {InjuryType.trauma, InjuryType.burns, InjuryType.mass_casualty} and group.severity in {
            Severity.critical,
            Severity.severe,
        }
        level = LEVEL_RANK[hospital.trauma_level] if near and priority else 9
        helicopter = 0 if near and hospital.helicopter and group.severity in {Severity.critical, Severity.severe} else 1
        slowed = seconds
        if not ignore_capacity and (hospital.status.value == "degraded" or hospital.readiness.value == "partial"):
            slowed = seconds * 1.15
        return (level, helicopter, slowed, hospital.id)
    found.sort(key=sort_key)
    hospital, route, seconds, specialty = found[0]
    alternative = found[1][0].id if len(found) > 1 else None
    return hospital.id, route, seconds, specialty, alternative


def _reason(group, hospital, nominal, alternative, travel_ticks, tick_s, cross, world) -> str:
    minutes = int(round(travel_ticks * tick_s / 60))
    parts = [
        f"Injury {group.injury_type.value} matched {_shown_specialty(hospital, group)}.",
        f"Corridor time about {minutes} min. This is a research graph, not a drive-time service.",
    ]
    if nominal and nominal != hospital.id:
        failed = world.hospitals.get(nominal)
        why = "it has no open specialty capacity in the reported snapshot"
        if failed is not None and (failed.status.value == "closed" or failed.failure_mode.value != "none" or failed.readiness.value == "nonfunctional"):
            why = f"{failed.name} is reported {failed.readiness.value} ({failed.failure_mode.value})"
        parts.append(f"Not sent to the nominal centre {nominal}: {why}.")
    if cross:
        parts.append(
            f"Cross-border to {hospital.country}. Allowed in the model because that centre is the better open specialty match. Not a border or transfer clearance."
        )
    if hospital.helicopter:
        parts.append("Helicopter availability is a simulated flag. The clock uses the corridor time, not a flight.")
    if alternative:
        parts.append(f"Next feasible centre was {alternative}.")
    return " ".join(parts)


def _shown_specialty(hospital, group) -> str:
    from app.medical.matching import matched_specialty

    found = matched_specialty(hospital, group.injury_type, {}, ignore_capacity=True)
    return "General" if found is None else found.value


def _country(index: NetworkIndex, node_id: str) -> str:
    node = index.nodes.get(node_id)
    if node is None:
        return ""
    return getattr(node, "country", "") or ""


def _cost(edge, closed: set[str]):
    if edge.id in closed or TransportMode.vehicle not in edge.modes:
        return None
    return edge.length_m
