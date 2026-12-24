"""Deterministic incident queue.

Events are ordered by time, then by kind (the physical effect before the
report at the same second), then by incident id. The same incident list and
the same injections produce the same sequence.
"""

from __future__ import annotations

from app.domain.models import Incident


class EventQueue:
    def __init__(self, incidents: list[Incident] | None = None) -> None:
        self._pending: list[tuple[int, int, str, str, Incident]] = []
        self._keys: set[tuple[str, str]] = set()
        for incident in incidents or []:
            self.add(incident)

    def add(self, incident: Incident) -> None:
        for kind, when, rank in (
            ("effective", incident.effective_at_s, 0),
            ("report", incident.report_at_s, 1),
        ):
            key = (incident.id, kind)
            if key in self._keys:
                continue
            self._keys.add(key)
            self._pending.append((when, rank, incident.id, kind, incident))
        self._pending.sort(key=lambda item: (item[0], item[1], item[2]))

    def withdraw(self, incident_id: str) -> bool:
        before = len(self._pending)
        self._pending = [item for item in self._pending if item[2] != incident_id]
        self._keys = {key for key in self._keys if key[0] != incident_id}
        return len(self._pending) < before

    def pop_due(self, time_s: int) -> list[tuple[str, Incident]]:
        due = [item for item in self._pending if item[0] <= time_s]
        self._pending = [item for item in self._pending if item[0] > time_s]
        return [(item[3], item[4]) for item in due]

    def __len__(self) -> int:
        return len(self._pending)
