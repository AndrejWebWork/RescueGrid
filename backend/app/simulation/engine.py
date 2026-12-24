"""Discrete-time flow simulator.

The clock is the scenario clock, not the wall clock. Ground truth is applied
when an event's effective time arrives. Planners are called with the reported
snapshot only. Link entry is capped by physical capacity. A closure does not
let a cohort finish the crossing.
"""

from __future__ import annotations

import time
import uuid
from dataclasses import dataclass, field

from app.domain.models import (
    ActionLogEntry,
    DemandGroup,
    Frame,
    Incident,
    IncidentType,
    MetricPoint,
    Network,
    Plan,
    ReplannableUnit,
    Scenario,
    Shelter,
    TrafficSignal,
    TransportMode,
)
from app.domain.observations import PhysicalWorld, build_snapshot, snapshot_with_network_exposure
from app.domain.traversal import (
    NetworkIndex,
    forecast_moving_entries,
    moving_shelter_reservation,
    travel_ticks,
    unit_route_blocked,
)
from app.planners import plan as build_plan
from app.planners.interface import PHYSICAL_EXECUTION, LoadSlot, PlanRequest, ShelterHold, preset
from app.simulation.event_queue import EventQueue
from app.simulation.metrics import collect_metrics
from app.simulation.fleet import assign_route, route_to, spawn, state_of, step_units
from app.validation.validator import validate_plan


@dataclass
class SimUnit:
    id: str
    group_id: str
    label: str
    count: int
    origin_node: str
    assistance: bool
    modes: list[TransportMode]
    group_earliest: int
    phase: str
    route: list[str] = field(default_factory=list)
    route_index: int = 0
    edge_id: str | None = None
    remaining_ticks: int = 0
    shelter_id: str | None = None
    departure_tick: int = 0
    mode: TransportMode | None = None
    blocked_ticks: int = 0


@dataclass
class SimulationResult:
    run_id: str
    planner: str
    scenario_id: str
    scenario_hash: str
    seed: int
    frames: list[Frame]
    plans: list[Plan]
    plan_accepted: list[bool]
    metrics: list[MetricPoint]
    final: dict
    conservation_ok: bool


