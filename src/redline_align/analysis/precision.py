"""Prospective precision simulation with transaction dependence and explicit tie rates."""

import numpy as np


def simulate_precision(
    *,
    contexts: int,
    mean_score: float,
    tie_rate: float = 0.2,
    latent_correlation: float = 0.3,
    comparisons_per_context: int = 4,
    simulations: int = 500,
    bootstraps: int = 500,
    seed: int = 20261205,
) -> dict:
    """Simulate percentile transaction-bootstrap intervals under a beta-mixture model.

    `latent_correlation` controls the Bernoulli preferences before independent
    tie insertion; it is not the resulting observed-score ICC. The fixed target
    mean includes half-credit ties. These are assumptions, never observed effects.
    """
    if (
        contexts < 2
        or simulations < 2
        or bootstraps < 2
        or comparisons_per_context < 1
        or not 0 <= tie_rate < 1
        or not 0 < latent_correlation < 1
    ):
        raise ValueError("Invalid precision simulation parameters")
    win_mean = (mean_score - tie_rate / 2) / (1 - tie_rate)
    if not 0 < win_mean < 1:
        raise ValueError("The target mean is incompatible with the chosen tie rate")
    rng = np.random.default_rng(seed)
    concentration = 1 / latent_correlation - 1
    widths, lower_bounds, covered, estimates = [], [], [], []
    for _ in range(simulations):
        probabilities = rng.beta(
            win_mean * concentration, (1 - win_mean) * concentration, size=contexts
        )
        shape = (contexts, comparisons_per_context)
        outcomes = (rng.random(shape) < probabilities[:, None]).astype(float)
        outcomes[rng.random(shape) < tie_rate] = 0.5
        context_means = outcomes.mean(axis=1)
        sampled = context_means[rng.integers(0, contexts, size=(bootstraps, contexts))]
        low, high = np.quantile(sampled.mean(axis=1), [0.025, 0.975])
        estimates.append(float(context_means.mean()))
        widths.append(float(high - low))
        lower_bounds.append(float(low))
        covered.append(bool(low <= mean_score <= high))
    return {
        "kind": "assumption_based_precision_simulation",
        "contexts": contexts,
        "mean_score": mean_score,
        "tie_rate": tie_rate,
        "latent_pre_tie_correlation": latent_correlation,
        "comparisons_per_context": comparisons_per_context,
        "simulations": simulations,
        "bootstrap_replicates_per_simulation": bootstraps,
        "seed": seed,
        "mean_estimate": float(np.mean(estimates)),
        "mean_interval_width": float(np.mean(widths)),
        "coverage": float(np.mean(covered)),
        "fraction_lower_bound_above_half": float(np.mean(np.array(lower_bounds) > 0.5)),
        "interpretation": (
            "Simulation under stated assumptions; not a study outcome or calibration gate"
        ),
    }
