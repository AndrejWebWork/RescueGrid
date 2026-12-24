# Abstract

RESCUE GRID is a local research simulator for collective evacuation planning. It asks whether a capacity-constrained planner that keeps diverse alternate routes and repairs only the affected groups can leave fewer simulated people unserved than standard routing, under the same disruptions and the same delayed information.

The prototype builds a directed road graph, synthetic population groups and scenario shelters, then runs a discrete-time flow model. An independent checker accepts or rejects each plan. The first map is a schematic of Skopje, with a small toy network used for known answers. It does not dispatch responders or send alerts. Measured files in `experiments/results/` are one-seed toy runs, not a claim about a real city.
