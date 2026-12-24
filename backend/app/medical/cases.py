"""Medical exercises for the evidence package.

Each case sits on the quiet toy evacuation (S00) so the road graph and the
population check stay the ones already measured. Casualty counts are not part
of that population. Hospitals are synthetic nodes, not real facilities.
"""

from __future__ import annotations

from app.domain.medical import CasualtyGroup, FailureMode, Hospital, MedicalCase, MedicalIncident, MedicalResource, Severity

MEDICAL_FAMILIES = ("M01", "M02", "M03")


def _hospitals(north_beds: int, north_icu: int, south_beds: int, south_icu: int) -> list[Hospital]:
    return [
        Hospital(
            id="north_hospital",
            name="North clinic (synthetic)",
            node="S1",
            beds=north_beds,
            icu=north_icu,
            staff=4,
            equipment={"ventilator": 1},
        ),
        Hospital(
            id="south_hospital",
            name="South clinic (synthetic)",
            node="S2",
            beds=south_beds,
            icu=south_icu,
            staff=6,
            equipment={"ventilator": 2},
        ),
    ]


def m01_hospital_failure(scenario_id: str) -> MedicalCase:
    """The nearer ICU fails and is reported at once. Critical care must divert."""
    return MedicalCase(
        id=f"med-m01-{scenario_id}",
        scenario_id=scenario_id,
        hospitals=_hospitals(8, 2, 12, 4),
        resources=[
            MedicalResource(id="vent_north", kind="ventilator", hospital_id="north_hospital", quantity=2, minimum=1),
            MedicalResource(id="vent_south", kind="ventilator", hospital_id="south_hospital", quantity=2, minimum=1),
        ],
        casualties=[
            CasualtyGroup(id="critical_o", label="Critical aggregate", origin_node="O", count=3, severity=Severity.critical, needs_icu=3),
            CasualtyGroup(id="moderate_o", label="Moderate aggregate", origin_node="O", count=6, severity=Severity.moderate, needs_icu=0),
        ],
        incidents=[
            MedicalIncident(
                id="icu_north_fails",
                type="hospital_failure",
                hospital_id="north_hospital",
                effective_at_s=0,
                report_at_s=0,
                failure_mode=FailureMode.icu,
                icu_factor=0,
                note="Synthetic ICU failure reported at the start. Not a live hospital status.",
            )
        ],
        assumptions=[
            "North clinic is the shorter vehicle path and the nominal hospital.",
            "Its ICU is reported failed, so critical aggregates cannot be placed there.",
            "Bed counts are scenario assumptions.",
        ],
    )


def m02_bed_shortage(scenario_id: str) -> MedicalCase:
    """Open beds are fewer than the casualty aggregate. The excess stays unmet."""
    return MedicalCase(
        id=f"med-m02-{scenario_id}",
        scenario_id=scenario_id,
        hospitals=_hospitals(3, 1, 3, 1),
        resources=[
            MedicalResource(id="vent_north", kind="ventilator", hospital_id="north_hospital", quantity=1, minimum=1),
            MedicalResource(id="vent_south", kind="ventilator", hospital_id="south_hospital", quantity=1, minimum=1),
        ],
        casualties=[
            CasualtyGroup(id="moderate_o", label="Moderate aggregate", origin_node="O", count=10, severity=Severity.moderate, needs_icu=0),
        ],
        assumptions=[
            "Six open beds and ten people. The model must not assign the extra four.",
            "No hospital failure is reported in this exercise.",
        ],
    )


def m03_mass_casualty(scenario_id: str) -> MedicalCase:
    """A reported surge adds people on top of the base aggregate."""
    return MedicalCase(
        id=f"med-m03-{scenario_id}",
        scenario_id=scenario_id,
        hospitals=_hospitals(8, 2, 12, 4),
        resources=[
            MedicalResource(id="blood_north", kind="blood_unit", hospital_id="north_hospital", quantity=6, minimum=1),
            MedicalResource(id="blood_south", kind="blood_unit", hospital_id="south_hospital", quantity=0, minimum=4),
        ],
        casualties=[
            CasualtyGroup(id="moderate_o", label="Moderate aggregate", origin_node="O", count=4, severity=Severity.moderate, needs_icu=0),
        ],
        incidents=[
            MedicalIncident(
                id="surge_reported",
                type="casualty_surge",
                casualty_group_id="moderate_o",
                effective_at_s=0,
                report_at_s=0,
                extra_count=24,
                note="Synthetic surge reported at once. Not a count of real injuries.",
            ),
            MedicalIncident(
                id="blood_short",
                type="resource_shortage",
                hospital_id="south_hospital",
                resource_id="blood_south",
                effective_at_s=0,
                report_at_s=0,
                note="Synthetic stock below its scenario minimum. The suggestion is not a shipment.",
            ),
        ],
        assumptions=[
            "Base aggregate is 4. The reported surge adds 24. Open beds are 20.",
            "The blood-unit row is a shortage alert, not an executed transfer.",
        ],
    )


def medical_case_for(family: str, scenario_id: str) -> MedicalCase | None:
    builders = {
        "M01": m01_hospital_failure,
        "M02": m02_bed_shortage,
        "M03": m03_mass_casualty,
    }
    builder = builders.get(family)
    if builder is None:
        return None
    return builder(scenario_id)
