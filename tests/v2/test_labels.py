"""Pair labels from grades and rankings, reversals, the signal table and agreement."""

import pytest

from redline_align.data.preferences import weighted_score
from redline_align.v2.config import DIMENSIONS, UndecidedError
from redline_align.v2.labels import (
    agreement,
    distinct_valid,
    find_reversals,
    grade_labels,
    listwise_labels,
    ranking_pairs,
    signal_table,
    single_ranking_labels,
    utility,
)
from redline_align.v2.schemas import Aggregated, PairLabel, Ranking, pair_id

A = (2, 2, 0, 0, 0)  # protect 0.65, close 0.35 under the shipped weights
B = (0, 0, 2, 2, 2)  # protect 0.35, close 0.65
CLAUSES = {"c1": "Clause one.", "c2": "Clause two.", "c3": "Clause three."}
SHOWN = {"s1": ["a", "b", "c"]}


def _agg(cid, grades, *, valid=True, pass_index=0, regime="regime1_min"):
    return Aggregated(
        candidate_id=cid,
        scenario_id="s1",
        regime=regime,
        pass_index=pass_index,
        valid=valid,
        scores={d: float(g) for d, g in zip(DIMENSIONS, grades, strict=True)},
    )


def _ranking(ranked, *, order="forward", repeat=0, profile="protect", judge="judge/rank"):
    return Ranking(
        id=f"{profile}-{order}-{repeat}-{judge}",
        scenario_id="s1",
        profile=profile,
        variant="base",
        order=order,
        repeat=repeat,
        judge=judge,
        ranked_ids=ranked,
    )


def _grid(ranked):
    """The eight rankings of one list: both profiles, two repeats, both display orders."""
    return [
        _ranking(ranked, order=order, repeat=repeat, profile=profile)
        for profile in ("protect", "close")
        for repeat in (0, 1)
        for order in ("forward", "reversed")
    ]


def _lab(a, b, winner, profile, source="listwise", scenario="s1", variant="base"):
    loser = b if winner == a else a
    return PairLabel(
        pair_id=pair_id(scenario, a, b),
        scenario_id=scenario,
        profile=profile,
        source=source,
        variant=variant,
        winner_id=winner,
        loser_id=loser,
        strength=1.0,
    )


def test_utility_equals_weighted_score_on_integer_grades(corpus, v2_study):
    assessment = corpus[2][0]
    for name in ("protect", "close"):
        profile = v2_study.profiles[name]
        expected = float(weighted_score(assessment, profile))
        assert utility(assessment.scores.model_dump(), profile.weights) == pytest.approx(expected)


def test_utility_reproduces_hand_computed_values(v2_study):
    grades_a = dict(zip(DIMENSIONS, A, strict=True))
    protect = v2_study.profiles["protect"].weights
    close = v2_study.profiles["close"].weights
    assert utility(grades_a, protect) == pytest.approx(0.65)
    assert utility(grades_a, close) == pytest.approx(0.35)


def test_reversal_is_labelled_under_both_profiles(decided_study):
    aggregated = [[_agg("c1", A), _agg("c2", B)]]

    labels = grade_labels(
        aggregated, CLAUSES, decided_study, "regime1_min", candidate_ids=["c1", "c2"]
    )

    assert [(lab.profile, lab.winner_id, lab.loser_id) for lab in labels] == [
        ("close", "c2", "c1"),
        ("protect", "c1", "c2"),
    ]
    assert all(lab.pair_id == pair_id("s1", "c1", "c2") for lab in labels)
    assert all(lab.strength == 0.3 for lab in labels)  # rounded, no float noise


def test_identical_grades_give_no_label(decided_study):
    aggregated = [[_agg("c1", A), _agg("c2", A)]]

    assert (
        grade_labels(aggregated, CLAUSES, decided_study, "regime1_min", candidate_ids=["c1", "c2"])
        == []
    )


