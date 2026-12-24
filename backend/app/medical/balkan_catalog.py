"""Research stand-ins for larger Balkan centres.

Names point at the public role of a city hospital. Every bed, ICU, theatre and
helicopter flag is a round synthetic estimate. Nothing here is an operational
capacity, a live status, or a clinical directory.
"""

from __future__ import annotations

from app.domain.medical import (
    CasualtyGroup,
    FailureMode,
    Hospital,
    HospitalSpecialty,
    HospitalStatus,
    InjuryType,
    MedicalCase,
    MedicalIncident,
    MedicalResource,
    Readiness,
    Severity,
    Specialty,
)
from app.ingestion.balkan import CITIES

NOTE = (
    "Research stand-in. The name marks a public hospital role in that city. "
    "Coordinates are the rounded city centre. Beds, ICU, theatres, trauma level "
    "and the helicopter flag are rough synthetic estimates, not a live inventory "
    "and not a statement that the building can receive patients."
)

# id, city_id, role, level, helicopter, beds, icu, theatres, readiness, specialties (name, beds)
ROWS: list[tuple] = [
    ("skopje_clinical", "skopje", "clinical and trauma centre", "I", True, 700, 48, 16, "functional", [("Trauma", 180), ("Burns", 24), ("Cardiac", 60), ("ICU", 48)]),
    ("skopje_pediatric", "skopje", "pediatric clinic", "II", False, 180, 12, 4, "functional", [("Pediatric", 80), ("General", 60)]),
    ("bitola_general", "bitola", "general hospital", "III", False, 220, 8, 4, "functional", [("General", 140), ("Trauma", 40)]),
    ("kumanovo_general", "kumanovo", "general hospital", "III", False, 160, 6, 3, "functional", [("General", 120)]),
    ("tetovo_general", "tetovo", "general hospital", "III", False, 180, 6, 3, "functional", [("General", 120), ("Pediatric", 20)]),
    ("ohrid_general", "ohrid", "general hospital", "III", False, 140, 6, 3, "functional", [("General", 100)]),
    ("stip_general", "stip", "general hospital", "III", False, 160, 6, 3, "functional", [("General", 110)]),
    ("strumica_general", "strumica", "general hospital", "III", False, 100, 4, 2, "functional", [("General", 80)]),
    ("gevgelija_general", "gevgelija", "general hospital", "III", False, 80, 4, 2, "functional", [("General", 60)]),
    ("belgrade_trauma", "belgrade", "trauma centre", "I", True, 900, 70, 20, "functional", [("Trauma", 220), ("ICU", 70), ("Burns", 30)]),
    ("belgrade_cardiac", "belgrade", "cardiac centre", "I", True, 320, 24, 8, "functional", [("Cardiac", 140), ("ICU", 24)]),
    ("belgrade_pediatric", "belgrade", "pediatric hospital", "II", False, 240, 16, 6, "functional", [("Pediatric", 120)]),
    ("nis_trauma", "nis", "clinical centre", "II", True, 500, 24, 10, "functional", [("Trauma", 100), ("General", 180), ("Burns", 12)]),
    ("novi_sad_clinical", "novi_sad", "clinical centre", "II", True, 480, 20, 10, "functional", [("General", 200), ("Cardiac", 40), ("Trauma", 60)]),
    ("kragujevac_clinical", "kragujevac", "clinical centre", "II", False, 400, 16, 8, "functional", [("General", 180), ("Trauma", 50)]),
    ("subotica_general", "subotica", "general hospital", "III", False, 200, 8, 4, "functional", [("General", 140)]),
    ("sofia_trauma", "sofia", "trauma and emergency centre", "I", True, 800, 56, 18, "functional", [("Trauma", 200), ("ICU", 56), ("Burns", 28)]),
    ("sofia_cardiac", "sofia", "cardiac hospital", "I", False, 280, 20, 8, "functional", [("Cardiac", 120), ("ICU", 20)]),
    ("plovdiv_clinical", "plovdiv", "clinical hospital", "II", True, 520, 24, 10, "functional", [("Trauma", 80), ("General", 180), ("Burns", 16)]),
    ("varna_clinical", "varna", "clinical hospital", "II", True, 460, 20, 8, "functional", [("General", 180), ("Trauma", 60), ("Stroke", 20)]),
    ("blagoevgrad_general", "blagoevgrad", "general hospital", "III", False, 180, 6, 3, "functional", [("General", 120)]),
    ("thessaloniki_trauma", "thessaloniki", "trauma and burns centre", "I", True, 640, 40, 14, "functional", [("Trauma", 160), ("Burns", 36), ("ICU", 40)]),
    ("thessaloniki_pediatric", "thessaloniki", "pediatric hospital", "II", False, 200, 12, 5, "functional", [("Pediatric", 90)]),
    ("athens_trauma", "athens", "trauma centre", "I", True, 900, 64, 18, "functional", [("Trauma", 200), ("ICU", 64), ("Burns", 20)]),
    ("athens_burns", "athens", "burns unit", "I", False, 160, 16, 4, "functional", [("Burns", 40), ("ICU", 16)]),
    ("kozani_general", "kozani", "general hospital", "III", False, 180, 6, 3, "functional", [("General", 120), ("Trauma", 20)]),
    ("tirana_trauma", "tirana", "trauma centre", "II", True, 500, 24, 10, "functional", [("Trauma", 120), ("General", 160), ("ICU", 24)]),
    ("tirana_pediatric", "tirana", "pediatric hospital", "II", False, 160, 8, 3, "functional", [("Pediatric", 70)]),
    ("durres_general", "durres", "general hospital", "III", False, 140, 4, 2, "functional", [("General", 100)]),
    ("korca_general", "korca", "general hospital", "III", False, 120, 4, 2, "functional", [("General", 90)]),
    ("pristina_clinical", "pristina", "clinical centre", "II", True, 420, 18, 8, "functional", [("Trauma", 80), ("General", 160), ("Cardiac", 30)]),
    ("prizren_general", "prizren", "general hospital", "III", False, 140, 4, 2, "functional", [("General", 100)]),
    ("podgorica_clinical", "podgorica", "clinical centre", "II", True, 360, 14, 6, "functional", [("Trauma", 60), ("General", 140), ("ICU", 14)]),
    ("sarajevo_clinical", "sarajevo", "clinical centre", "II", True, 520, 22, 10, "functional", [("Trauma", 90), ("General", 180), ("Burns", 12), ("Cardiac", 30)]),
    ("sarajevo_pediatric", "sarajevo", "pediatric clinic", "II", False, 120, 6, 2, "functional", [("Pediatric", 50)]),
    ("banja_luka_clinical", "banja_luka", "clinical centre", "II", False, 400, 16, 8, "functional", [("General", 160), ("Trauma", 50), ("Cardiac", 24)]),
    ("mostar_general", "mostar", "general hospital", "III", False, 180, 6, 3, "functional", [("General", 120)]),
    ("zagreb_trauma", "zagreb", "trauma and burns centre", "I", True, 780, 50, 16, "functional", [("Trauma", 180), ("Burns", 30), ("ICU", 50)]),
    ("zagreb_cardiac", "zagreb", "cardiac hospital", "I", False, 260, 18, 8, "functional", [("Cardiac", 110), ("ICU", 18)]),
    ("split_clinical", "split", "clinical hospital", "II", True, 400, 16, 8, "functional", [("Trauma", 70), ("General", 150)]),
    ("rijeka_clinical", "rijeka", "clinical hospital", "II", False, 360, 14, 6, "functional", [("General", 150), ("Cardiac", 30), ("Stroke", 16)]),
    ("osijek_clinical", "osijek", "clinical hospital", "II", False, 340, 12, 6, "functional", [("General", 150), ("Trauma", 40)]),
    ("ljubljana_clinical", "ljubljana", "clinical centre", "I", True, 700, 40, 14, "functional", [("Trauma", 140), ("Cardiac", 50), ("ICU", 40), ("Burns", 16)]),
    ("maribor_clinical", "maribor", "clinical centre", "II", False, 380, 14, 6, "functional", [("General", 160), ("Trauma", 40)]),
    ("bucharest_trauma", "bucharest", "trauma centre", "I", True, 900, 60, 18, "functional", [("Trauma", 200), ("Burns", 24), ("ICU", 60)]),
    ("bucharest_cardiac", "bucharest", "cardiac centre", "I", False, 300, 20, 8, "functional", [("Cardiac", 120), ("ICU", 20)]),
    ("timisoara_clinical", "timisoara", "clinical hospital", "II", True, 420, 16, 8, "functional", [("Trauma", 70), ("General", 160)]),
    ("craiova_clinical", "craiova", "clinical hospital", "II", False, 380, 14, 6, "functional", [("General", 160), ("Trauma", 40), ("Stroke", 16)]),
    ("skopje_stroke", "skopje", "stroke unit", "II", False, 80, 8, 1, "partial", [("Stroke", 24), ("ICU", 8)]),
    ("nis_burns", "nis", "burns unit", "II", False, 60, 6, 1, "functional", [("Burns", 16)]),
    ("plovdiv_pediatric", "plovdiv", "pediatric clinic", "II", False, 120, 6, 2, "functional", [("Pediatric", 50)]),
    ("athens_pediatric", "athens", "pediatric hospital", "I", True, 260, 18, 6, "functional", [("Pediatric", 120), ("ICU", 18)]),
    ("sofia_stroke", "sofia", "stroke centre", "II", False, 90, 10, 2, "functional", [("Stroke", 30), ("ICU", 10)]),
    ("belgrade_stroke", "belgrade", "stroke centre", "II", False, 100, 10, 2, "functional", [("Stroke", 36)]),
]


