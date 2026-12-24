"""How RESCUE MED sits on the evacuation plan() interface.

`plan(name, request)` stays the evacuation entry. It does not assign hospitals.
`plan_with_medical` calls that function first, then routes casualties on the
same network. Road closures already in the evacuation frames are closed for
the medical routes as well. The two validators stay separate: the evacuation
validator never sees a hospital, and the medical validator never calls the solver.

The Balkan catalogue is a MedicalCase on the corridor network, not a field on
Scenario, so the evacuation hashes do not change. Specialty matching happens
only inside the medical clock. A reported hospital failure zeroes that centre's
open beds and the next call of the same router may pick a centre in another
country. The explanation is stored on the assignment. It is not a dispatch.
"""

from __future__ import annotations

from app.domain.medical import MedicalCase
from app.domain.models import Network, Scenario
from app.planners import plan
from app.planners.interface import PlanRequest
from app.simulation.medical import MedicalResult, run_medical


def plan_with_medical(name: str, request: PlanRequest, case: MedicalCase, scenario: Scenario):
    evacuation = plan(name, request)
    closed_by_tick = {}
    medical = run_medical(request.network, scenario, case, closed_by_tick)
    return evacuation, medical


def medical_for_run(network: Network, scenario: Scenario, case: MedicalCase, frames: list) -> MedicalResult:
    closed_by_tick = {frame.tick: list(frame.closed_edges) for frame in frames}
    return run_medical(network, scenario, case, closed_by_tick)