def test_passes_that_disagree_on_the_winner_give_no_label(decided_study):
    pass0 = [_agg("c1", A), _agg("c2", B)]
    swapped = [_agg("c1", B, pass_index=1), _agg("c2", A, pass_index=1)]
    same = [_agg("c1", A, pass_index=1), _agg("c2", B, pass_index=1)]
    ids = ["c1", "c2"]

    assert (
        grade_labels([pass0, swapped], CLAUSES, decided_study, "regime1_min", candidate_ids=ids)
        == []
    )
    assert (
        len(grade_labels([pass0, same], CLAUSES, decided_study, "regime1_min", candidate_ids=ids))
        == 2
    )


def test_candidate_invalid_in_one_pass_is_excluded(decided_study):
    pass0 = [_agg("c1", A), _agg("c2", B)]
    pass1 = [_agg("c1", A, valid=False, pass_index=1), _agg("c2", B, pass_index=1)]

    labels = grade_labels(
        [pass0, pass1], CLAUSES, decided_study, "regime1_min", candidate_ids=["c1", "c2"]
    )

    assert labels == []


def test_later_duplicate_clause_is_dropped(decided_study):
    clauses = {
        "c1": "Cap  liability at 12 months.",
        "c2": "cap liability at 12 months.",
        "c3": "No cap.",
    }
    aggregated = [[_agg("c1", A), _agg("c2", B), _agg("c3", B)]]

    labels = grade_labels(
        aggregated, clauses, decided_study, "regime1_min", candidate_ids=["c1", "c2", "c3"]
    )

    assert {lab.winner_id for lab in labels} | {lab.loser_id for lab in labels} == {"c1", "c3"}
    assert len(labels) == 2  # c1 vs c3 under both profiles; c2 is a duplicate of c1


def _with_invalid_clauses(study, value):
    regimes = study.regimes.model_copy(update={"invalid_clauses": value})
    return study.model_copy(update={"regimes": regimes})


CLAUSES_WITH_INVALID = {
    "c1": "Cap liability.",
    "c2": "cap  LIABILITY.",
    "c3": "No cap.",
    "c4": "Other.",
}
AGGREGATED_WITH_INVALID = [
    _agg("c1", A),
    _agg("c2", A),
    _agg("c3", A, valid=False),
    _agg("c4", A),
]


def test_distinct_valid_exclude_keeps_first_id_per_clause_and_only_valid_ones(decided_study):
    assert distinct_valid(AGGREGATED_WITH_INVALID, CLAUSES_WITH_INVALID, decided_study) == {
        "s1": ["c1", "c4"]
    }


def test_distinct_valid_keep_zero_keeps_invalid_clauses_too(decided_study):
    study = _with_invalid_clauses(decided_study, "keep_zero")

    assert distinct_valid(AGGREGATED_WITH_INVALID, CLAUSES_WITH_INVALID, study) == {
        "s1": ["c1", "c3", "c4"]
    }


def test_distinct_valid_raises_while_invalid_clauses_is_undecided(v2_study):
    undecided = _with_invalid_clauses(v2_study, None)
    with pytest.raises(UndecidedError, match="regimes.invalid_clauses"):
        distinct_valid(AGGREGATED_WITH_INVALID, CLAUSES_WITH_INVALID, undecided)


def test_keep_zero_grade_labels_include_the_invalid_candidate(decided_study):
    study = _with_invalid_clauses(decided_study, "keep_zero")
    aggregated = [[_agg("c1", A), _agg("c2", B), _agg("c3", A, valid=False)]]

    labels = grade_labels(
        aggregated, CLAUSES, study, "regime1_min", candidate_ids=["c1", "c2", "c3"]
    )

    assert "c3" in {lab.winner_id for lab in labels} | {lab.loser_id for lab in labels}


def test_candidate_absent_from_a_pass_raises(decided_study):
    pass0 = [_agg("c1", A), _agg("c2", B)]
    pass1 = [_agg("c1", A, pass_index=1)]

    with pytest.raises(ValueError, match="absent"):
        grade_labels(
            [pass0, pass1], CLAUSES, decided_study, "regime1_min", candidate_ids=["c1", "c2"]
        )


