# Team contribution

Names, roles and the division of work are not yet recorded here. Do not invent them.

The initial code in this repository was produced by an AI coding agent during a build session on 2 December 2026. It is a starting implementation, not a substitute for the team's own contribution statement. Every member who presents the work needs to be able to explain the planner, the validator and the limitations without treating the generated text as their own unreviewed writing.

## Draft paragraph for the medical module

Use this only as a description of the artifact. Replace it with what each member actually did.

RESCUE MED is a simulated hospital layer next to the evacuation planner. It models synthetic clinics, aggregated casualties, reported failures, bed and ICU limits, and stock shortages. Routing runs after `plan()` and does not change the evacuation assignment. An independent checker accepts or rejects the medical assignment without calling the solver. The evidence exercises are M01 (a reported ICU failure and diversion), M02 (more people than open beds) and M03 (a reported surge and a stock suggestion that is not shipped). The measured claims are C6–C8 in the claim-evidence matrix. Nothing in the module dispatches an ambulance, reads a live bed board, or estimates real injuries.
