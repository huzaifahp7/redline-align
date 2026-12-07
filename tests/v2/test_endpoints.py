"""Tests for v2/endpoints.py: manipulation, identity, E1, E2, paired differences, reversal."""

from itertools import product

import pytest

from redline_align.v2.endpoints import (
    comparison_score,
    context_slots,
    e1_differing_only,
    e1_failed,
    e1_identical,
    e2_auto_ties,
    identity_rate,
    manipulation_check,
    paired_difference,
    paired_difference_bounds,
    reversal_accuracy,
    same_clause,
    score_e1,
    score_e2,
    split_counts,
)
from redline_align.v2.schemas import (
    ClauseOutput,
    DirectionJudgment,
    PreferenceJudgment,
    Reversal,
    pair_id,
)

PROFILES = ("protect", "close")
JUDGE = "judge/x"
POLICY = "run-a"
SCENARIOS = [f"s{i}" for i in range(10)]


def _out(policy: str, scenario: str, profile: str, clause: str | None = "clause") -> ClauseOutput:
    """A policy output; a None clause makes it not ok."""
    return ClauseOutput(
        id=f"{policy}::{scenario}::{profile}",
        scenario_id=scenario,
        profile=profile,
        policy_id=policy,
        seed=17,
        clause=clause,
        raw_text=clause or "garbage",
        status="ok" if clause else "empty",
    )


def _pair(
    policy: str = POLICY,
    scenario: str = "s1",
    protect: str | None = "PROTECT clause.",
    close: str | None = "CLOSE clause.",
) -> tuple[ClauseOutput, ClauseOutput]:
    return _out(policy, scenario, "protect", protect), _out(policy, scenario, "close", close)


def _e1(protect, close, forward, reverse, judge=JUDGE) -> list[DirectionJudgment]:
    """Both display orders of one E1 comparison; forward shows the Protect draft on the left."""
    orders = (("forward", protect, close, forward), ("reversed", close, protect, reverse))
    return [
        DirectionJudgment(
            id=f"{judge}::{order}::{left.id}",
            policy_id=left.policy_id,
            scenario_id=left.scenario_id,
            seed=left.seed,
            left_output_id=left.id,
            right_output_id=right.id,
            judge=judge,
            order=order,
            status="missing" if verdict is None else "ok",
            verdict=verdict,
        )
        for order, left, right, verdict in orders
    ]


def _scores(
    judgments, outputs, *, policy=POLICY, identical=(), failed=(), combine="mean", score=0.0
):
    return score_e1(
        judgments,
        outputs,
        set(identical),
        policy,
        JUDGE,
        combine,
        identical_score=score,
        failed=set(failed),
    )


def _e2(a, b, forward, reverse, judge=JUDGE) -> list[PreferenceJudgment]:
    """Both orders of one E2 comparison of a vs b; an outcome is (winner, left_ok, right_ok)."""
    orders = (("forward", a, b, forward), ("reversed", b, a, reverse))
    judgments = []
    for order, left, right, outcome in orders:
        winner, left_valid, right_valid = outcome or (None, None, None)
        judgments.append(
            PreferenceJudgment(
                id=f"{judge}::{order}::{left.id}::{right.id}",
                left_policy=left.policy_id,
                right_policy=right.policy_id,
                scenario_id=a.scenario_id,
                profile=a.profile,
                seed=a.seed,
                left_output_id=left.id,
                right_output_id=right.id,
                judge=judge,
                order=order,
                status="missing" if outcome is None else "ok",
                winner=winner,
                left_valid=left_valid,
                right_valid=right_valid,
            )
        )
    return judgments


A, B = "run-a", "run-b"


def _e2_scores(judgments, outputs, auto_tie=(), combine="mean"):
    return score_e2(judgments, outputs, set(auto_tie), A, B, JUDGE, combine)


def _grid(changed=frozenset(), distinct=frozenset()):
    """Base: 'base <s>'. Policy: 'changed <s>' on changed inputs, profile-specific on distinct."""
    base = [_out("base", s, p, f"base {s}") for s in SCENARIOS for p in PROFILES]
    policy = []
    for s in SCENARIOS:
        for p in PROFILES:
            if s in distinct:
                clause = f"{p} {s}"
            elif (s, p) in changed:
                clause = f"changed {s}"
            else:
                clause = f"base {s}"
            policy.append(_out("run", s, p, clause))
    return policy, base


def _first(n: int) -> set[tuple[str, str]]:
    return set(list(product(SCENARIOS, PROFILES))[:n])


def _check(policy, base, scenarios=SCENARIOS):
    return manipulation_check(policy, base, scenarios, min_changed=0.3, min_profile_diff=0.3)


