import pytest

from redline_align.evaluation.judging import balanced_orders, canonical_judgment
from redline_align.evaluation.metrics import summarize_comparison


def judgment(tx="tx-1", profile="protect", seed=17, **overrides):
    values = dict(
        id=f"{tx}/{profile}/{seed}",
        comparison_id="primary",
        transaction_id=tx,
        profile=profile,
        seed=seed,
        left_output_id="left-output",
        right_output_id="right-output",
        judge="fixture",
        order="original",
        swapped=False,
        a_valid=True,
        b_valid=True,
        winner="A",
        evidence="Fixture evidence",
    )
    return canonical_judgment(**(values | overrides))


def test_reversing_presentation_preserves_winner():
    original = judgment()
    reversed_order = judgment(swapped=True, winner="B")
    assert original.winner == reversed_order.winner == "left"


def test_validity_overrides_preference_and_both_invalid_tie():
    assert judgment(a_valid=False, b_valid=True).winner == "right"
    assert judgment(a_valid=False, b_valid=False).winner == "tie"


def test_position_assignment_is_balanced_and_stable():
    ids = [str(i) for i in range(13)]
    orders = balanced_orders(ids, 19)
    assert sum(orders.values()) == 6
    assert orders == balanced_orders(ids[::-1], 19)


def test_transaction_bootstrap_does_not_treat_repeats_as_independent(study):
    txs, profiles, seeds = ["tx-1", "tx-2"], ["protect", "close"], [17, 29]
    rows = [
        judgment(tx, p, s, winner="A" if tx == "tx-1" else "B")
        for tx in txs
        for p in profiles
        for s in seeds
    ]
    result = summarize_comparison(
        rows, transaction_ids=txs, profiles=profiles, seeds=seeds, analysis=study.analysis
    )
    assert result["win_rate"] == 0.5
    assert result["confidence_interval"] == [0.0, 1.0]
    assert result["n_transactions"] == 2
    assert result["completed_comparisons"] == 8


def test_missing_judgments_cannot_turn_into_ties_or_complete_case_estimates(study):
    result = summarize_comparison(
        [judgment()],
        transaction_ids=["tx-1", "tx-2"],
        profiles=["protect"],
        seeds=[17],
        analysis=study.analysis,
    )
    assert result["status"] == "incomplete"
    assert result["win_rate"] is None
    assert result["confidence_interval"] is None
    assert result["validity_rate_difference_confidence_interval"] is None
    assert result["ties"] == 0
    assert result["missing_outcome_bounds"] == [0.5, 1.0]


def test_validity_interval_keeps_all_repeats_within_their_transaction(study):
    txs, profiles, seeds = ["tx-1", "tx-2"], ["protect", "close"], [17, 29]
    rows = [
        judgment(tx, profile, seed, a_valid=tx == "tx-1", b_valid=tx == "tx-2")
        for tx in txs
        for profile in profiles
        for seed in seeds
    ]
    result = summarize_comparison(
        rows, transaction_ids=txs, profiles=profiles, seeds=seeds, analysis=study.analysis
    )
    assert result["validity_rate_difference"] == 0
    assert result["validity_rate_difference_confidence_interval"] == [-1.0, 1.0]


def test_duplicate_or_mixed_judges_fail(study):
    with pytest.raises(ValueError, match="duplicate"):
        summarize_comparison(
            [judgment(), judgment()],
            transaction_ids=["tx-1"],
            profiles=["protect"],
            seeds=[17],
            analysis=study.analysis,
        )
    with pytest.raises(ValueError, match="separately"):
        summarize_comparison(
            [judgment(), judgment("tx-2", judge="different")],
            transaction_ids=["tx-1", "tx-2"],
            profiles=["protect"],
            seeds=[17],
            analysis=study.analysis,
        )
