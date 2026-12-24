"""Resident population for the City of Skopje, and a synthetic exercise sample.

The census figures are the resident population of the ten municipalities that
form the City of Skopje. They are not household locations. The city exercise
uses these published counts directly.
"""

from __future__ import annotations

# State Statistical Office, Census of Population, Households and Dwellings, 2021.
# Release 2.1.22.10, 30 March 2022. Table T-01, resident population.
# https://www.stat.gov.mk/pdf/2022/2.1.22.10-mk-en.pdf
CENSUS_SOURCE = (
    "State Statistical Office of North Macedonia, Census 2021, release 2.1.22.10 "
    "(30 March 2022), table T-01, resident population of the City of Skopje."
)
CENSUS_DATE = "2021-09-05"
CITY_POPULATION = 526_502
EXERCISE_PEOPLE = CITY_POPULATION

# id, English name, Macedonian name, resident population, representative lon, lat
MUNICIPALITIES: tuple[tuple[str, str, str, int, float, float], ...] = (
    ("aerodrom", "Aerodrom", "Аеродром", 77_735, 21.4735, 41.9838),
    ("butel", "Butel", "Бутел", 37_968, 21.4475, 42.0315),
    ("gazi-baba", "Gazi Baba", "Гази Баба", 69_626, 21.4680, 42.0155),
    ("gjorce", "Gjorce Petrov", "Ѓорче Петров", 44_844, 21.3535, 42.0065),
    ("karpos", "Karpos", "Карпош", 63_760, 21.3915, 42.0025),
    ("kisela", "Kisela Voda", "Кисела Вода", 61_965, 21.4420, 41.9785),
    ("saraj", "Saraj", "Сарај", 38_399, 21.3280, 41.9985),
    ("centar", "Centar", "Центар", 43_893, 21.4316, 41.9956),
    ("cair", "Chair", "Чаир", 62_586, 21.4455, 42.0110),
    ("suto", "Shuto Orizari", "Шуто Оризари", 25_726, 21.4255, 42.0385),
)

assert sum(row[3] for row in MUNICIPALITIES) == CITY_POPULATION


def allocate(total: int, weights: dict[str, int]) -> dict[str, int]:
    """Largest-remainder apportionment. The values sum to `total`."""
    base = sum(weights.values())
    if total < 0 or base <= 0:
        raise ValueError("Allocation needs a non-negative total and positive weights")
    raw = {key: total * weight / base for key, weight in weights.items()}
    floors = {key: int(value) for key, value in raw.items()}
    remaining = total - sum(floors.values())
    order = sorted(weights, key=lambda key: (raw[key] - floors[key], weights[key]), reverse=True)
    for key in order[:remaining]:
        floors[key] += 1
    return floors


def census_sample(fraction: float = 0.01) -> dict[str, int]:
    """Synthetic people by municipality, keeping the 2021 resident shares."""
    if fraction <= 0:
        raise ValueError("The exercise sample needs a positive share of the census")
    total = round(CITY_POPULATION * fraction)
    if total > EXERCISE_PEOPLE:
        raise ValueError("The exercise sample must stay inside the prototype population bound")
    weights = {row[0]: row[3] for row in MUNICIPALITIES}
    return allocate(total, weights)


def exercise_sample() -> dict[str, int]:
    """Published Census 2021 resident population for each Skopje municipality."""
    return {row[0]: row[3] for row in MUNICIPALITIES}