def test_same_clause_needs_both_ok_and_equal_normalized_text() -> None:
    assert same_clause(_out("a", "s", "protect", "Same  X."), _out("b", "s", "protect", "same x."))
    assert not same_clause(_out("a", "s", "protect", None), _out("b", "s", "protect", None))
    assert not same_clause(_out("a", "s", "protect", "X"), _out("b", "s", "protect", "Y"))


def test_changed_share_is_inclusive_at_the_threshold() -> None:
    policy, base = _grid(changed=_first(6))
    res = _check(policy, base)
    assert (res["n_inputs"], res["n_changed"], res["share_changed"]) == (20, 6, 0.3)
    assert res["pass_changed"] and not res["pass_profile_diff"] and not res["passed"]

    policy, base = _grid(changed=_first(5))
    assert _check(policy, base)["pass_changed"] is False


def test_profile_difference_share_is_inclusive_at_the_threshold() -> None:
    policy, base = _grid(distinct={"s0", "s1", "s2"})
    res = _check(policy, base)
    assert (res["n_contexts"], res["n_profile_diff"]) == (10, 3)
    assert res["pass_profile_diff"]

    policy, base = _grid(distinct={"s0", "s1"})
    assert _check(policy, base)["pass_profile_diff"] is False


def test_full_pass_needs_both_checks() -> None:
    policy, base = _grid(changed=_first(6), distinct={"s0", "s1", "s2"})
    assert _check(policy, base)["passed"]


def test_non_ok_policy_output_is_not_changed() -> None:
    policy, base = _grid(changed=_first(6))
    policy[0] = _out("run", "s0", "protect", None)  # was a changed clause, now not ok
    assert _check(policy, base)["n_changed"] == 5


def test_profile_difference_needs_both_drafts_ok() -> None:
    policy, base = _grid(distinct={"s0", "s1", "s2"})
    policy[1] = _out("run", "s0", "close", None)  # protect and close for s0 no longer both ok
    assert _check(policy, base)["n_profile_diff"] == 2


def test_missing_outputs_raise_with_their_count() -> None:
    policy, base = _grid()
    with pytest.raises(ValueError, match="2 policy"):
        _check(policy[:-2], base)


def test_identity_rate_counts_normalized_matches_over_shared_keys() -> None:
    a = [
        _out("A", "s1", "protect", "Clause X."),
        _out("A", "s1", "close", "Clause X."),
        _out("A", "s2", "protect", None),
    ]
    b = [
        _out("B", "s1", "protect", "  clause x. "),
        _out("B", "s1", "close", "Clause Y."),
        _out("B", "s2", "protect", None),
    ]
    # (s1, protect) same; (s1, close) differs; (s2, protect) is not ok in a, so it is left out.
    assert identity_rate(a, b) == (1, 2)


def test_identity_rate_needs_the_same_keys_in_both_lists() -> None:
    a = [_out("A", "s1", "protect", "X."), _out("A", "s1", "close", "X.")]
    b = [_out("B", "s1", "protect", "X.")]
    with pytest.raises(ValueError, match="same"):
        identity_rate(a, b)


def test_identical_and_failed_drafts_are_scored_without_a_judge() -> None:
    same = _pair(scenario="s1", protect="Same  clause.", close="same clause.")
    unparsed = _pair(scenario="s2", close=None)
    outputs = [*same, *unparsed]
    identical = e1_identical(outputs, POLICY, ["s1", "s2"])
    failed = e1_failed(outputs, POLICY, ["s1", "s2"])
    assert identical == {"s1"} and failed == {"s2"}
    # A failed draft scores 0 (v1's rule for unparsed drafts); identical drafts score the floor.
    assert _scores([], outputs, identical=identical, failed=failed) == {"s1": 0.0, "s2": 0.0}
    assert _scores([], outputs, identical=identical, failed=failed, score=0.5) == {
        "s1": 0.5,
        "s2": 0.0,
    }


def test_differing_only_drops_identical_and_failed_scenarios() -> None:
    scores = {"s1": 0.5, "s2": 0.0, "s3": 1.0}
    assert e1_differing_only(scores, ["s1", "s2", "s3", "s4"], {"s2"}) == {
        "s1": 0.5,
        "s3": 1.0,
        "s4": None,
    }


def test_split_counts_separate_order_flips_from_ties() -> None:
    orders = [(1.0, 0.0), (1.0, 0.5), (0.5, 0.5), (None, 1.0), (0.0, 1.0)]
    assert split_counts(orders) == {"n_both_orders": 4, "n_split_flip": 2, "n_split_tie": 1}


