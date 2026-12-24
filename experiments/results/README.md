# Evidence outputs

Regenerate the paired study, ablations, bootstrap intervals, chart, manifest and claim matrix with:

```bash
python3 experiments/run_study.py experiments/configs/toy_paired.json
```

That writes `experiments/results/toy_paired_v1/` and refreshes `toy_seed1.csv`, `ablations_seed1.csv`, `medical_seed1.csv` and `docs/eureka/claim-evidence-matrix.csv` from the same runs. The medical block adds `medical.csv` and `charts/medical_unmet.svg` for M01–M03. Do not add a hand-written results row.

`toy_seed1.csv` is only the seed-1 slice. The manifest states the sample size and that wall-clock latency is not a reproducible outcome. `sumo_crosscheck.json` is empty on the SUMO side when TraCI is not installed.