def test_passes_need_distinct_single_pass_indexes(decided_study):
    pass0 = [_agg("c1", A), _agg("c2", B)]
    mixed = [_agg("c1", A), _agg("c2", B, pass_index=1)]

    with pytest.raises(ValueError, match="exactly one pass_index"):
        grade_labels([mixed], CLAUSES, decided_study, "regime1_min", candidate_ids=["c1", "c2"])
    with pytest.raises(ValueError, match="distinct"):
        grade_labels(
            [pass0, pass0], CLAUSES, decided_study, "regime1_min", candidate_ids=["c1", "c2"]
        )


def test_grade_regime_must_match_the_source(decided_study):
    aggregated = [[_agg("c1", A, regime="regime2_max"), _agg("c2", B, regime="regime2_max")]]

    with pytest.raises(ValueError, match="regime"):
        grade_labels(aggregated, CLAUSES, decided_study, "regime1_min", candidate_ids=["c1", "c2"])


def test_grade_strength_is_rounded_to_nine_places(decided_study):
    aggregated = [[_agg("c1", A), _agg("c2", B)]]

    labels = grade_labels(
        aggregated, CLAUSES, decided_study, "regime1_min", candidate_ids=["c1", "c2"]
    )

    assert all(lab.strength == round(lab.strength, 9) for lab in labels)


def test_ranking_pairs_gives_the_higher_ranked_id_per_sorted_pair():
    winners = ranking_pairs(_ranking(["b", "a", "c"]))

    assert winners == {("a", "b"): "b", ("a", "c"): "a", ("b", "c"): "b"}


def test_listwise_label_needs_all_four_rankings_to_agree(v2_study):
    labels = listwise_labels(_grid(["a", "b", "c"]), v2_study, "base", SHOWN)

    strengths = {
        (lab.winner_id, lab.loser_id): lab.strength for lab in labels if lab.profile == "protect"
    }
    assert strengths == {("a", "b"): 1.0, ("a", "c"): 2.0, ("b", "c"): 1.0}
    assert all(lab.source == "listwise" for lab in labels)


def test_one_dissenting_ranking_removes_only_the_pairs_it_flips(v2_study):
    rankings = _grid(["a", "b", "c"])
    rankings[3] = _ranking(["a", "c", "b"], order="reversed", repeat=1)

    labels = {
        (lab.winner_id, lab.loser_id): lab
        for lab in listwise_labels(rankings, v2_study, "base", SHOWN)
        if lab.profile == "protect"
    }

    assert set(labels) == {("a", "b"), ("a", "c")}
    assert labels[("a", "b")].strength == pytest.approx((1 + 1 + 1 + 2) / 4)
    assert labels[("a", "c")].strength == pytest.approx((2 + 2 + 2 + 1) / 4)


def test_missing_ranking_raises(v2_study):
    with pytest.raises(ValueError, match="missing"):
        listwise_labels(_grid(["a", "b", "c"])[:7], v2_study, "base", SHOWN)


def test_ranking_must_rank_exactly_the_shown_ids(v2_study):
    rankings = _grid(["a", "b", "c"])
    rankings[0] = _ranking(["a", "b"])

    with pytest.raises(ValueError, match="exactly the shown"):
        listwise_labels(rankings, v2_study, "base", SHOWN)


def test_ranking_of_an_unshown_scenario_raises(v2_study):
    stray = _ranking(["a", "b", "c"], profile="protect", repeat=0).model_copy(
        update={"scenario_id": "s9"}
    )

    with pytest.raises(ValueError, match="not shown"):
        listwise_labels([*_grid(["a", "b", "c"]), stray], v2_study, "base", SHOWN)


def test_listwise_rejects_mixed_judges_and_duplicate_rankings(v2_study):
    mixed = [_ranking(["a", "b", "c"]), _ranking(["a", "b", "c"], repeat=1, judge="judge/other")]
    duplicate = [_ranking(["a", "b", "c"]), _ranking(["b", "a", "c"])]

    with pytest.raises(ValueError, match="one judge"):
        listwise_labels(mixed, v2_study, "base", SHOWN)
    with pytest.raises(ValueError, match="Duplicate"):
        listwise_labels(duplicate, v2_study, "base", SHOWN)


