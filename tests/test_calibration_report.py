import pytest

from redline_align.data.calibration_report import calibration_report
from redline_align.schemas import DimensionScores


@pytest.mark.parametrize(
    ("a", "b", "relation", "reversals"),
    [
        ([2, 2, 2, 2, 2], [1, 1, 1, 1, 1], "a_dominates", 0),
        ([1, 1, 1, 1, 1], [2, 2, 2, 2, 2], "b_dominates", 0),
        ([1, 1, 1, 1, 1], [1, 1, 1, 1, 1], "identical_grades", 0),
        ([2, 0, 0, 0, 0], [0, 0, 0, 0, 2], "tradeoff", 1),
    ],
)
def test_feature_geometry_distinguishes_tradeoffs_from_dominance(
    corpus, study, a, b, relation, reversals
):
    scenarios, candidates, assessments = corpus
    sid = scenarios[0].id
    selected = sorted([c for c in candidates if c.scenario_id == sid], key=lambda c: c.id)[:2]
    original = {row.candidate_id: row for row in assessments}
    scored = [
        original[c.id].model_copy(
            update={
                "scores": DimensionScores(
                    **dict(zip(DimensionScores.model_fields, values, strict=True))
                )
            }
        )
        for c, values in zip(selected, (a, b), strict=True)
    ]
    report = calibration_report([scenarios[0]], selected, scored, scored, study)
    assert report["feature_geometry"] == {relation: 1}
    assert report["cross_profile_before_margin"]["reversals"] == reversals
    assert set(report["dimension_repeat_agreement"].values()) == {1.0}
    invalid = scored[0].model_copy(update={"well_formed": False})
    excluded = calibration_report([scenarios[0]], selected, [invalid, scored[1]], scored, study)
    assert excluded["valid_pair_features"] == []