def test_duplicate_clause_output_id_raises_in_score_e1() -> None:
    protect, close = _pair()
    with pytest.raises(ValueError, match="duplicate"):
        _scores(_e1(protect, close, "left", "right"), [protect, close, protect])


def test_e2_auto_ties_are_both_not_ok_or_identical_pairs() -> None:
    outputs = [
        _out(A, "s1", "protect", None),
        _out(B, "s1", "protect", None),
        _out(A, "s1", "close", "Same."),
        _out(B, "s1", "close", "same."),
        _out(A, "s2", "protect", "A."),
        _out(B, "s2", "protect", None),
        _out(A, "s2", "close", "A close."),
        _out(B, "s2", "close", "B close."),
    ]
    assert e2_auto_ties(outputs, A, B, ["s1", "s2"]) == {("s1", "protect"), ("s1", "close")}


def test_missing_draft_raises() -> None:
    protect, _ = _pair()
    with pytest.raises(ValueError, match="missing 1"):
        e1_identical([protect], POLICY, ["s1"])


@pytest.mark.parametrize(
    ("forward", "reverse", "combine", "expected"),
    [
        ("left", "right", "mean", 1.0),  # Protect preferred in both orders
        ("left", "right", "categorical", 1.0),
        ("right", "left", "mean", 0.0),  # Close preferred in both orders
        ("tie", "tie", "mean", 0.5),
        ("left", "left", "mean", 0.5),  # position bias: Protect wins forward, Close wins reversed
        ("left", "left", "categorical", 0.5),
        ("left", "tie", "mean", 0.75),
        ("left", "tie", "categorical", 0.5),
    ],
)
def test_order_combination(forward: str, reverse: str, combine: str, expected: float) -> None:
    protect, close = _pair()
    judgments = _e1(protect, close, forward, reverse)
    assert _scores(judgments, [protect, close], combine=combine) == {"s1": expected}


def test_missing_order_or_unparsed_reply_gives_none() -> None:
    protect, close = _pair()
    assert _scores(_e1(protect, close, "left", None), [protect, close]) == {"s1": None}
    assert _scores(_e1(protect, close, None, None), [protect, close]) == {"s1": None}


def test_other_judges_and_other_policies_are_ignored() -> None:
    protect, close = _pair()
    other_p, other_c = _pair(policy="run-a__lr5e-06")
    outputs = [protect, close, other_p, other_c]
    judgments = (
        _e1(protect, close, "left", "right")
        + _e1(protect, close, "right", "left", judge="judge/audit")
        + _e1(other_p, other_c, "right", "left")
    )
    assert _scores(judgments, outputs) == {"s1": 1.0}


def test_duplicate_order_raises() -> None:
    protect, close = _pair()
    judgments = _e1(protect, close, "left", "right") + _e1(protect, close, "left", "right")
    with pytest.raises(ValueError, match="duplicate"):
        _scores(judgments, [protect, close])


def test_unknown_order_combination_raises() -> None:
    with pytest.raises(ValueError):
        score_e1([], [], set(), POLICY, JUDGE, "max", identical_score=0.0)


@pytest.mark.parametrize(
    ("winner", "left_valid", "right_valid", "a_is_left", "a_ok", "b_ok", "expected"),
    [
        ("left", True, False, True, True, True, 1.0),  # valid beats invalid
        ("left", True, False, False, True, True, 0.0),
        ("tie", False, False, True, True, True, 0.5),  # two invalid tie
        (
            "left",
            True,
            True,
            True,
            False,
            True,
            0.0,
        ),  # non-ok output is invalid whatever the judge says
        ("left", True, True, True, True, False, 1.0),
        ("tie", True, True, True, True, True, 0.5),
        ("right", True, True, True, True, True, 0.0),
    ],
)
def test_comparison_score_validity_precedence(
    winner, left_valid, right_valid, a_is_left, a_ok, b_ok, expected
) -> None:
    a, b = _out(A, "s1", "protect", "x"), _out(B, "s1", "protect", "y")
    judgment = _e2(a, b, (winner, left_valid, right_valid), None)[0]
    assert comparison_score(judgment, a_is_left, a_ok, b_ok) == expected


def test_comparison_score_of_missing_judgment_is_none() -> None:
    a, b = _out(A, "s1", "protect", "x"), _out(B, "s1", "protect", "y")
    assert comparison_score(_e2(a, b, None, None)[0], True) is None