def test_single_ranking_labels_use_only_the_forward_order_of_one_repeat():
    forward = [_ranking(["a", "c", "b"], repeat=2, profile=p) for p in ("protect", "close")]
    reverse = [
        _ranking(["a", "b", "c"], order="reversed", repeat=2, profile=p)
        for p in ("protect", "close")
    ]

    labels = single_ranking_labels([*forward, *reverse], "base", 2, SHOWN)

    assert {(lab.winner_id, lab.loser_id) for lab in labels if lab.profile == "close"} == {
        ("a", "b"),
        ("a", "c"),
        ("c", "b"),
    }


def test_agreement_counts_missing_labels_as_disagreement(v2_study):
    labels = listwise_labels(_grid(["a", "b", "c"]), v2_study, "base", SHOWN)
    check = single_ranking_labels(
        [_ranking(["a", "c", "b"], repeat=2, profile=p) for p in ("protect", "close")],
        "base",
        2,
        SHOWN,
    )

    assert len(labels) == 6
    assert agreement(labels, check) == (4, 6)  # b>c is reversed in the check
    assert agreement(labels, []) == (0, 6)


def test_agreement_rejects_mixed_variants(v2_study):
    labels = [_lab("a", "b", "a", "protect", variant="base")]
    check = [_lab("a", "b", "a", "protect", variant="sharpened")]

    with pytest.raises(ValueError, match="variant"):
        agreement(labels, check)


def test_grade_pass_agreement_counts_same_winner_only(decided_study):
    ids = ["c1", "c2"]
    labels = grade_labels(
        [[_agg("c1", A), _agg("c2", B)]], CLAUSES, decided_study, "regime1_min", candidate_ids=ids
    )
    extra_pass = [_agg("c1", A, pass_index=1), _agg("c2", B, pass_index=1)]
    extra = grade_labels([extra_pass], CLAUSES, decided_study, "regime1_min", candidate_ids=ids)
    flipped = [
        lab.model_copy(update={"winner_id": lab.loser_id, "loser_id": lab.winner_id})
        for lab in extra
    ]

    assert agreement(labels, extra) == (2, 2)
    assert agreement(labels, flipped) == (0, 2)


def test_reversals_need_both_profiles_and_different_winners():
    labels = [
        _lab("a", "b", "a", "protect"),
        _lab("a", "b", "b", "close"),  # reversal
        _lab("a", "c", "a", "protect"),
        _lab("a", "c", "a", "close"),  # same winner
        _lab("b", "c", "b", "protect"),  # one profile only
    ]

    reversals = find_reversals(labels)

    assert [(r.pair_id, r.protect_winner_id, r.close_winner_id) for r in reversals] == [
        (pair_id("s1", "a", "b"), "a", "b"),
    ]


def test_reversals_reject_mixed_sources():
    labels = [_lab("a", "b", "a", "protect"), _lab("a", "b", "b", "close", source="regime1_min")]

    with pytest.raises(ValueError):
        find_reversals(labels)


def test_reversals_reject_mixed_variants():
    labels = [_lab("a", "b", "a", "protect"), _lab("a", "b", "b", "close", variant="sharpened")]

    with pytest.raises(ValueError, match="variant"):
        find_reversals(labels)


def test_signal_table_counts_on_a_small_set():
    labels = [
        _lab("a", "b", "a", "protect"),
        _lab("a", "b", "b", "close"),
        _lab("a", "c", "a", "protect"),
        _lab("a", "c", "a", "close"),
        _lab("b", "c", "b", "protect"),
        _lab("x", "y", "x", "protect", scenario="s2"),
        _lab("x", "y", "y", "close", scenario="s2"),
    ]

    assert signal_table(labels) == {
        "labeled_pairs": 4,
        "valid_pairs": None,
        "labeled_both_profiles": 3,
        "opposing": 2,
        "contexts_with_reversal": 2,
        "protect_labels": 4,
        "close_labels": 3,
    }
    assert signal_table(labels, n_valid_pairs=6)["valid_pairs"] == 6
