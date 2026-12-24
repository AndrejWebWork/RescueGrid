"""Shortage detection and redistribution suggestions. Suggestions are not transfers."""

from __future__ import annotations

from app.domain.medical import MedicalResource, MedicalTransfer, ResourceAlert
from app.medical.status import MedicalWorld


def alerts(world: MedicalWorld) -> list[ResourceAlert]:
    found = []
    for stock in world.resources.values():
        if stock.quantity < stock.minimum:
            found.append(
                ResourceAlert(
                    resource_id=stock.id,
                    hospital_id=stock.hospital_id,
                    kind=stock.kind,
                    on_hand=stock.quantity,
                    minimum=stock.minimum,
                    shortfall=stock.minimum - stock.quantity,
                )
            )
    return found


def suggestions(world: MedicalWorld, found: list[ResourceAlert]) -> list[MedicalTransfer]:
    by_kind: dict[str, list[MedicalResource]] = {}
    for stock in world.resources.values():
        by_kind.setdefault(stock.kind, []).append(stock)
    rows = []
    for alert in found:
        donors = [
            stock
            for stock in by_kind.get(alert.kind, [])
            if stock.hospital_id != alert.hospital_id and stock.quantity - stock.minimum > 0
        ]
        donors.sort(key=lambda stock: (-(stock.quantity - stock.minimum), stock.hospital_id))
        need = alert.shortfall
        for donor in donors:
            if need <= 0:
                break
            spare = donor.quantity - donor.minimum
            move = min(spare, need)
            rows.append(
                MedicalTransfer(
                    id=f"suggest-{donor.id}-to-{alert.hospital_id}",
                    from_hospital=donor.hospital_id,
                    to_hospital=alert.hospital_id,
                    resource_id=donor.id,
                    count=move,
                    reason=f"Suggested shift of synthetic {alert.kind}. Not a dispatch.",
                    suggestion=True,
                )
            )
            need -= move
    return rows