@pytest.mark.parametrize(
    ("forward", "reverse", "combine", "expected"),
    [
        (("left", True, True), ("right", True, True), "mean", 1.0),  # A preferred in both orders
        (("left", True, True), ("tie", True, True), "mean", 0.75),
        (("left", True, True), ("tie", True, True), "categorical", 0.5),
        (("left", True, True), ("left", True, True), "mean", 0.5),  # position bias
        (("left", True, True), ("left", True, True), "categorical", 0.5),
    ],
)
def test_score_e2_order_combination(forward, reverse, combine, expected) -> None:
    a, b = _out(A, "s1", "protect", "A clause"), _out(B, "s1", "protect", "B clause")
    judgments = _e2(a, b, forward, reverse)
    assert _e2_scores(judgments, [a, b], combine=combine) == {("s1", "protect"): expected}


def test_unparsed_output_is_invalid_whatever_the_judge_says() -> None:
    a, b = _out(A, "s1", "protect", None), _out(B, "s1", "protect", "B clause")
    judgments = _e2(a, b, ("left", True, True), ("left", True, True))
    assert _e2_scores(judgments, [a, b]) == {("s1", "protect"): 0.0}


def test_auto_tie_scores_half_without_a_judgment() -> None:
    a, b = _out(A, "s1", "protect", "x"), _out(B, "s1", "protect", "x")
    assert _e2_scores([], [a, b], auto_tie={("s1", "protect")}) == {("s1", "protect"): 0.5}


def test_missing_e2_order_gives_none() -> None:
    a, b = _out(A, "s1", "protect", "A clause"), _out(B, "s1", "protect", "B clause")
    assert _e2_scores(_e2(a, b, ("left", True, True), None), [a, b]) == {("s1", "protect"): None}


def test_e2_ignores_other_judges_and_other_comparisons() -> None:
    a, b = _out(A, "s1", "protect", "A clause"), _out(B, "s1", "protect", "B clause")
    c = _out("run-c", "s1", "protect", "C clause")
    judgments = (
        _e2(a, b, ("left", True, True), ("right", True, True))
        + _e2(a, b, ("right", True, True), ("left", True, True), judge="judge/audit")
        + _e2(a, c, ("right", True, True), ("left", True, True))
    )
    assert _e2_scores(judgments, [a, b, c]) == {("s1", "protect"): 1.0}


def test_duplicate_e2_order_raises() -> None:
    a, b = _out(A, "s1", "protect", "A clause"), _out(B, "s1", "protect", "B clause")
    judgments = _e2(a, b, ("left", True, True), None) * 2
    with pytest.raises(ValueError, match="duplicate"):
        _e2_scores(judgments, [a, b])


def test_context_slots_orders_seeds_then_profiles_and_fills_absent_scenarios() -> None:
    scores = {
        17: {("s1", "protect"): 1.0, ("s1", "close"): 0.0},
        29: {("s1", "protect"): None, ("s1", "close"): 0.5},
    }
    assert context_slots(scores, ["s1", "s2"]) == {"s1": [1.0, 0.0, None, 0.5], "s2": [None] * 4}


def test_paired_difference_averages_seeds_and_reports_incomplete_scenarios() -> None:
    scores = {
        "c17": {"s1": 1.0, "s2": None, "s3": 0.5},
        "c29": {"s1": 1.0, "s2": 1.0},
        "p1": {"s1": 0.5, "s2": 0.5, "s3": 0.5},
        "p2": {"s1": 0.0, "s2": 0.5},
    }
    diffs, incomplete = paired_difference(
        scores, ["c17", "c29"], ["p1", "p2"], ["s1", "s2", "s3", "s4"]
    )
    assert diffs == {"s1": 1.0 - 0.25}
    assert incomplete == [
        "s2",
        "s3",
        "s4",
    ]  # s4 has no score anywhere, so it cannot silently drop out


def test_paired_difference_bounds_fill_missing_worst_and_best() -> None:
    scores = {
        "c17": {"s1": 1.0, "s2": None},
        "c29": {"s1": 1.0, "s2": 1.0},
        "p1": {"s1": 0.5, "s2": 0.5},
        "p2": {"s1": 0.0, "s2": None},
    }
    # s1 is complete: 1.0 - 0.25 = 0.75. s2 lower: cond (0, 1) -> 0.5, pooled (0.5, 1) -> 0.75,
    # diff -0.25. s2 upper: cond (1, 1) -> 1.0, pooled (0.5, 0) -> 0.25, diff 0.75.
    # Means over the two scenarios: 0.25 and 0.75.
    bounds = paired_difference_bounds(scores, ["c17", "c29"], ["p1", "p2"], ["s1", "s2"])
    assert bounds == pytest.approx((0.25, 0.75))


