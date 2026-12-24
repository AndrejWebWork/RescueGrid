"""Injury type to specialty. This is a scenario rule, not a triage protocol."""

from __future__ import annotations

from app.domain.medical import Hospital, InjuryType, Specialty

# A casualty is eligible for a hospital that still has beds in one of these specialties.
REQUIRED: dict[InjuryType, set[Specialty]] = {
    InjuryType.trauma: {Specialty.trauma},
    InjuryType.burns: {Specialty.burns},
    InjuryType.pediatric: {Specialty.pediatric},
    InjuryType.cardiac: {Specialty.cardiac},
    InjuryType.respiratory: {Specialty.icu, Specialty.general},
    InjuryType.stroke: {Specialty.stroke},
    InjuryType.general: {Specialty.general},
    InjuryType.mass_casualty: {Specialty.trauma, Specialty.general},
}


def matched_specialty(hospital: Hospital, injury: InjuryType, specialty_left: dict[tuple[str, Specialty], int], *, ignore_capacity: bool) -> Specialty | None:
    """Return the specialty used, or None when the hospital cannot cover the injury.

    A hospital with an empty specialty list is a legacy local clinic and covers
    every injury. Balkan catalogue rows list specialties and do not.
    """
    needed = REQUIRED[injury]
    if not hospital.specialties:
        return Specialty.general
    for item in hospital.specialties:
        if item.specialty not in needed:
            continue
        if ignore_capacity or specialty_left.get((hospital.id, item.specialty), 0) > 0:
            return item.specialty
    return None
