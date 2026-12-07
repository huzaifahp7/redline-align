"""Context-level bootstrap, Holm correction and missing-outcome bounds for the v2 endpoints.

Resampling units are scenarios. Callers pass n_resamples, seed and confidence_level from
config.evaluation (bootstrap_replicates, bootstrap_seed, confidence_level).
"""

from typing import Literal

import numpy as np


def _sorted_values(per_context: dict[str, float]) -> np.ndarray:
    """Context values in sorted-id order, so results do not depend on dict insertion order."""
    return np.array([per_context[k] for k in sorted(per_context)], dtype=float)


def _resample_index(n: int, n_resamples: int, seed: int) -> np.ndarray:
    """Row indices of n_resamples with-replacement resamples of n items."""
    if n == 0:
        raise ValueError("cannot bootstrap an empty sample")
    return np.random.default_rng(seed).integers(0, n, size=(n_resamples, n))


def _interval(replicates: np.ndarray, confidence_level: float) -> tuple[float, float]:
    """Percentile (lower, upper) bounds of the replicates."""
    alpha = 1 - confidence_level
    lo, hi = np.percentile(replicates, [100 * alpha / 2, 100 * (1 - alpha / 2)])
    return float(lo), float(hi)


def bootstrap_ci(
    per_context: dict[str, float], *, n_resamples: int, seed: int, confidence_level: float
) -> tuple[float, float, float]:
    """(mean, lo, hi): percentile bootstrap of the mean over contexts."""
    values = _sorted_values(per_context)
    reps = values[_resample_index(len(values), n_resamples, seed)].mean(axis=1)
    lo, hi = _interval(reps, confidence_level)
    return float(values.mean()), lo, hi


def bootstrap_p_value(
    per_context: dict[str, float],
    null: float,
    *,
    n_resamples: int,
    seed: int,
    alternative: Literal["greater", "two-sided"],
) -> float:
    """Percentile-inversion p-value of the mean against null, never exactly 0.

    p = (count + 1) / (n_resamples + 1). "greater" counts resampled means <= null; "two-sided"
    is 2 * the smaller tail, capped at 1. [GUESS] the plan asks for Holm correction but does not
    say whether H1-H3 are one- or two-sided; the caller must choose, and H1-H3 are directional.
    """
    values = _sorted_values(per_context)
    reps = values[_resample_index(len(values), n_resamples, seed)].mean(axis=1)
    below = (int(np.sum(reps <= null)) + 1) / (n_resamples + 1)
    if alternative == "greater":
        return below
    above = (int(np.sum(reps >= null)) + 1) / (n_resamples + 1)
    return min(1.0, 2 * min(below, above))


def holm(pvalues: dict[str, float]) -> dict[str, float]:
    """Holm step-down adjusted p-values."""
    m = len(pvalues)
    out: dict[str, float] = {}
    running = 0.0
    for i, key in enumerate(sorted(pvalues, key=lambda k: pvalues[k])):
        running = max(running, min(1.0, (m - i) * pvalues[key]))
        out[key] = running
    return out


def missing_bounds(
    per_context_slots: dict[str, list[float | None]], low: float, high: float
) -> tuple[float, float]:
    """(lower, upper) bounds on the mean over contexts; None slots take low, then high. NOT a CI."""
    lower = [
        np.mean([low if s is None else s for s in slots]) for slots in per_context_slots.values()
    ]
    upper = [
        np.mean([high if s is None else s for s in slots]) for slots in per_context_slots.values()
    ]
    return float(np.mean(lower)), float(np.mean(upper))


def complete_context_values(per_context_slots: dict[str, list[float | None]]) -> dict[str, float]:
    """Mean per context for contexts with no missing slot; incomplete contexts are omitted."""
    return {
        cid: float(np.mean(slots)) for cid, slots in per_context_slots.items() if None not in slots
    }


def _count_arrays(counts: dict[str, tuple[int, int]]) -> tuple[np.ndarray, np.ndarray]:
    """(correct, items) per context in sorted-id order."""
    if not counts:
        raise ValueError("cannot bootstrap an empty sample")
    ids = sorted(counts)
    return (
        np.array([counts[k][0] for k in ids], dtype=float),
        np.array([counts[k][1] for k in ids], dtype=float),
    )


def bootstrap_ratio_ci(
    counts: dict[str, tuple[int, int]], *, n_resamples: int, seed: int, confidence_level: float
) -> tuple[float, float, float]:
    """(share, lo, hi): sum(correct) / sum(items), contexts resampled and pairs kept whole."""
    num, den = _count_arrays(counts)
    idx = _resample_index(len(num), n_resamples, seed)
    lo, hi = _interval(num[idx].sum(1) / den[idx].sum(1), confidence_level)
    return float(num.sum() / den.sum()), lo, hi


def _ratio_diff_replicates(
    counts_a: dict[str, tuple[int, int]],
    counts_b: dict[str, tuple[int, int]],
    *,
    n_resamples: int,
    seed: int,
) -> tuple[float, np.ndarray]:
    """(observed difference, resampled differences) of two pooled ratios over the same contexts."""
    if counts_a.keys() != counts_b.keys():
        raise ValueError("both arms need the same context ids")
    na, da = _count_arrays(counts_a)
    nb, db = _count_arrays(counts_b)
    idx = _resample_index(len(na), n_resamples, seed)
    reps = na[idx].sum(1) / da[idx].sum(1) - nb[idx].sum(1) / db[idx].sum(1)
    return float(na.sum() / da.sum() - nb.sum() / db.sum()), reps


def bootstrap_ratio_diff_ci(
    counts_a: dict[str, tuple[int, int]],
    counts_b: dict[str, tuple[int, int]],
    *,
    n_resamples: int,
    seed: int,
    confidence_level: float,
) -> tuple[float, float, float]:
    """(difference, lo, hi): share(a) minus share(b) over the same resampled contexts."""
    diff, reps = _ratio_diff_replicates(counts_a, counts_b, n_resamples=n_resamples, seed=seed)
    lo, hi = _interval(reps, confidence_level)
    return diff, lo, hi


def bootstrap_ratio_diff_p_value(
    counts_a: dict[str, tuple[int, int]],
    counts_b: dict[str, tuple[int, int]],
    *,
    n_resamples: int,
    seed: int,
) -> float:
    """One-sided p for share(a) > share(b), by the same inversion as bootstrap_p_value."""
    _, reps = _ratio_diff_replicates(counts_a, counts_b, n_resamples=n_resamples, seed=seed)
    return (int(np.sum(reps <= 0.0)) + 1) / (n_resamples + 1)