class FlowSimulation:
    def __init__(self, network: Network, scenario: Scenario, planner_name: str):
        self.network = network
        self.scenario = scenario.model_copy(deep=True)
        self.index = NetworkIndex(network)
        self.planner_name = planner_name
        self.config = preset(planner_name)
        self.shelters = {shelter.id: shelter.model_copy(deep=True) for shelter in scenario.shelters}
        self.world = PhysicalWorld()
        self.seen_reports: set[str] = set()
        self.units: list[SimUnit] = []
        self.seq = 0
        self.tick = 0
        self.plans: list[Plan] = []
        self.plan_accepted: list[bool] = []
        self.frames: list[Frame] = []
        self.replan_ms: list[float] = []
        self.exposure_person_min = 0.0
        self.queue_person_min = 0.0
        self.initial = sum(group.count for group in scenario.groups)
        for group in scenario.groups:
            self.units.append(self._from_group(group))
        self.last_status = "not_started"
        self.injected: list[Incident] = []
        self.queue = EventQueue(list(scenario.incidents))
        self.fleet = spawn(list(scenario.rescue_units))
        self.signals = {item.id: item.model_copy(deep=True) for item in network.traffic_signals}
        self.action_log: list[ActionLogEntry] = []

    def _from_group(self, group: DemandGroup) -> SimUnit:
        self.seq += 1
        return SimUnit(
            id=group.id,
            group_id=group.id,
            label=group.label,
            count=group.count,
            origin_node=group.origin_node,
            assistance=group.assistance,
            modes=list(group.modes),
            group_earliest=group.earliest_departure_s // self.scenario.tick_s,
            phase="waiting",
        )

    def incidents(self) -> list[Incident]:
        return list(self.scenario.incidents) + list(self.injected)

    def inject(self, incident: Incident) -> None:
        if not incident.simulation_only:
            raise ValueError("Injected incidents must be simulation_only")
        self.injected.append(incident)
        self.queue.add(incident)

    def inject_next_tick(self, incident: Incident, actor: str = "instructor") -> Incident:
        when = self.tick * self.scenario.tick_s
        updated = incident.model_copy(update={"effective_at_s": when, "report_at_s": when, "instructor": True, "actor": actor or incident.actor})
        self.inject(updated)
        self.log(actor, f"mark {updated.type.value} {updated.id}")
        return updated

    def withdraw(self, incident_id: str, actor: str = "instructor") -> bool:
        pending = self.queue.withdraw(incident_id)
        self.injected = [item for item in self.injected if item.id != incident_id]
        self.log(actor, f"withdraw {incident_id}")
        return pending

    def log(self, actor: str, action: str) -> None:
        self.action_log.append(ActionLogEntry(time_s=self.tick * self.scenario.tick_s, actor=actor, action=action))

    def _signal_extra(self, edge) -> float:
        delay = 0.0
        nodes = {edge.from_node, edge.to_node}
        for signal in self.signals.values():
            if signal.node not in nodes:
                continue
            if signal.mode == "failed":
                delay += float(self.scenario.tick_s)
            elif signal.mode == "priority":
                delay += 2.0
            else:
                delay += 12.0
        return delay

    def set_signal_mode(self, signal_id: str, mode: str, actor: str = "instructor") -> TrafficSignal:
        signal = self.signals.get(signal_id)
        if signal is None:
            raise KeyError(signal_id)
        if mode not in {"cycle", "priority", "failed"}:
            raise ValueError("mode must be cycle, priority, or failed")
        signal.mode = mode  # type: ignore[assignment]
        self.log(actor, f"signal {signal_id} {mode}")
        return signal

    def order_unit(self, unit_id: str, action: str, *, target_node: str | None = None, edge_ids: list[str] | None = None) -> str:
        unit = next((item for item in self.fleet if item.spec.id == unit_id), None)
        if unit is None:
            raise KeyError(unit_id)
        edges = list(edge_ids or [])
        if action == "hold":
            unit.held_by_instructor = True
            unit.phase = "holding"
            unit.route = []
            unit.edge_id = None
        elif action == "release":
            unit.held_by_instructor = False
            if unit.phase == "holding":
                unit.phase = "idle"
        elif action == "return":
            unit.held_by_instructor = True
            path = route_to(self.index, unit.node, unit.spec.base_node, self.world.closed)
            assign_route(unit, path, "enroute" if path else "idle")
        elif action == "send":
            if not target_node:
                raise ValueError("send requires target_node")
            unit.held_by_instructor = True
            path = route_to(self.index, unit.node, target_node, self.world.closed)
            assign_route(unit, path, "enroute" if path else "idle")
        elif action == "cordon-on":
            if not edges:
                raise ValueError("cordon-on requires edge_ids")
            unit.held_by_instructor = True
            unit.phase = "cordon"
            unit.cordon_edge_ids = list(dict.fromkeys(unit.cordon_edge_ids + edges))
            self.inject_next_tick(
                Incident(
                    id=f"cordon-{unit.spec.id}-{self.tick}",
                    type=IncidentType.road_closure,
                    edge_ids=edges,
                    effective_at_s=0,
                    report_at_s=0,
                    source="instructor",
                    note="Synthetic cordon. Simulated only.",
                )
            )
        elif action == "cordon-off":
            closing = edges or list(unit.cordon_edge_ids)
            unit.cordon_edge_ids = [item for item in unit.cordon_edge_ids if item not in closing]
            if unit.phase == "cordon" and not unit.cordon_edge_ids:
                unit.phase = "idle"
                unit.held_by_instructor = False
            if closing:
                self.inject_next_tick(
                    Incident(
                        id=f"uncordon-{unit.spec.id}-{self.tick}",
                        type=IncidentType.road_reopen,
                        edge_ids=closing,
                        effective_at_s=0,
                        report_at_s=0,
                        source="instructor",
                        note="Cordon lifted in the exercise.",
                    )
                )
        else:
            raise ValueError("Unknown unit order")
        self.log("instructor", f"unit {unit_id} {action}")
        return unit.phase

    def run(self) -> SimulationResult:
        last = self.scenario.horizon_s // self.scenario.tick_s
        while self.tick <= last:
            self.step()
        return self.result()

    def step(self) -> Frame:
        time_s = self.tick * self.scenario.tick_s
        new_reports: list[str] = []
        for kind, incident in self.queue.pop_due(time_s):
            if kind == "effective":
                self.world.apply(incident)
            elif incident.id not in self.seen_reports:
                self.seen_reports.add(incident.id)
                new_reports.append(incident.id)
        self._strand_on_closed_links()
        snapshot = self._snapshot(time_s)
        status = "held"
        if self._needs_replan(new_reports, snapshot):
            started = time.perf_counter()
            request = self._request(snapshot)
            proposed = build_plan(self.planner_name, request)
            report = validate_plan(proposed, request, self.config)
            version = len(self.plans) + 1
            proposed = proposed.model_copy(
                update={
                    "validation": report,
                    "version": version,
                    "id": f"plan-{self.scenario.seed}-{self.planner_name}-{time_s}-v{version}",
                }
            )
            self.plans.append(proposed)
            adopted = self._adopt(proposed, report)
            self.plan_accepted.append(bool(report.valid and adopted))
            self.replan_ms.append((time.perf_counter() - started) * 1000)
            if report.valid and adopted:
                status = "validated"
            elif adopted:
                status = "executed_unvalidated"
            else:
                status = "no_validated_plan"
        self._move()
        step_units(self.fleet, self.index, set(self.world.closed), self.scenario.tick_s, self._signal_extra)
        self._accumulate()
        frame = self._frame(time_s, new_reports, status)
        self.frames.append(frame)
        self._assert_conservation()
        self.last_status = status
        self.tick += 1
        return frame

    def _needs_replan(self, new_reports: list[str], snapshot) -> bool:
        if not self.plans:
            return True
        if not self.config.replan_on_observation:
            return False
        if new_reports:
            return True
        waiting = [unit for unit in self.units if unit.phase in {"waiting", "stranded", "holding"}]
        if any(unit.blocked_ticks >= 3 and unit.route for unit in waiting):
            return True
        replannable = [self._as_request_unit(unit) for unit in waiting]
        return any(unit_route_blocked(unit, snapshot) for unit in replannable if unit.previous_route)

    def _snapshot(self, time_s: int):
        visible = [incident for incident in self.incidents() if incident.report_at_s <= time_s]
        snapshot = build_snapshot(self.scenario, visible, time_s, self.tick)
        return snapshot_with_network_exposure(snapshot, self.network.edges)

    def _request(self, snapshot) -> PlanRequest:
        replannable = [
            self._as_request_unit(unit)
            for unit in self.units
            if unit.phase in {"waiting", "stranded", "holding"} and unit.count > 0
        ]
        moving_load: list[LoadSlot] = []
        holds: dict[str, ShelterHold] = {}
        horizon = self.scenario.horizon_s // self.scenario.tick_s
        for unit in self.units:
            if unit.phase != "moving" or not unit.edge_id or not unit.mode:
                continue
            for edge_id, tick, count in forecast_moving_entries(
                self.index,
                route=unit.route,
                edge_index=unit.route_index,
                remaining_ticks=unit.remaining_ticks,
                mode=unit.mode,
                now_tick=self.tick,
                count=unit.count,
                snapshot=snapshot,
                tick_s=self.scenario.tick_s,
            ):
                moving_load.append(LoadSlot(edge_id=edge_id, tick=tick, count=count))
            arrival = moving_shelter_reservation(
                self.index,
                route=unit.route,
                edge_index=unit.route_index,
                remaining_ticks=unit.remaining_ticks,
                mode=unit.mode,
                now_tick=self.tick,
                shelter_id=unit.shelter_id,
                snapshot=snapshot,
                tick_s=self.scenario.tick_s,
                horizon_tick=horizon,
            )
            if arrival is not None and unit.shelter_id:
                access = unit.count if unit.assistance else 0
                hold = holds.get(unit.shelter_id)
                if hold is None:
                    holds[unit.shelter_id] = ShelterHold(
                        shelter_id=unit.shelter_id, total=unit.count, accessible=access
                    )
                else:
                    holds[unit.shelter_id] = ShelterHold(
                        shelter_id=unit.shelter_id,
                        total=hold.total + unit.count,
                        accessible=hold.accessible + access,
                    )
        seats_used = sum(
            unit.count
            for unit in self.units
            if unit.assistance and unit.phase in {"moving", "arrived"}
        )
        return PlanRequest(
            scenario=self._scenario_view(),
            network=self.network,
            snapshot=snapshot,
            units=replannable,
            moving_load=moving_load,
            shelter_holds=list(holds.values()),
            seats_used=seats_used,
            budget_s=2.0,
        )

    def _scenario_view(self) -> Scenario:
        return self.scenario.model_copy(update={"shelters": list(self.shelters.values())})

    def _as_request_unit(self, unit: SimUnit) -> ReplannableUnit:
        snapshot_blocked = False
        provisional = ReplannableUnit(
            id=unit.id,
            group_id=unit.group_id,
            label=unit.label,
            count=unit.count,
            origin_node=unit.origin_node,
            assistance=unit.assistance,
            modes=unit.modes,
            earliest_tick=unit.group_earliest,
            previous_route=list(unit.route) if unit.phase == "waiting" else [],
            previous_shelter=unit.shelter_id if unit.phase == "waiting" and unit.route else None,
        )
        if provisional.previous_route and unit_route_blocked(provisional, self._snapshot(self.tick * self.scenario.tick_s)):
            snapshot_blocked = True
        if unit.phase == "waiting" and unit.route and not snapshot_blocked:
            earliest = max(unit.group_earliest, unit.departure_tick)
        else:
            earliest = unit.group_earliest
        return provisional.model_copy(update={"earliest_tick": earliest})

    def _adopt(self, proposed: Plan, report) -> bool:
        physical = self.planner_name in PHYSICAL_EXECUTION
        if not report.valid and not physical:
            self._drop_snapshot_blocked_routes()
            return False
        if not report.valid and any(issue.code in {"broken_route", "closed_edge", "unknown_edge"} for issue in report.issues):
            # Do not follow a route the snapshot already says is broken.
            if not physical:
                self._drop_snapshot_blocked_routes()
                return False
        self._apply_assignments(proposed)
        return True

    def _apply_assignments(self, proposed: Plan) -> None:
        keep = [unit for unit in self.units if unit.phase in {"moving", "arrived"}]
        replannable = [unit for unit in self.units if unit.phase in {"waiting", "stranded", "holding"}]
        by_id = {unit.id: unit for unit in replannable}
        created: list[SimUnit] = []
        seen = set()
        for row in proposed.assignments:
            if row.count <= 0:
                continue
            source = by_id.get(row.unit_id)
            if source is None:
                continue
            seen.add(row.unit_id)
            self.seq += 1
            created.append(
                SimUnit(
                    id=f"{source.group_id}:{self.seq}",
                    group_id=source.group_id,
                    label=source.label,
                    count=row.count,
                    origin_node=source.origin_node,
                    assistance=source.assistance,
                    modes=list(source.modes),
                    group_earliest=source.group_earliest,
                    phase="waiting",
                    route=list(row.route_edge_ids),
                    route_index=0,
                    shelter_id=row.shelter_id,
                    departure_tick=row.departure_tick,
                    mode=row.mode,
                )
            )
        for source in replannable:
            leftover = proposed.unserved.get(source.id, 0)
            assigned = sum(row.count for row in proposed.assignments if row.unit_id == source.id)
            if source.id not in proposed.unserved and assigned == 0:
                leftover = source.count
            if leftover <= 0:
                continue
            self.seq += 1
            created.append(
                SimUnit(
                    id=f"{source.group_id}:{self.seq}",
                    group_id=source.group_id,
                    label=source.label,
                    count=leftover,
                    origin_node=source.origin_node,
                    assistance=source.assistance,
                    modes=list(source.modes),
                    group_earliest=source.group_earliest,
                    phase="stranded",
                    departure_tick=self.tick,
                )
            )
        self.units = keep + created

    def _drop_snapshot_blocked_routes(self) -> None:
        snapshot = self._snapshot(self.tick * self.scenario.tick_s)
        for unit in self.units:
            if unit.phase != "waiting" or not unit.route:
                continue
            view = self._as_request_unit(unit)
            if unit_route_blocked(view, snapshot):
                unit.route = []
                unit.shelter_id = None
                unit.phase = "stranded"

    def _strand_on_closed_links(self) -> None:
        for unit in self.units:
            if unit.phase != "moving" or not unit.edge_id:
                continue
            factor = self.world.capacity_factors.get(unit.edge_id, 1.0)
            if unit.edge_id in self.world.closed or factor <= 0:
                edge = self.index.edge(unit.edge_id)
                unit.phase = "stranded"
                unit.origin_node = edge.from_node
                unit.route = []
                unit.edge_id = None
                unit.shelter_id = None
                unit.remaining_ticks = 0

    def _move(self) -> None:
        caps = {edge.id: self._physical_capacity(edge.id) for edge in self.network.edges}
        exited: list[SimUnit] = []
        for unit in self.units:
            if unit.phase != "moving":
                continue
            unit.remaining_ticks -= 1
            if unit.remaining_ticks <= 0:
                edge = self.index.edge(unit.edge_id or "")
                unit.origin_node = edge.to_node
                unit.edge_id = None
                unit.phase = "exiting"
                exited.append(unit)
        for unit in list(self.units):
            if unit.phase == "holding":
                self._admit(unit)
        for unit in exited:
            self._advance_after_edge(unit, caps)
        for unit in list(self.units):
            if unit.phase == "waiting" and unit.route and unit.departure_tick <= self.tick:
                index = unit.route_index if unit.route_index < len(unit.route) else 0
                self._enter(unit, unit.route[index], index, caps)
        self.units = [unit for unit in self.units if unit.count > 0]

    def _advance_after_edge(self, unit: SimUnit, caps: dict[str, int]) -> None:
        if unit.route_index >= len(unit.route) - 1:
            self._admit(unit)
            return
        self._enter(unit, unit.route[unit.route_index + 1], unit.route_index + 1, caps)

    def _enter(self, unit: SimUnit, edge_id: str, route_index: int, caps: dict[str, int]) -> None:
        edge = self.index.edges.get(edge_id)
        if edge is None or edge.from_node != unit.origin_node:
            unit.phase = "stranded"
            unit.route = []
            return
        if edge_id in self.world.closed or self.world.capacity_factors.get(edge_id, 1.0) <= 0:
            unit.phase = "stranded"
            unit.route = []
            unit.shelter_id = None
            return
        room = caps.get(edge_id, 0)
        if room <= 0:
            unit.phase = "waiting"
            unit.departure_tick = self.tick
            unit.blocked_ticks += 1
            unit.route_index = route_index
            if route_index == 0:
                unit.route_index = 0
            return
        take = min(unit.count, room)
        caps[edge_id] = room - take
        if take < unit.count:
            self.seq += 1
            self.units.append(
                SimUnit(
                    id=f"{unit.group_id}:{self.seq}",
                    group_id=unit.group_id,
                    label=unit.label,
                    count=unit.count - take,
                    origin_node=unit.origin_node,
                    assistance=unit.assistance,
                    modes=list(unit.modes),
                    group_earliest=unit.group_earliest,
                    phase="waiting",
                    route=list(unit.route),
                    route_index=route_index,
                    shelter_id=unit.shelter_id,
                    departure_tick=self.tick,
                    mode=unit.mode,
                    blocked_ticks=unit.blocked_ticks + 1,
                )
            )
            unit.count = take
        unit.phase = "moving"
        unit.edge_id = edge_id
        unit.route_index = route_index
        unit.remaining_ticks = travel_ticks(
            edge, unit.mode or unit.modes[0], self.scenario.tick_s, self._signal_extra(edge)
        )
        unit.mode = unit.mode or unit.modes[0]
        unit.blocked_ticks = 0

    def _admit(self, unit: SimUnit) -> None:
        shelter = self._shelter_at(unit)
        if shelter is None or unit.shelter_id is None:
            unit.phase = "stranded"
            unit.route = []
            return
        if shelter.id in self.world.shelter_closed or shelter.closed:
            unit.phase = "holding"
            unit.route = []
            unit.origin_node = shelter.node
            return
        total, access = self._physical_shelter_room(shelter)
        room = total
        if unit.assistance:
            room = min(room, access)
        take = min(unit.count, max(0, room))
        if take <= 0:
            unit.phase = "holding"
            unit.route = []
            unit.origin_node = shelter.node
            return
        if take < unit.count:
            self.seq += 1
            self.units.append(
                SimUnit(
                    id=f"{unit.group_id}:{self.seq}",
                    group_id=unit.group_id,
                    label=unit.label,
                    count=unit.count - take,
                    origin_node=shelter.node,
                    assistance=unit.assistance,
                    modes=list(unit.modes),
                    group_earliest=unit.group_earliest,
                    phase="holding",
                    shelter_id=shelter.id,
                    departure_tick=self.tick,
                    mode=unit.mode,
                )
            )
            unit.count = take
        shelter.occupancy += take
        if unit.assistance:
            shelter.accessible_occupancy += take
        unit.phase = "arrived"
        unit.route = []
        unit.edge_id = None
        unit.origin_node = shelter.node

    def _shelter_at(self, unit: SimUnit) -> Shelter | None:
        if not unit.shelter_id:
            return None
        shelter = self.shelters.get(unit.shelter_id)
        if shelter is None or shelter.node != unit.origin_node:
            return None
        return shelter

    def _physical_capacity(self, edge_id: str) -> int:
        edge = self.index.edge(edge_id)
        if edge_id in self.world.closed:
            return 0
        factor = self.world.capacity_factors.get(edge_id, 1.0)
        per_min = self.scenario.edge_capacity_per_min.get(edge_id, edge.capacity_per_min)
        return max(0, int((per_min * (self.scenario.tick_s / 60.0) * factor) // 1))

    def _physical_shelter_room(self, shelter: Shelter) -> tuple[int, int]:
        factor = self.world.shelter_factors.get(shelter.id, 1.0)
        total = int(shelter.total_capacity * factor) - shelter.occupancy
        access = int(shelter.accessible_capacity * factor) - shelter.accessible_occupancy
        return max(0, total), max(0, min(total, access))

    def _accumulate(self) -> None:
        minutes = self.scenario.tick_s / 60.0
        for unit in self.units:
            if unit.phase == "moving" and unit.edge_id:
                edge = self.index.edge(unit.edge_id)
                weight = self.world.exposure.get(unit.edge_id, edge.base_exposure)
                self.exposure_person_min += unit.count * minutes * weight
            if unit.phase == "waiting" and unit.route and unit.departure_tick <= self.tick and unit.blocked_ticks:
                self.queue_person_min += unit.count * minutes

    def _frame(self, time_s: int, new_reports: list[str], status: str) -> Frame:
        def total(phase: str, assisted: bool | None = None) -> int:
            return sum(
                unit.count
                for unit in self.units
                if unit.phase == phase and (assisted is None or unit.assistance is assisted)
            )

        return Frame(
            tick=self.tick,
            time_s=time_s,
            arrived=total("arrived"),
            enroute=total("moving"),
            waiting=total("waiting"),
            stranded=total("stranded") + total("holding"),
            assisted_arrived=total("arrived", True),
            assisted_waiting=total("waiting", True),
            assisted_stranded=total("stranded", True) + total("holding", True),
            assisted_enroute=total("moving", True),
            population=self.initial,
            closed_edges=sorted(self.world.closed),
            edge_entries={},
            shelter_occupancy={shelter.id: shelter.occupancy for shelter in self.shelters.values()},
            shelter_accessible_occupancy={
                shelter.id: shelter.accessible_occupancy for shelter in self.shelters.values()
            },
            new_reports=new_reports,
            plan_id=self.plans[-1].id if self.plans else None,
            plan_status=status,
            notes=list(self._snapshot(time_s).review_flags),
            rescue_units=[state_of(unit, self.index) for unit in self.fleet],
            traffic_signals=list(self.signals.values()),
        )

    def _assert_conservation(self) -> None:
        have = sum(unit.count for unit in self.units)
        if have != self.initial:
            raise RuntimeError(f"Population changed from {self.initial} to {have} at tick {self.tick}")

    def result(self) -> SimulationResult:
        self._assert_conservation()
        final_frame = self.frames[-1]
        arrived = final_frame.arrived
        t90 = next((frame.time_s for frame in self.frames if frame.arrived >= 0.9 * self.initial), None)
        t95 = next((frame.time_s for frame in self.frames if frame.arrived >= 0.95 * self.initial), None)
        clearance = next((frame.time_s for frame in self.frames if frame.arrived == self.initial), None)
        assisted_initial = sum(group.count for group in self.scenario.groups if group.assistance)
        metrics = collect_metrics(
            initial=self.initial,
            arrived=arrived,
            stranded=final_frame.stranded,
            assisted_initial=assisted_initial,
            assisted_arrived=final_frame.assisted_arrived,
            exposure_person_min=self.exposure_person_min,
            queue_person_min=self.queue_person_min,
            plans=self.plans,
            replan_ms=self.replan_ms,
            time_to_90_s=t90,
            time_to_95_s=t95,
            clearance_s=clearance,
        )
        by_group = {}
        for group in self.scenario.groups:
            by_group[group.id] = {
                "arrived": sum(unit.count for unit in self.units if unit.group_id == group.id and unit.phase == "arrived"),
                "stranded": sum(
                    unit.count
                    for unit in self.units
                    if unit.group_id == group.id and unit.phase in {"stranded", "holding"}
                ),
                "waiting": sum(unit.count for unit in self.units if unit.group_id == group.id and unit.phase == "waiting"),
                "enroute": sum(unit.count for unit in self.units if unit.group_id == group.id and unit.phase == "moving"),
            }
        return SimulationResult(
            run_id=f"run-{uuid.uuid4().hex[:12]}",
            planner=self.planner_name,
            scenario_id=self.scenario.id,
            scenario_hash=self.scenario.content_hash,
            seed=self.scenario.seed,
            frames=self.frames,
            plans=self.plans,
            plan_accepted=self.plan_accepted,
            metrics=metrics,
            final={
                "by_group": by_group,
                "simulation_only": True,
                "disclaimer": (
                    "Simulated outcomes under stated assumptions. Not a prediction of injuries, "
                    "deaths, or real evacuation performance."
                ),
                "action_log": [entry.model_dump(mode="json") for entry in self.action_log],
            },
            conservation_ok=True,
        )


