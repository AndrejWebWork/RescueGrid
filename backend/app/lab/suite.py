"""Crisis Lab scenario suite S00–S09.

S07 uses the accessible-capacity network. Every other family uses the toy
grid. Jitter, when requested, shifts event ticks by seed % 3 and is recorded
on the scenario. With jitter off, a seed only selects the scenario id and the
solver's random seed.
"""

from __future__ import annotations

from app.domain.models import Network, Scenario
from app.ingestion.scenarios import build_access_scenario, build_toy_scenario
from app.ingestion.toy import build_access_network, build_toy_network

SUITE = ["S00", "S01", "S02", "S03", "S04", "S05", "S06", "S07", "S08", "S09"]


def build_case(family: str, seed: int = 1, *, jitter: bool = False) -> tuple[Scenario, Network]:
    if family not in SUITE:
        known = ", ".join(SUITE)
        raise ValueError(f"Unknown scenario family {family}. Known: {known}")
    if family == "S07":
        return build_access_scenario(seed), build_access_network()
    return build_toy_scenario(family, seed, jitter=jitter), build_toy_network()
