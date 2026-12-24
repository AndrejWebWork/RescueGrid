"""Balkan catalogue stays synthetic and specialty routing can cross a border."""

from app.domain.observations import build_snapshot
from app.ingestion.balkan import build_balkan_network, build_balkan_scenario
from app.medical.balkan_catalog import balkan_case, balkan_hospitals
from app.medical.service import plan_with_medical
from app.planners.interface import PlanRequest
from app.simulation.medical import run_medical


REQUIRED_COUNTRIES = {
    "North Macedonia",
    "Serbia",
    "Bulgaria",
    "Greece",
    "Albania",
    "Kosovo",
    "Montenegro",
    "Bosnia and Herzegovina",
    "Croatia",
    "Slovenia",
    "Romania",
}


def test_catalogue_is_a_labeled_research_estimate():
    rows = balkan_hospitals()
    assert 40 <= len(rows) <= 70
    assert REQUIRED_COUNTRIES <= {row.country for row in rows}
    assert all(row.verification_label == "scenario_only_synthetic" for row in rows)
    assert all("not a live inventory" in row.note for row in rows)
    assert all(row.specialties for row in rows)


def test_burn_aggregate_leaves_a_failed_skopje_stand_in_for_a_specialty_match():
    scenario = build_balkan_scenario()
    network = build_balkan_network()
    case = balkan_case(scenario.id)
    request = PlanRequest(
        scenario=scenario,
        network=network,
        units=[],
        snapshot=build_snapshot(scenario, [], 0, 0),
    )
    evacuation, medical = plan_with_medical("ahea", request, case, scenario)
    assert evacuation.validation is not None and evacuation.validation.valid
    burns = [row for row in medical.assignments if row.group_id == "bitola_burns"]
    assert burns
    assert all(row.hospital_id != "skopje_clinical" for row in burns)
    assert all(row.matched_specialty == "Burns" for row in burns)
    assert all(row.cross_border for row in burns)
    assert all("Cross-border" in row.reason for row in burns)
    assert any(point.name == "cross_border_people" and point.value >= 6 for point in medical.metrics)
    again = run_medical(network, scenario, case, {})
    assert [(row.hospital_id, row.count) for row in again.assignments] == [(row.hospital_id, row.count) for row in medical.assignments]
