"""Shared planner request and presets.

Every planner receives the same snapshot. Baselines do not get a richer view of the future.
"""

from __future__ import annotations

from pydantic import BaseModel, ConfigDict, Field

from app.domain.models import Network, PlannerConfig, ReplannableUnit, Scenario, Snapshot


class LoadSlot(BaseModel):
    model_config = ConfigDict(extra="forbid")

    edge_id: str
    tick: int
    count: int = Field(ge=0)


class ShelterHold(BaseModel):
    model_config = ConfigDict(extra="forbid")

    shelter_id: str
    total: int = Field(ge=0)
    accessible: int = Field(ge=0)


class PlanRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    scenario: Scenario
    network: Network
    snapshot: Snapshot
    units: list[ReplannableUnit]
    moving_load: list[LoadSlot] = Field(default_factory=list)
    shelter_holds: list[ShelterHold] = Field(default_factory=list)
    seats_used: int = Field(default=0, ge=0)
    budget_s: float = 2.0


def preset(name: str) -> PlannerConfig:
    table: dict[str, PlannerConfig] = {
        "b1": PlannerConfig(
            name="b1",
            method="independent",
            use_uncertainty=False,
            use_reserve_diversity=False,
            use_targeted_repair=False,
            enforce_accessibility=True,
            replan_on_observation=False,
        ),
        "b2": PlannerConfig(
            name="b2",
            method="independent",
            use_uncertainty=False,
            use_reserve_diversity=False,
            use_targeted_repair=True,
            enforce_accessibility=True,
            replan_on_observation=True,
        ),
        "b3": PlannerConfig(
            name="b3",
            method="joint",
            use_uncertainty=False,
            use_reserve_diversity=False,
            use_targeted_repair=False,
            enforce_accessibility=True,
            replan_on_observation=True,
        ),
        "b4": PlannerConfig(
            name="b4",
            method="joint",
            use_uncertainty=True,
            use_reserve_diversity=True,
            use_targeted_repair=False,
            enforce_accessibility=True,
            replan_on_observation=True,
        ),
        "ahea": PlannerConfig(
            name="ahea",
            method="joint",
            use_uncertainty=True,
            use_reserve_diversity=True,
            use_targeted_repair=True,
            enforce_accessibility=True,
            replan_on_observation=True,
        ),
        "ahea_no_reserve": PlannerConfig(
            name="ahea_no_reserve",
            method="joint",
            use_uncertainty=True,
            use_reserve_diversity=False,
            use_targeted_repair=True,
            enforce_accessibility=True,
            replan_on_observation=True,
            candidate_k=1,
        ),
        "ahea_no_repair": PlannerConfig(
            name="ahea_no_repair",
            method="joint",
            use_uncertainty=True,
            use_reserve_diversity=True,
            use_targeted_repair=False,
            enforce_accessibility=True,
            replan_on_observation=True,
        ),
        "ahea_no_uncertainty": PlannerConfig(
            name="ahea_no_uncertainty",
            method="joint",
            use_uncertainty=False,
            use_reserve_diversity=True,
            use_targeted_repair=True,
            enforce_accessibility=True,
            replan_on_observation=True,
        ),
        "ahea_no_access": PlannerConfig(
            name="ahea_no_access",
            method="joint",
            use_uncertainty=True,
            use_reserve_diversity=True,
            use_targeted_repair=True,
            enforce_accessibility=False,
            replan_on_observation=True,
        ),
    }
    if name not in table:
        known = ", ".join(sorted(table))
        raise KeyError(f"Unknown planner {name}. Known: {known}")
    return table[name]


PLANNER_NAMES = (
    "b1",
    "b2",
    "b3",
    "b4",
    "ahea",
    "ahea_no_reserve",
    "ahea_no_repair",
    "ahea_no_uncertainty",
    "ahea_no_access",
)

# Physical execution of a rejected plan is allowed only for independent baselines
# and for the explicit accessibility ablation. Joint plans that fail validation
# are not followed.
PHYSICAL_EXECUTION = {"b1", "b2", "ahea_no_access"}