def _status(readiness: str) -> HospitalStatus:
    if readiness == "nonfunctional":
        return HospitalStatus.closed
    if readiness == "partial":
        return HospitalStatus.degraded
    return HospitalStatus.open


def balkan_hospitals() -> list[Hospital]:
    cities = {city_id: (name, country, lon, lat) for city_id, name, country, lon, lat in CITIES}
    rows = []
    for hospital_id, city_id, role, level, helicopter, beds, icu, theatres, readiness, specialties in ROWS:
        city, country, lon, lat = cities[city_id]
        rows.append(
            Hospital(
                id=hospital_id,
                name=f"{city} {role} (research stand-in)",
                node=city_id,
                city=city,
                country=country,
                lon=lon,
                lat=lat,
                beds=beds,
                icu=icu,
                staff=max(20, beds // 5),
                theatres=theatres,
                trauma_level=level,
                helicopter=helicopter,
                readiness=Readiness(readiness),
                status=_status(readiness),
                specialties=[
                    HospitalSpecialty(specialty=Specialty(name), beds=spec_beds, icu=icu if name == "ICU" else 0, theatres=max(1, spec_beds // 40))
                    for name, spec_beds in specialties
                ],
                note=NOTE,
            )
        )
    return rows


def balkan_case(scenario_id: str) -> MedicalCase:
    """Burns in Bitola and trauma in Gevgelija after the Skopje stand-in is reported down."""
    return MedicalCase(
        id=f"med-balkan-{scenario_id}",
        scenario_id=scenario_id,
        hospitals=balkan_hospitals(),
        resources=[
            MedicalResource(id="vent_skopje", kind="ventilator", hospital_id="skopje_clinical", quantity=12, minimum=8),
            MedicalResource(id="vent_thessaloniki", kind="ventilator", hospital_id="thessaloniki_trauma", quantity=10, minimum=4),
        ],
        casualties=[
            CasualtyGroup(
                id="bitola_burns",
                label="Bitola burn aggregate",
                origin_node="bitola",
                count=6,
                severity=Severity.critical,
                injury_type=InjuryType.burns,
                needs_icu=4,
            ),
            CasualtyGroup(
                id="gevgelija_trauma",
                label="Gevgelija trauma aggregate",
                origin_node="gevgelija",
                count=8,
                severity=Severity.severe,
                injury_type=InjuryType.trauma,
                needs_icu=0,
            ),
        ],
        incidents=[
            MedicalIncident(
                id="skopje_clinical_down",
                type="hospital_failure",
                hospital_id="skopje_clinical",
                effective_at_s=0,
                report_at_s=0,
                failure_mode=FailureMode.access,
                bed_factor=0,
                note="The Skopje stand-in is reported nonfunctional. Other Balkan centres stay in the model.",
            )
        ],
        assumptions=[
            "Hospital rows are research stand-ins with rough round estimates.",
            "A reported failure removes that centre. Routing may then cross a border.",
            "Helicopter flags do not create a flight. Corridor time is the clock.",
            "No person-level record is stored.",
        ],
    )
