"""Failure-domain overlap. A second copy of the same bridge is not a reserve."""

from __future__ import annotations

from app.domain.traversal import jaccard


def reserve_index(domain_sets: list[list[str]]) -> int | None:
    """Index of the route with least shared failure-domain overlap against route 0.

    Route 0 is the primary (lowest augmented cost). Returns None when every
    alternative uses the same domain set.
    """
    if len(domain_sets) < 2:
        return None
    primary = domain_sets[0]
    best_i = None
    best_key = None
    for i in range(1, len(domain_sets)):
        overlap = jaccard(primary, domain_sets[i])
        key = (overlap, i)
        if best_key is None or key < best_key:
            best_key = key
            best_i = i
    if best_i is None:
        return None
    if jaccard(primary, domain_sets[best_i]) >= 1.0 and set(domain_sets[best_i]) == set(primary):
        return None
    return best_i
