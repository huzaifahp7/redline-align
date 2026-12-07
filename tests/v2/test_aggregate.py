"""Judge aggregation: min/max/mean scores, validity rules, incomplete candidates, duplicates."""

import pytest
from helpers import with_regime

from redline_align.schemas import Assessment, ConstraintCheck, DimensionScores, Provenance
from redline_align.v2.aggregate import combine
from redline_align.v2.config import DIMENSIONS, UndecidedError
from redline_align.v2.schemas import JudgeAssessment

JUDGES = ["judge/a", "judge/b"]
SCENARIO_OF = {"cand-1": "scn-1"}
PROVENANCE = Provenance(model="judge/a", request_id="req", prompt_hash="hash")
A_GRADES = (2, 1, 2, 0, 2)
B_GRADES = (1, 2, 2, 2, 0)


def _judge(judge: str, grades: tuple[int, ...], *, valid: bool = True, pass_index: int = 0):
    checks = [ConstraintCheck(constraint_id=f"g{i}", status="pass", evidence="e") for i in (1, 2)]
    assessment = Assessment(
        id=f"cand-1-{judge}-{pass_index}",
        candidate_id="cand-1",
        constraint_checks=checks,
        factual_support=valid,
        well_formed=True,
        scores=DimensionScores(**dict(zip(DIMENSIONS, grades, strict=True))),
        evidence={d: "e" for d in DIMENSIONS},
        provenance=PROVENANCE,
    )
    return JudgeAssessment(judge=judge, pass_index=pass_index, assessment=assessment)


@pytest.mark.parametrize(
    ("overrides", "expected"),
    [
        ({}, (1, 1, 2, 0, 0)),
        ({d: "max" for d in DIMENSIONS}, (2, 2, 2, 2, 2)),
        ({"commercial_alignment": "mean", "negotiation_quality": "mean"}, (1, 1.5, 2, 0, 0)),
    ],
)
def test_dimension_rules_take_min_max_or_mean(v2_study, overrides, expected):
    study = with_regime(v2_study, "regime1_min", **overrides)
    assessments = [_judge("judge/a", A_GRADES), _judge("judge/b", B_GRADES)]

    aggregated, incomplete = combine(
        assessments, study, "regime1_min", JUDGES, ["cand-1"], SCENARIO_OF
    )

    assert incomplete == []
    (agg,) = aggregated
    assert agg.scores == {d: float(v) for d, v in zip(DIMENSIONS, expected, strict=True)}
    assert agg.scenario_id == "scn-1"


def test_validity_min_needs_every_judge_and_max_needs_one(v2_study):
    assessments = [_judge("judge/a", A_GRADES, valid=False), _judge("judge/b", B_GRADES)]
    strict_study = with_regime(v2_study, "regime1_min", validity="min")

    (strict,), _ = combine(
        assessments, strict_study, "regime1_min", JUDGES, ["cand-1"], SCENARIO_OF
    )
    (lenient,), _ = combine(assessments, v2_study, "regime2_max", JUDGES, ["cand-1"], SCENARIO_OF)

    assert strict.valid is False
    assert lenient.valid is True


def test_shipped_regime1_drops_a_clause_only_when_every_judge_calls_it_invalid(v2_study):
    assessments = [_judge("judge/a", A_GRADES, valid=False), _judge("judge/b", B_GRADES)]

    (kept,), _ = combine(assessments, v2_study, "regime1_min", JUDGES, ["cand-1"], SCENARIO_OF)

    assert v2_study.resolved_regime("regime1_min")["validity"] == "max"
    assert kept.valid is True


def test_median_rule_takes_the_middle_grade_and_a_strict_majority_of_validity(v2_study):
    judges = ["judge/a", "judge/b", "judge/c"]
    assessments = [
        _judge("judge/a", A_GRADES, valid=False),
        _judge("judge/b", B_GRADES),
        _judge("judge/c", (2, 0, 2, 0, 2)),
    ]
    rule = {**dict.fromkeys(DIMENSIONS, "median"), "validity": "median"}

    (agg,), _ = combine(
        assessments, v2_study, "regime1_min", judges, ["cand-1"], SCENARIO_OF, rule=rule
    )

    assert agg.valid is True  # two of three judges say valid
    # Client protection counts each judge's grade times its validity: (0, 1, 2) -> median 1.
    assert agg.scores == {d: float(v) for d, v in zip(DIMENSIONS, (1, 1, 2, 0, 2), strict=True)}
    (tied,), _ = combine(
        assessments[:2], v2_study, "regime1_min", JUDGES, ["cand-1"], SCENARIO_OF, rule=rule
    )
    assert tied.valid is False  # one valid of two: a tie is invalid