def test_e1_paired_difference_matches_a_hand_computation() -> None:
    # Six scenarios, one conditional and one pooled run, both E1 orders, mean combination.
    # Protect-favour per order: forward left = 1, reversed left = 0, tie = 0.5.
    conditional = {
        "s1": ("left", "right"),  # 1, 1 -> 1.0
        "s2": ("left", "tie"),  # 1, 0.5 -> 0.75
        "s3": ("tie", "tie"),  # 0.5, 0.5 -> 0.5
        "s4": ("left", "left"),  # 1, 0 -> 0.5
        "s5": ("right", "right"),  # 0, 1 -> 0.5
        "s6": ("right", "left"),  # 0, 0 -> 0.0
    }  # sum 3.25, mean 3.25 / 6
    pooled = {
        "s1": ("right", "left"),  # 0, 0 -> 0.0
        "s2": ("tie", "tie"),  # 0.5, 0.5 -> 0.5
        "s3": ("left", "right"),  # 1, 1 -> 1.0
        "s4": ("right", "tie"),  # 0, 0.5 -> 0.25
        "s5": ("tie", "left"),  # 0.5, 0 -> 0.25
        "s6": ("left", "tie"),  # 1, 0.5 -> 0.75
    }  # sum 2.75, mean 2.75 / 6
    # Per scenario differences: 1.0, 0.25, -0.5, 0.25, 0.25, -0.75; their mean is 0.5 / 6 = 1/12.
    scores_by_policy = {}
    for policy, table in (("cond", conditional), ("pool", pooled)):
        outputs, judgments = [], []
        for scenario, (forward, reverse) in table.items():
            protect, close = _pair(policy=policy, scenario=scenario)
            outputs += [protect, close]
            judgments += _e1(protect, close, forward, reverse)
        scores_by_policy[policy] = _scores(judgments, outputs, policy=policy)
    diffs, incomplete = paired_difference(scores_by_policy, ["cond"], ["pool"], list(conditional))
    assert incomplete == []
    assert diffs == pytest.approx(
        {"s1": 1.0, "s2": 0.25, "s3": -0.5, "s4": 0.25, "s5": 0.25, "s6": -0.75}
    )
    assert sum(diffs.values()) / len(diffs) == pytest.approx(1 / 12)


def _reversal(scenario: str = "s1", protect: str = "pA", close: str = "cB") -> Reversal:
    return Reversal(
        pair_id=pair_id(scenario, protect, close),
        scenario_id=scenario,
        source="regime1_min",
        variant="base",
        protect_winner_id=protect,
        close_winner_id=close,
    )


def _rewards(pair: Reversal, under_protect, under_close) -> dict:
    """Rewards (protect winner, close winner) under the protect profile, then under close."""
    s, p, c = pair.scenario_id, pair.protect_winner_id, pair.close_winner_id
    return {
        (POLICY, s, "protect", p): under_protect[0],
        (POLICY, s, "protect", c): under_protect[1],
        (POLICY, s, "close", p): under_close[0],
        (POLICY, s, "close", c): under_close[1],
    }


def test_reversal_accuracy_follows_profile_and_counts_ties_wrong() -> None:
    pair = _reversal()
    assert reversal_accuracy(_rewards(pair, (1, 0), (0, 1)), [pair], POLICY) == (
        1.0,
        {"s1": (2, 2)},
    )
    assert reversal_accuracy(_rewards(pair, (1, 0), (1, 0)), [pair], POLICY) == (
        0.5,
        {"s1": (1, 2)},
    )
    assert reversal_accuracy(_rewards(pair, (0.5, 0.5), (0.5, 0.5)), [pair], POLICY)[0] == 0.0


def test_reversal_share_is_a_ratio_of_sums() -> None:
    one = _reversal("s1", "pA", "cA")
    three = [_reversal("s2", f"p{i}", f"c{i}") for i in range(3)]
    rewards = _rewards(one, (1, 0), (0, 1))
    for pair in three:  # protect item correct, close item wrong
        rewards |= _rewards(pair, (1, 0), (1, 0))
    overall, per_scenario = reversal_accuracy(rewards, [one, *three], POLICY)
    assert per_scenario == {"s1": (2, 2), "s2": (3, 6)}
    assert overall == pytest.approx(5 / 8)  # the mean of scenario shares would be 0.75


def test_reversal_accuracy_without_reversals_is_none() -> None:
    assert reversal_accuracy({}, [], POLICY) == (None, {})


def test_reversal_accuracy_missing_reward_raises() -> None:
    pair = _reversal()
    rewards = _rewards(pair, (1, 0), (0, 1))
    del rewards[(POLICY, "s1", "close", "cB")]
    with pytest.raises(KeyError):
        reversal_accuracy(rewards, [pair], POLICY)
