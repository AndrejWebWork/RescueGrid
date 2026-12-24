"""Named Skopje hospitals for the research exercise.

Coordinates prefer an OpenStreetMap amenity=hospital hit. Bed figures are copied
only from a public page and stay labeled approximate. A missing public bed
total is left unpublished rather than invented. Nothing here is a live bed board.
"""

from __future__ import annotations

import json
from pathlib import Path

from app.domain.medical import Hospital, HospitalSpecialty, Specialty

# id, display name, ownership, specialties, beds or None, icu, fallback lon/lat,
# capacity source, note, OSM name tokens
_Row = tuple

CURATED: tuple[tuple, ...] = (
    (
        "mother-teresa",
        'Универзитетски клиники „Мајка Тереза“',
        "public",
        [Specialty.trauma, Specialty.general, Specialty.icu, Specialty.cardiac, Specialty.pediatric],
        None,
        0,
        21.4215,
        41.9868,
        "OpenStreetMap name and location. A single current bed total for the campus was not used.",
        "Campus of university clinics. Bed and ICU figures are not a live census and are not operational capacity.",
        ("клинички центар мајка", "clinical center mother", "универзитетски клиники"),
    ),
    (
        "eight-september",
        "Градска општа болница „8 Септември“",
        "public",
        [Specialty.general, Specialty.trauma, Specialty.cardiac],
        500,
        0,
        21.3975,
        42.0012,
        "https://bolnica.org.mk/?lang=MK&page_id=92 — the hospital's own history page says the original inpatient capacity was about 500 beds.",
        "About 500 is the published original design capacity, not a current operational census.",
        ("8 септември", "8-ми септември", "8ми септември", "8th september", "осми септември"),
    ),
    (
        "st-naum",
        "Универзитетска клиника за хируршки болести „Св. Наум Охридски“",
        "public",
        [Specialty.trauma, Specialty.general],
        None,
        0,
        21.4238,
        41.9894,
        "The clinic is on the Mother Teresa clinical campus. OpenStreetMap has no separate amenity=hospital node, so the pin is that campus.",
        "Public university surgical clinic. Beds are unpublished in this catalog.",
        ("наум охридски", "naum ohridski", "naum of ohrid"),
    ),
    (
        "acibadem-sistina",
        "Acibadem Sistina",
        "private",
        [Specialty.general, Specialty.cardiac, Specialty.trauma, Specialty.pediatric, Specialty.icu],
        339,
        11,
        21.3775,
        42.0018,
        "https://www.acibadem.com.tr/en/hospital/acibadem-sistina-hospital/ — 339 beds. The same page's capacity line says 11 intensive-care beds; the body also lists separate ICU units.",
        "Private hospital. 339 beds and the page's headline intensive-care figure are approximate published capacity, not a live board.",
        ("систина", "sistina"),
    ),
    (
        "zan-mitrev",
        "Zan Mitrev Clinic",
        "private",
        [Specialty.cardiac, Specialty.general, Specialty.icu],
        120,
        0,
        21.4520,
        41.9905,
        "Telma, 26 February 2020: the clinic started with 12 beds and the count was described as ten times larger.",
        "About 120 beds is that 2020 description (12 × 10), not a current census. ICU count was not stated.",
        ("жан митрев", "zan mitrev", "жан-митрев"),
    ),
    (
        "remedika",
        "Remedika",
        "private",
        [Specialty.general, Specialty.trauma, Specialty.icu],
        56,
        10,
        21.4705,
        42.0088,
        "https://remedika.com.mk/za-bolnicata/ — 56 beds and an intensive-care unit of 10 beds.",
        "Private general hospital. Figures are the hospital's published capacity, not a live board.",
        ("ремедика", "ре-медика", "remedika", "re-medika"),
    ),
    (
        "kozle",
        "Институт за белодробни заболувања кај децата Козле",
        "public",
        [Specialty.pediatric, Specialty.general],
        None,
        0,
        21.4120,
        41.9940,
        "OpenStreetMap name and location. A current bed total was not used.",
        "Public pediatric respiratory institute. Beds are unpublished in this catalog.",
        ("козле", "kozle"),
    ),
)


