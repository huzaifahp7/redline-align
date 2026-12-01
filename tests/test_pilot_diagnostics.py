import json

import pytest

from redline_align.pilot_report import pilot_report
from redline_align.pilot_review import write_review_packet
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
    report = pilot_report([scenarios[0]], selected, scored, scored, study)
    assert report["feature_geometry"] == {relation: 1}
    assert report["cross_profile_before_margin"]["reversals"] == reversals
    assert set(report["dimension_repeat_agreement"].values()) == {1.0}
    invalid = scored[0].model_copy(update={"well_formed": False})
    excluded = pilot_report([scenarios[0]], selected, [invalid, scored[1]], scored, study)
    assert excluded["valid_pair_features"] == []


def four_candidates_per_context(corpus):
    scenarios, candidates, _ = corpus
    expanded = []
    for scenario in scenarios:
        original = next(c for c in candidates if c.scenario_id == scenario.id)
        expanded.extend(
            original.model_copy(update={"id": f"{scenario.id}-{index}"}) for index in range(4)
        )
    return scenarios, expanded


def test_review_selection_is_balanced_blind_and_preserves_user_edits(tmp_path, corpus):
    scenarios, candidates = four_candidates_per_context(corpus)
    output = tmp_path / "review"
    assert write_review_packet(output, scenarios, candidates, seed=42)["items"] == 4
    packet = json.loads((output / "packet.json").read_text())
    assert len({item["context"]["issue_family"] for item in packet["items"]}) == 4
    for item in packet["items"]:
        assert set(item) == {"review_id", "context", "candidates"}
        assert set(item["candidates"]) == {"A", "B"}
        assert "id" not in item["context"]
    serialized = json.dumps(packet)
    assert "provenance" not in serialized and '"rationale"' not in serialized

    other = tmp_path / "reordered"
    write_review_packet(other, scenarios[::-1], candidates[::-1], seed=42)
    assert (other / "packet.json").read_bytes() == (output / "packet.json").read_bytes()
    (output / "packet.md").write_text("User's independent annotations")
    write_review_packet(output, scenarios, candidates, seed=42)
    assert (output / "packet.md").read_text() == "User's independent annotations"
    with pytest.raises(ValueError, match="inputs changed"):
        write_review_packet(output, scenarios, candidates, seed=43)


def test_review_packet_reports_missing_issue_without_changing_sampling_rule(tmp_path, corpus):
    scenarios, candidates = four_candidates_per_context(corpus)
    scenarios = [s for s in scenarios if s.issue_family != "payment"]
    ids = {s.id for s in scenarios}
    candidates = [c for c in candidates if c.scenario_id in ids]
    status = write_review_packet(tmp_path, scenarios, candidates, seed=42)
    assert status == {"ready": False, "missing_complete_issue_families": ["payment"]}
    assert not (tmp_path / "packet.json").exists()
