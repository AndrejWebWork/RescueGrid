# Hypotheses

These are hypotheses. The toy files do not confirm them for a city.

| Id | Statement | What the one-seed toy run shows |
| --- | --- | --- |
| H1 | A rolling capacity-aware planner leaves fewer people unserved than independent shortest paths | On S01 and S03, AHEA leaves fewer people unserved than B1. On S00 and S08 they match. Not a paired multi-seed result |
| H2 | Targeted repair is faster than full reoptimization without a material service loss | On S01, service matches B4. Wall-clock latency does not show a 20 percent gain; the models are tiny. The targeted plan's solver list excludes the unaffected south group |
| H3 | Diverse reserves help under correlated failures | The toy's second bridge span shares a failure domain and is correctly refused as a reserve. A useful alternate is the other shelter's road. A single-shelter diversity case is not in the bundled suite |
| H4 | Explicit accessible-capacity constraints change who gets served | `ablations_seed1.csv`: AHEA serves all 20 assisted people and the validator accepts the plan. `ahea_no_access` sends them to the nearer hall, the validator rejects the plan, and none of those 20 arrive |

No row claims lives saved, a safety guarantee, or a competition score.
