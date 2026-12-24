# Algorithm as implemented

AHEA here is an implementation of the working design, not a published protocol and not a claim of optimality outside the solver's status flag.

## Information

At tick `t` the snapshot contains reports with `report_at_s <= t`.

- A closure at confidence ≥ 0.75, with no competing open report at confidence ≥ 0.5, removes the edge.
- Contradictory open and close reports at confidence ≥ 0.5 leave the edge in the graph and set uncertainty to 1. The physical world still follows the effective event.
- Low-confidence closures do not hard-close the edge.

## Edge cost

For an edge that is still allowed:

```
travel_minutes
  + alpha * exposure
  + beta  * uncertainty     # omitted when the planner disables uncertainty
  + gamma * (1 - capacity_factor)
```

Weights are the scenario's recorded defaults (8, 6 and 4 minutes). Closed edges, zero remaining capacity and disallowed modes are absent from the graph. They are not given a large penalty.

Candidate routes are loopless k-shortest paths on that cost. `k` is the scenario's `candidate_k` (default 3) for AHEA, B3 and B4, so the baselines see the same candidate set. B3 does not label a reserve and does not optimize overlap. When reserve diversity is on, the reserve is the alternative with the smallest Jaccard overlap of failure domains. A second span of the same bridge is not labeled a reserve. The reserve does not hold capacity; the assignment may use any generated option. Edges in `excluded_edge_ids` are removed before routing. A report whose `expires_at_s` has passed is not applied.

## Assignment

Time is discrete. A person who enters a link at a tick finishes it `travel_ticks` later. Every link takes at least one tick. Departure slots are every two ticks from the earliest feasible time, up to eight slots, and an earlier slot wins ties.

CP-SAT (one search worker, scenario seed) solves the lexicographic stages:

1. Minimize unserved people.
2. Minimize unserved assisted people, then the worst case of those people on at most four high-uncertainty failure domains, without raising the stage-1 total.
3. Minimize augmented person-minutes, with earlier departures breaking ties.
4. Minimize people whose route or shelter changes, then reserve-path overlap when diversity is on.

The last-stage relative gap is written into the solver note. A timeout keeps a feasible incumbent.

Road entry, shelter places, accessible places and accessible seats are hard constraints when accessibility is enforced. A timeout keeps a feasible incumbent and says so. If OR-Tools cannot be imported, a deterministic greedy fallback is used and labeled `HEURISTIC`.

## Repair

People already on a link are fixed. Waiting people whose route is closed, capacity-cut to zero, uncertain above 0.5, or whose shelter is closed are replanned. Everyone else with a still-valid route is held fixed. If that split would replan an assisted group and keep a general group, the planner uses a full pending reoptimization instead. If a replanned person still has an option but is left unserved, the targeted result is discarded and every waiting person is reoptimized. B3 and B4 always do the full step. B1 never replans. B2 replans broken routes independently and does not schedule link capacity.

`plan()` runs the independent validator before it returns. The simulator checks the adopted plan again. Explanations include route geometry, shared failure domains, tight link loads, uncertain edges, objective components and the solver status. Validity inside the model is not a statement about safety outside it.

## What the validator checks again

Population balance, connectivity, mode, snapshot closures, travel ticks, road entry totals, shelter totals, accessible places and accessible seats. It does not import the solver. "Valid" means those model checks passed for the reported snapshot. It does not mean the route is safe outside the model, and it does not see events that have not been reported yet.

## Simulator

Each tick: apply effective events, reveal reports, replan if the planner is allowed to, then move. Entry is limited by physical capacity. Shelter admission uses physical closure and remaining places, including accessible places. Counts of waiting, moving, stranded (including people held at a full or closed door) and arrived sum to the initial population after every tick. The tests fail if that sum changes.
