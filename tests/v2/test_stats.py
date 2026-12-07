"""Tests for v2/stats.py: bootstrap intervals, Holm, missing-outcome bounds and context helpers."""

import numpy as np
import pytest

from redline_align.v2.stats import (
    bootstrap_ci,
    bootstrap_p_value,
    bootstrap_ratio_ci,
    bootstrap_ratio_diff_ci,
    bootstrap_ratio_diff_p_value,
    complete_context_values,
    holm,
    missing_bounds,
)

BOOT = {"n_resamples": 500, "seed": 7, "confidence_level": 0.95}


def test_bootstrap_ci_of_constant_is_degenerate() -> None:
    per_context = {f"c{i}": 0.5 for i in range(10)}
    assert bootstrap_ci(per_context, **BOOT) == pytest.approx((0.5, 0.5, 0.5))


def test_bootstrap_ci_is_the_numpy_percentile_of_the_same_resamples() -> None:
    values = {"a": 0.0, "b": 1.0, "c": 2.0, "d": 3.0, "e": 5.0}
    draws = np.random.default_rng(BOOT["seed"]).integers(0, 5, size=(BOOT["n_resamples"], 5))
    reps = np.array([0.0, 1.0, 2.0, 3.0, 5.0])[draws].mean(axis=1)
    lo, hi = np.percentile(reps, [2.5, 97.5])
    assert bootstrap_ci(values, **BOOT) == pytest.approx((2.2, lo, hi))


def test_bootstrap_ci_contains_mean_and_is_deterministic_for_a_seed() -> None:
    values = {"a": 0.0, "b": 1.0, "c": 2.0, "d": 3.0}
    mean, lo, hi = bootstrap_ci(values, **BOOT)
    assert mean == pytest.approx(1.5)
    assert lo <= mean <= hi
    reordered = dict(reversed(list(values.items())))
    assert bootstrap_ci(reordered, **BOOT) == bootstrap_ci(values, **BOOT)


def test_p_value_is_large_at_the_sample_mean_and_small_far_away() -> None:
    values = {f"c{i}": v for i, v in enumerate([-1.0, 1.0, -0.5, 0.5, -2.0, 2.0])}
    kw = {"n_resamples": 2000, "seed": 0, "alternative": "two-sided"}
    assert bootstrap_p_value(values, 0.0, **kw) > 0.9
    assert bootstrap_p_value(values, 10.0, **kw) < 0.01


def test_p_value_is_never_exactly_zero_and_is_one_sided_when_asked() -> None:
    values = {f"c{i}": float(i) for i in range(6)}
    # Every resampled mean is above -10, so the count of means <= -10 is zero: p = 1 / (n + 1).
    greater = bootstrap_p_value(values, -10.0, n_resamples=99, seed=0, alternative="greater")
    assert greater == pytest.approx(1 / 100)
    assert bootstrap_p_value(values, 10.0, n_resamples=99, seed=0, alternative="greater") == 1.0


def test_holm_matches_a_known_example() -> None:
    assert holm({"a": 0.01, "b": 0.04, "c": 0.03}) == pytest.approx(
        {"a": 0.03, "c": 0.06, "b": 0.06}
    )


def test_missing_bounds_fill_none_with_low_and_high() -> None:
    assert missing_bounds({"c1": [1.0, None], "c2": [0.5, 0.5]}, 0, 1) == pytest.approx((0.5, 0.75))


def test_complete_context_values_omit_incomplete_contexts() -> None:
    slots = {"c1": [0.2, 0.4], "c2": [0.1, None], "c3": [1.0]}
    assert complete_context_values(slots) == pytest.approx({"c1": 0.3, "c3": 1.0})


def test_ratio_ci_of_constant_share_is_degenerate() -> None:
    counts = {f"c{i}": (1, 2) for i in range(10)}
    assert bootstrap_ratio_ci(counts, **BOOT) == pytest.approx((0.5, 0.5, 0.5))


def test_ratio_share_is_pooled_not_a_mean_of_context_shares() -> None:
    counts = {"c1": (2, 2), "c2": (3, 6)}
    share, _, _ = bootstrap_ratio_ci(counts, **BOOT)
    assert share == pytest.approx(5 / 8)  # the mean of context shares would be 0.75


def test_ratio_diff_of_identical_counts_is_exactly_zero() -> None:
    counts = {"c1": (2, 2), "c2": (3, 6), "c3": (0, 4)}
    assert bootstrap_ratio_diff_ci(counts, counts, **BOOT) == (0.0, 0.0, 0.0)


def test_ratio_diff_requires_the_same_contexts() -> None:
    with pytest.raises(ValueError, match="same context ids"):
        bootstrap_ratio_diff_ci({"c1": (2, 2)}, {"c2": (2, 2)}, **BOOT)


def test_ratio_diff_p_value_is_one_sided_and_never_zero() -> None:
    low = {f"c{i}": (1, 2) for i in range(6)}
    high = {f"c{i}": (2, 2) for i in range(6)}
    # Every resampled difference is positive, so none is <= 0 under "a greater than b": p = 1/(n+1).
    assert bootstrap_ratio_diff_p_value(high, low, n_resamples=99, seed=0) == pytest.approx(1 / 100)
    assert bootstrap_ratio_diff_p_value(low, high, n_resamples=99, seed=0) == 1.0


def test_empty_bootstrap_raises() -> None:
    with pytest.raises(ValueError):
        bootstrap_ci({}, **BOOT)
