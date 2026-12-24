# Simulated wildfire water points

This layer does not dispatch aircraft and does not read a gauge.

`WaterSource` is a pickup point: lake, reservoir, pond, river section or artificial basin. Ownership is state, private, municipal or unknown. `usable_for_helicopter` is an exercise flag. Capacity is a class (`small`, `medium`, `large`). Cubic metres are left empty so a round number is not mistaken for a survey. Status is `available`, `low`, `dry`, `contaminated` or `unknown`, with a simulated `last_updated` label.

The catalogue in `app/fire/catalog.py` is a short list of rounded public water surfaces in North Macedonia, plus one invented private pond and one invented basin. A Balkan point is another row with `region` and `country` set. Alembic `0005_water_sources` stores the same fields as PostGIS points. It has not been applied on a server here.

`Wildfire` is a working point, not a perimeter product. The sample is `wf-vodno`, an invented slope fire near Skopje. It is not an evacuation `Incident`, so scenario hashes do not change.

Pickup ranking keeps points that are marked usable and not dry, contaminated or unknown, inside the fire radius. Large and medium classes get a distance allowance of 6 km and 3 km. The reason string states that rule. The drought switch dries ponds, river reaches and other small surfaces, and lowers medium reservoirs that were available. Large state reservoirs that are marked usable stay available.

The map layer “Water sources for helicopters” draws status colour: green available, amber low, red dry or contaminated, grey unknown. A click shows the note and whether the point is in the recommendation list. Filters combine: state, private, large, available. An operator can add a temporary point during the exercise. That point is simulated too.

Metrics for the sample fire: suitable points inside the radius, available points inside the radius, mean distance of the suitable points, and the nearest suitable distance.
