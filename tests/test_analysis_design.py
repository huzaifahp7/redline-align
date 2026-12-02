import pytest

from redline_align.analysis.geometry import grade_geometry, single_grade_sensitive
from redline_align.analysis.precision import simulate_precision
from redline_align.schemas import DimensionScores


def test_exact_grade_geometry_respects_dominance_and_the_weight_bound(study):
    summary, gaps = grade_geometry(study)
    assert summary["grade_vectors"] == 243
    assert summary["unordered_pairs"] == 243 * 242 // 2
    assert summary["dominated_pairs"] + summary["tradeoff_pairs"] == len(gaps)
    assert summary["maximum_minimum_opposing_gap"] == 0.3
    assert summary["half_profile_l1_distance"] == 0.3
    counts = [r["eligible_reversals"] for r in summary["margin_diagnostics"]]
    assert counts == sorted(counts, reverse=True)
    assert counts[-1] > 0  # The margin does not make reversals mathematically impossible.


def test_single_grade_sensitivity_checks_both_candidates(study):
    chosen = DimensionScores(
        client_protection=2,
        commercial_alignment=2,
        negotiation_quality=2,
        counterparty_acceptability=2,
        deal_closing=2,
    )
    rejected = chosen.model_copy(update={"client_protection": 1})
    assert single_grade_sensitive(chosen, rejected, study.profiles["protect"].weights)
    zeros = DimensionScores(**dict.fromkeys(DimensionScores.model_fields, 0))
    assert not single_grade_sensitive(chosen, zeros, study.profiles["protect"].weights)
    with pytest.raises(ValueError):
        single_grade_sensitive(rejected, chosen, study.profiles["protect"].weights)


def test_precision_simulation_is_seeded_and_separates_contexts_from_comparisons():
    args = dict(contexts=12, mean_score=0.6, simulations=30, bootstraps=50, seed=31)
    result = simulate_precision(**args)
    assert result == simulate_precision(**args)
    assert result["contexts"] == 12
    assert result["comparisons_per_context"] == 4
    assert 0 < result["mean_interval_width"] <= 1
    assert 0 <= result["coverage"] <= 1
