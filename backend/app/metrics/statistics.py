"""Paired summaries. The bootstrap uses an explicit seed so the interval repeats."""

from __future__ import annotations

import random
import statistics


def percentile(values: list[float], pct: float) -> float:
    if not values:
        raise ValueError("percentile of an empty sample")
    ordered = sorted(values)
    index = (len(ordered) - 1) * (pct / 100)
    low = int(index)
    high = min(low + 1, len(ordered) - 1)
    weight = index - low
    return ordered[low] * (1 - weight) + ordered[high] * weight


def paired_bootstrap(differences: list[float], *, iterations: int, seed: int) -> dict:
    """Median of paired differences, with a percentile bootstrap interval.

    Resamples seeds with replacement. It does not assume the seeds are
    independent incident processes; the caller records how the seeds were built.
    """
    if iterations < 100:
        raise ValueError("Bootstrap iterations must be at least 100")
    if not differences:
        return {
            "n": 0,
            "mean": None,
            "median": None,
            "p95": None,
            "ci95_low": None,
            "ci95_high": None,
            "iterations": iterations,
            "bootstrap_seed": seed,
        }
    rng = random.Random(seed)
    size = len(differences)
    medians: list[float] = []
    for _ in range(iterations):
        sample = [differences[rng.randrange(size)] for _ in range(size)]
        medians.append(statistics.median(sample))
    medians.sort()
    low_index = int(0.025 * (iterations - 1))
    high_index = int(0.975 * (iterations - 1))
    return {
        "n": size,
        "mean": statistics.fmean(differences),
        "median": statistics.median(differences),
        "p95": percentile(differences, 95),
        "ci95_low": medians[low_index],
        "ci95_high": medians[high_index],
        "iterations": iterations,
        "bootstrap_seed": seed,
    }
