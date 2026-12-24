# Journey log

This file starts with the construction of the prototype. Earlier weeks were not reconstructed.

## 2 December 2026

An AI coding agent implemented the first runnable prototype in this repository: domain model, schematic Skopje twin, toy networks, AHEA and baselines B1–B4, an independent validator, a discrete-time simulator, the command center, and one-seed measurement files. The human team still has to review the design, rerun the tests, and decide what they will claim. No competition result is claimed.

The same day, the medical layer was added beside the evacuation planner and then measured. RESCUE MED keeps synthetic hospitals, aggregated casualties and stock suggestions on their own clock. `plan()` still assigns only the evacuation. Three exercises sit on the quiet toy roads: M01 reports an ICU failure at the nearer clinic and diverts the critical aggregate; M02 has fewer open beds than people and leaves the excess unmet without over-assigning; M03 reports a casualty surge above bed capacity and a blood-unit shortage whose suggested shift is not executed. `make evidence` writes those rows into the same package as the evacuation study. Claims C6–C8 record what that sample showed. They are not a statement about real hospitals, injuries, or response time.