def _match(name: str, tokens: tuple[str, ...]) -> bool:
    folded = name.casefold()
    return any(token in folded for token in tokens)


def load_osm_hospitals(path: Path | None) -> list[dict]:
    if path is None or not path.is_file():
        return []
    payload = json.loads(path.read_text(encoding="utf-8"))
    return [row for row in payload if isinstance(row, dict)]


def skopje_hospitals(osm_rows: list[dict] | None = None) -> list[Hospital]:
    rows = osm_rows or []
    consumed: set[int] = set()
    hospitals: list[Hospital] = []
    for spec in CURATED:
        ident, name, ownership, specialties, beds, icu, lon, lat, source, note, tokens = spec
        best: tuple[int, dict, str] | None = None
        best_rank = (-1, -1)
        for index, row in enumerate(rows):
            label = " ".join(str(row.get(key) or "") for key in ("name", "name_en", "name_mk"))
            if index in consumed or not _match(label, tokens):
                continue
            folded = label.casefold()
            rank = (
                1 if any(word in folded for word in ("болница", "hospital", "клинички центар", "clinical center")) else 0,
                len(label),
            )
            if best is None or rank > best_rank:
                best = (index, row, label)
                best_rank = rank
        if best is not None:
            index, row, _label = best
            if row.get("lon") is not None and row.get("lat") is not None:
                lon = float(row["lon"])
                lat = float(row["lat"])
            consumed.add(index)
        published = beds is not None
        hospitals.append(_hospital(ident, name, ownership, specialties, beds or 0, icu, lon, lat, source, note, published))
    for index, row in enumerate(rows):
        if index in consumed:
            continue
        label = str(row.get("name") or row.get("name_mk") or row.get("name_en") or "").strip()
        if not label or row.get("lon") is None or row.get("lat") is None:
            continue
        folded = label.casefold()
        if any(skip in folded for skip in ("ветеринар", "veterinary", "стоматолог", "dental")):
            continue
        if " " not in label and len(label) < 12:
            continue
        hospitals.append(
            _hospital(
                "osm-" + str(index),
                label,
                "unspecified",
                [Specialty.general],
                0,
                0,
                float(row["lon"]),
                float(row["lat"]),
                "OpenStreetMap amenity=hospital. Bed count was not taken from a public capacity page.",
                "Named from OpenStreetMap. Beds are unpublished here. Not a live facility status.",
                False,
            )
        )
    return hospitals


def _hospital(
    ident: str,
    name: str,
    ownership: str,
    specialties: list[Specialty],
    beds: int,
    icu: int,
    lon: float,
    lat: float,
    source: str,
    note: str,
    published: bool,
) -> Hospital:
    lead_beds = beds if published else 0
    listed = [
        HospitalSpecialty(specialty=item, beds=lead_beds if item == Specialty.general or (Specialty.general not in specialties and item == specialties[0]) else 0, icu=icu if item == Specialty.icu else 0)
        for item in specialties
    ]
    # Keep the published total on exactly one specialty so routing does not multiply it.
    if published and listed and all(item.beds == 0 for item in listed):
        listed[0] = listed[0].model_copy(update={"beds": beds})
    return Hospital(
        id=ident,
        name=name,
        node="",
        beds=beds if published else 0,
        icu=icu if published or icu else 0,
        staff=0,
        city="Skopje",
        country="North Macedonia",
        lon=lon,
        lat=lat,
        ownership=ownership,  # type: ignore[arg-type]
        beds_published=published,
        capacity_source=source,
        specialties=listed,
        note=(
            f"{note} Approximate research figure only. "
            "This is not operational capacity and not a statement that the hospital can receive patients."
        ),
    )
