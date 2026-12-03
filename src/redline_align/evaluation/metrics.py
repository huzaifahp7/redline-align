"""Transaction-level estimates with explicit completeness and missingness checks."""

from itertools import product

import numpy as np

from redline_align.config import Analysis
from redline_align.schemas import Judgment


def summarize_comparison(
    judgments: list[Judgment],
    *,
    transaction_ids: list[str],
    profiles: list[str],
    seeds: list[int],
    analysis: Analysis,
) -> dict:
    """Bootstrap context means, keeping all profiles and matched seeds together.

    The manifest supplies the expected grid. Missing judgments produce outcome
    bounds and no confirmatory estimate, preventing silent complete-case analysis.
    """
    if not transaction_ids or len(set(transaction_ids)) != len(transaction_ids):
        raise ValueError("Provide distinct expected transaction IDs")
    if not profiles or len(set(profiles)) != len(profiles):
        raise ValueError("Provide distinct expected profiles")
    if not seeds or len(set(seeds)) != len(seeds):
        raise ValueError("Provide distinct expected seeds")
    expected = set(product(transaction_ids, profiles, seeds))
    lookup = {}
    comparison_ids, judges, orders = set(), set(), set()
    for judgment in judgments:
        key = judgment.transaction_id, judgment.profile, judgment.seed
        if key not in expected or key in lookup:
            raise ValueError("Unexpected or duplicate context/profile/seed judgment")
        lookup[key] = judgment
        comparison_ids.add(judgment.comparison_id)
        judges.add(judgment.judge)
        orders.add(judgment.order)
    if len(comparison_ids) > 1 or len(judges) > 1 or len(orders) > 1:
        raise ValueError("Analyze each comparison, judge, and presentation pass separately")
    scores = {
        key: {"left": 1.0, "tie": 0.5, "right": 0.0}[j.winner]
        for key, j in lookup.items()
        if j.status == "ok"
    }
    completed = [j for j in judgments if j.status == "ok"]
    missing = len(expected) - len(scores)
    result = {
        "n_transactions": len(transaction_ids),
        "expected_comparisons": len(expected),
        "completed_comparisons": len(scores),
        "missing_comparisons": missing,
        "wins": sum(j.winner == "left" for j in completed),
        "ties": sum(j.winner == "tie" for j in completed),
        "losses": sum(j.winner == "right" for j in completed),
        "left_invalid": sum(not j.left_valid for j in completed),
        "right_invalid": sum(not j.right_valid for j in completed),
        "both_invalid": sum(not j.left_valid and not j.right_valid for j in completed),
        "win_rate": None,
        "confidence_interval": None,
        "validity_rate_difference_confidence_interval": None,
        "confidence_level": analysis.confidence_level,
        "resampling_unit": "transaction",
        "per_seed": {},
        "missing_outcome_bounds": [
            sum(scores.values()) / len(expected),
            (sum(scores.values()) + missing) / len(expected),
        ],
    }
    if missing:
        result["status"] = "incomplete"
        return result
    context_means = np.array(
        [
            np.mean([scores[(tx, p, s)] for p in profiles for s in seeds])
            for tx in sorted(transaction_ids)
        ]
    )
    rng = np.random.default_rng(analysis.bootstrap_seed)
    samples = rng.choice(context_means, size=(analysis.bootstrap_replicates, len(context_means)))
    alpha = (1 - analysis.confidence_level) / 2
    interval = np.quantile(samples.mean(axis=1), [alpha, 1 - alpha]).tolist()
    validity_differences = np.array(
        [
            np.mean(
                [
                    int(lookup[(tx, p, s)].left_valid) - int(lookup[(tx, p, s)].right_valid)
                    for p in profiles
                    for s in seeds
                ]
            )
            for tx in sorted(transaction_ids)
        ]
    )
    validity_samples = np.random.default_rng(analysis.bootstrap_seed).choice(
        validity_differences, size=(analysis.bootstrap_replicates, len(validity_differences))
    )
    validity_interval = np.quantile(validity_samples.mean(axis=1), [alpha, 1 - alpha]).tolist()
    result.update(
        {
            "status": "complete",
            "win_rate": float(context_means.mean()),
            "confidence_interval": interval,
            "validity_rate_difference_confidence_interval": validity_interval,
            "per_seed": {
                str(s): float(
                    np.mean([scores[(tx, p, s)] for tx in transaction_ids for p in profiles])
                )
                for s in seeds
            },
            "per_profile": {
                p: float(np.mean([scores[(tx, p, s)] for tx in transaction_ids for s in seeds]))
                for p in profiles
            },
            "left_valid_rate": 1 - result["left_invalid"] / len(expected),
            "right_valid_rate": 1 - result["right_invalid"] / len(expected),
            "validity_rate_difference": (result["right_invalid"] - result["left_invalid"])
            / len(expected),
        }
    )
    return result