def test_candidate_missing_a_judge_is_incomplete_not_dropped(v2_study):
    assessments = [_judge("judge/a", A_GRADES)]

    aggregated, incomplete = combine(
        assessments, v2_study, "regime1_min", JUDGES, ["cand-1"], SCENARIO_OF
    )

    assert aggregated == []
    assert incomplete == ["cand-1"]


def test_candidate_with_no_rows_is_incomplete(v2_study):
    assessments = [_judge("judge/a", A_GRADES), _judge("judge/b", B_GRADES)]

    aggregated, incomplete = combine(
        assessments,
        v2_study,
        "regime1_min",
        JUDGES,
        ["cand-1", "cand-2"],
        {"cand-1": "scn-1", "cand-2": "scn-1"},
    )

    assert [a.candidate_id for a in aggregated] == ["cand-1"]
    assert incomplete == ["cand-2"]


def test_other_pass_does_not_satisfy_the_judge_requirement(v2_study):
    assessments = [_judge("judge/a", A_GRADES), _judge("judge/b", B_GRADES, pass_index=1)]

    aggregated, incomplete = combine(
        assessments, v2_study, "regime1_min", JUDGES, ["cand-1"], SCENARIO_OF
    )

    assert aggregated == []
    assert incomplete == ["cand-1"]


def test_duplicate_candidate_judge_pass_raises(v2_study):
    assessments = [_judge("judge/a", A_GRADES), _judge("judge/a", B_GRADES)]

    with pytest.raises(ValueError, match="Duplicate"):
        combine(assessments, v2_study, "regime1_min", JUDGES, ["cand-1"], SCENARIO_OF)


def test_row_from_an_unlisted_judge_raises(v2_study):
    assessments = [_judge("judge/a", A_GRADES), _judge("judge/x", B_GRADES)]

    with pytest.raises(ValueError, match="judge/x"):
        combine(assessments, v2_study, "regime1_min", JUDGES, ["cand-1"], SCENARIO_OF)


def test_row_for_an_unlisted_candidate_raises(v2_study):
    assessments = [_judge("judge/a", A_GRADES), _judge("judge/b", B_GRADES)]

    with pytest.raises(ValueError, match="cand-1"):
        combine(assessments, v2_study, "regime1_min", JUDGES, ["cand-2"], SCENARIO_OF)


@pytest.mark.parametrize(("rule", "expected"), [("min", 0.0), ("max", 1.0), ("mean", 0.5)])
def test_client_protection_is_multiplied_by_each_judges_validity(v2_study, rule, expected):
    study = with_regime(v2_study, "regime1_min", client_protection=rule)
    assessments = [
        _judge("judge/a", (2, 0, 0, 0, 0), valid=False),
        _judge("judge/b", (1, 0, 0, 0, 0)),
    ]

    (agg,), _ = combine(assessments, study, "regime1_min", JUDGES, ["cand-1"], SCENARIO_OF)

    assert agg.scores["client_protection"] == expected


def test_single_judge_legal_correctness_is_its_protection_times_validity(v2_study):
    valid = _judge("judge/a", (2, 0, 0, 0, 0))
    invalid = _judge("judge/a", (2, 0, 0, 0, 0), valid=False)

    (kept,), _ = combine([valid], v2_study, "regime2_max", ["judge/a"], ["cand-1"], SCENARIO_OF)
    (dropped,), _ = combine(
        [invalid], v2_study, "regime2_max", ["judge/a"], ["cand-1"], SCENARIO_OF
    )

    assert (kept.scores["client_protection"], dropped.scores["client_protection"]) == (2.0, 0.0)


def test_undecided_regime_raises(v2_study):
    study = with_regime(v2_study, "regime3_domain", validity=None)

    with pytest.raises(UndecidedError, match="regimes.regime3_domain.validity"):
        combine([], study, "regime3_domain", JUDGES, [], SCENARIO_OF)
