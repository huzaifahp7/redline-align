"""Exact utility geometry for finite ordinal features, without assuming grade frequencies."""

from decimal import Decimal
from itertools import product

import numpy as np

from redline_align.config import Study
from redline_align.schemas import DimensionScores


def grade_geometry(study: Study) -> tuple[dict, np.ndarray]:
    """Enumerate all unordered grade-vector pairs using integer utility arithmetic.

    Frequencies here describe a combinatorial design space, not empirical legal
    preferences or a probability distribution over plausible revisions.
    """
    dimensions = list(DimensionScores.model_fields)
    profiles = list(study.profiles)
    if len(profiles) != 2:
        raise ValueError("The geometry comparison requires exactly two profiles")
    weights = [[Decimal(str(study.profiles[p].weights[d])) for d in dimensions] for p in profiles]
    scale = 10 ** max(max(0, -w.as_tuple().exponent) for row in weights for w in row)
    denominator = 2 * scale
    integer_weights = np.array([[int(w * scale) for w in row] for row in weights])
    grades = np.array(list(product(range(3), repeat=len(dimensions))))
    utilities = grades @ integer_weights.T
    left, right = np.triu_indices(len(grades), k=1)
    gaps = utilities[left] - utilities[right]
    differences = grades[left] - grades[right]
    dominated = (differences >= 0).all(axis=1) | (differences <= 0).all(axis=1)
    reverses = gaps[:, 0] * gaps[:, 1] < 0
    strict = (gaps != 0).all(axis=1)
    margins = []
    for margin in study.preferences.margin_options:
        # Gaps are integer ticks: flooring a nonnegative threshold preserves strict >.
        threshold = int(Decimal(str(margin)) * denominator)
        eligible = (np.abs(gaps) > threshold).all(axis=1)
        margins.append(
            {
                "margin": margin,
                "jointly_eligible_pairs": int(eligible.sum()),
                "eligible_reversals": int((eligible & reverses).sum()),
            }
        )
    maximum = int(np.min(np.abs(gaps[reverses]), axis=1).max()) if reverses.any() else 0
    summary = {
        "interpretation": "Exhaustive hypothetical grade space, not observed frequencies",
        "dimensions": dimensions,
        "profiles": profiles,
        "grade_vectors": len(grades),
        "unordered_pairs": len(gaps),
        "dominated_pairs": int(dominated.sum()),
        "tradeoff_pairs": int((~dominated).sum()),
        "strict_under_both": int(strict.sum()),
        "reversals_before_margin": int(reverses.sum()),
        "maximum_minimum_opposing_gap": maximum / denominator,
        "half_profile_l1_distance": float(
            sum(abs(a - b) for a, b in zip(*weights, strict=True)) / 2
        ),
        "margin_diagnostics": margins,
    }
    return summary, gaps / denominator


def single_grade_sensitive(
    chosen: DimensionScores, rejected: DimensionScores, weights: dict[str, float]
) -> bool:
    """Whether one legal +/-1 grade change in either candidate can erase a strict win.

    This holds validity fixed and is a sensitivity scenario, not an estimated
    annotation-error process. Ties count as erasing the strict direction.
    """
    a, b = chosen.model_dump(), rejected.model_dump()
    gap = sum(Decimal(str(weights[d])) * (a[d] - b[d]) / 2 for d in a)
    if gap <= 0:
        raise ValueError("Sensitivity requires the supplied chosen candidate to strictly win")
    for candidate, sign in ((a, 1), (b, -1)):
        for dimension, grade in candidate.items():
            for step in (-1, 1):
                if 0 <= grade + step <= 2:
                    change = Decimal(str(weights[dimension])) * sign * step / 2
                    if gap + change <= 0:
                        return True
    return False
