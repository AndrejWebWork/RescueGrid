from app.ingestion.city import CITY_TITLES
from app.ingestion.population import CITY_POPULATION, EXERCISE_PEOPLE, MUNICIPALITIES, census_sample, exercise_sample
from app.medical.skopje_facilities import skopje_hospitals


def test_census_sample_keeps_the_municipal_total_and_shares():
    sample = census_sample(0.01)
    assert sum(sample.values()) == round(CITY_POPULATION * 0.01)
    assert set(sample) == {row[0] for row in MUNICIPALITIES}
    # Aerodrom is the largest municipality, Shuto Orizari the smallest.
    assert sample["aerodrom"] > sample["suto"]
    assert sample["centar"] > 0
    full = exercise_sample()
    assert sum(full.values()) == CITY_POPULATION == EXERCISE_PEOPLE
    assert full["aerodrom"] == 77_735
    assert full["karpos"] == 63_760
    assert full["cair"] == 62_586
    assert full["suto"] == 25_726


def test_city_titles_are_situations_rather_than_codes():
    assert len(CITY_TITLES) == 8
    assert all(not title.startswith("S0") and "C01" not in title for title in CITY_TITLES)
    assert "Земјотрес во Центар – оштетени мостови" in CITY_TITLES


def test_named_skopje_hospitals_keep_published_figures_approximate():
    rows = skopje_hospitals([])
    by_id = {row.id: row for row in rows}
    required = {
        "mother-teresa",
        "eight-september",
        "st-naum",
        "acibadem-sistina",
        "zan-mitrev",
        "remedika",
    }
    assert required <= set(by_id)
    assert by_id["acibadem-sistina"].beds == 339
    assert by_id["acibadem-sistina"].beds_published is True
    assert by_id["remedika"].beds == 56
    assert by_id["remedika"].icu == 10
    assert by_id["eight-september"].beds == 500
    assert by_id["zan-mitrev"].beds == 120
    assert by_id["mother-teresa"].beds_published is False
    assert by_id["st-naum"].beds_published is False
    assert all(row.verification_label == "scenario_only_synthetic" for row in rows)
    assert all("not operational capacity" in row.note for row in rows)
    assert all(row.capacity_source for row in rows)
    assert by_id["mother-teresa"].ownership == "public"
    assert by_id["acibadem-sistina"].ownership == "private"
