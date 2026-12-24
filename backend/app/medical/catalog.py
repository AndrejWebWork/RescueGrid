"""Synthetic hospital catalogs. Not a directory of real facilities."""

from __future__ import annotations

from app.domain.medical import CasualtyGroup, FailureMode, Hospital, MedicalCase, MedicalIncident, MedicalResource, Severity


def toy_medical(scenario_id: str) -> MedicalCase:
    return MedicalCase(
        id=f"med-{scenario_id}",
        scenario_id=scenario_id,
        hospitals=[
            Hospital(id="north_hospital", name="North clinic (synthetic)", node="S1", beds=8, icu=2, staff=4, equipment={"ventilator": 1}),
            Hospital(id="south_hospital", name="South clinic (synthetic)", node="S2", beds=12, icu=4, staff=6, equipment={"ventilator": 2}),
        ],
        resources=[
            MedicalResource(id="vent_north", kind="ventilator", hospital_id="north_hospital", quantity=1, minimum=1),
            MedicalResource(id="vent_south", kind="ventilator", hospital_id="south_hospital", quantity=4, minimum=1),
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
                note="Synthetic ICU failure. Critical aggregates must use another hospital.",
            ),
            MedicalIncident(
                id="vent_north_out",
                type="resource_shortage",
                hospital_id="north_hospital",
                resource_id="vent_north",
                effective_at_s=0,
                report_at_s=0,
                note="Synthetic stock-out used only to raise a shortage alert.",
            ),
        ],
        assumptions=[
            "Toy hospitals sit on the shelter nodes. They are not real clinics.",
            "Casualty groups are aggregates. No person-level record is stored.",
        ],
    )


def skopje_medical(scenario_id: str) -> MedicalCase:
    return MedicalCase(
        id=f"med-{scenario_id}",
        scenario_id=scenario_id,
        hospitals=[
            Hospital(id="city_hospital", name="City hospital node (synthetic)", node="hospital", beds=80, icu=6, staff=30, equipment={"ventilator": 4}),
            Hospital(id="university_clinic", name="Campus clinic (synthetic)", node="university", beds=50, icu=4, staff=18, equipment={"ventilator": 2}),
            Hospital(id="karpos_clinic", name="Karpos clinic (synthetic)", node="karpos3", beds=30, icu=1, staff=10, equipment={"ventilator": 0}),
        ],
        resources=[
            MedicalResource(id="vent_city", kind="ventilator", hospital_id="city_hospital", quantity=4, minimum=2),
            MedicalResource(id="vent_campus", kind="ventilator", hospital_id="university_clinic", quantity=6, minimum=1),
            MedicalResource(id="blood_karpos", kind="blood_unit", hospital_id="karpos_clinic", quantity=2, minimum=4),
        ],
        casualties=[
            CasualtyGroup(id="centar_critical", label="Centar critical aggregate", origin_node="macedonia", count=4, severity=Severity.critical, needs_icu=4),
            CasualtyGroup(id="debar_moderate", label="Debar moderate aggregate", origin_node="debar", count=12, severity=Severity.moderate, needs_icu=0),
        ],
        incidents=[
            MedicalIncident(
                id="city_icu_fails",
                type="hospital_failure",
                hospital_id="city_hospital",
                effective_at_s=180,
                report_at_s=240,
                failure_mode=FailureMode.icu,
                icu_factor=0,
                note="Reported after the physical ICU loss. Critical care is diverted in the model.",
            )
        ],
        assumptions=[
            "Names are tied to schematic nodes, not to operating hospitals in Skopje.",
            "Bed and ICU counts are scenario assumptions.",
        ],
    )


def case_for(scenario_id: str, network_id: str) -> MedicalCase | None:
    if network_id == "balkan-corridors":
        from app.medical.balkan_catalog import balkan_case

        return balkan_case(scenario_id)
    if network_id == "skopje-centar":
        return skopje_medical(scenario_id)
    if network_id == "skopje-osm":
        from app.ingestion.city import city_medical
        from app.store import get_store

        network = get_store().networks.get(network_id)
        if network is None:
            return None
        return city_medical(scenario_id, network)
    return None
