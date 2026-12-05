import json

import pytest

from redline_align.artifacts import write_json
from redline_align.evaluation.report import agreement, apply_supplement
from redline_align.schemas import Judgment
from redline_align.training.bundle import sha256


def test_audit_denominators_preserve_missing_ties_and_order_flips():
    rows, judgments = [], {}
    for case in range(4):
        for order in ("original", "reversed"):
            identity = f"{case}-{order}"
            rows.append(
                dict(id=identity, case_id=str(case), judge_role="evaluation_judge", order=order)
            )
            if case == 3 and order == "reversed":
                continue
            winner = "left"
            if order == "reversed" and case == 1:
                winner = "right"
            elif order == "reversed" and case == 2:
                winner = "tie"
            judgments[identity] = Judgment(
                id=identity,
                comparison_id="primary",
                transaction_id=f"tx{case}",
                profile="protect",
                seed=17,
                left_output_id="l",
                right_output_id="r",
                judge="m",
                order=order,
                status="ok",
                winner=winner,
                left_valid=True,
                right_valid=True,
                evidence="Engineering fixture.",
            )
    report = agreement(
        rows, judgments, ("evaluation_judge", "original"), ("evaluation_judge", "reversed")
    )
    assert report["expected_pairs"] == 4
    assert report["completed_pairs"] == 3 and report["missing_pairs"] == 1
    assert report["same_winner_including_ties"] == 1
    assert report["opposite_strict_winners"] == 1
    assert report["tie_vs_strict"] == 1


def test_supplement_preserves_original_and_refuses_to_replace_a_valid_judgment(tmp_path):
    original = Judgment(
        id="case",
        comparison_id="primary",
        transaction_id="tx",
        profile="protect",
        seed=17,
        left_output_id="left",
        right_output_id="right",
        judge="fixture",
        order="original",
        status="missing",
        winner=None,
        left_valid=None,
        right_valid=None,
        evidence="Original attempts exhausted",
    )
    execution, supplement = tmp_path / "primary", tmp_path / "supplement"
    write_json(execution / "input_manifest.json", {"fixed": True})
    result_path = execution / "tasks/case/result.json"
    write_json(result_path, {"judgment": original.model_dump()})
    before = result_path.read_bytes()
    write_json(
        supplement / "selection.json",
        {
            "primary_input_manifest_sha256": sha256(execution / "input_manifest.json"),
            "original_result_sha256": {"case": sha256(result_path)},
        },
    )
    recovered = original.model_copy(
        update={
            "status": "ok",
            "winner": "left",
            "left_valid": True,
            "right_valid": True,
        }
    )
    write_json(
        supplement / "tasks/case/result.json",
        {
            "judgment_id": "case",
            "predeclared": False,
            "status": "ok",
            "judgment": recovered.model_dump(),
        },
    )
    merged, info = apply_supplement([original], execution, supplement)
    assert merged == [recovered] and info["recovered"] == 1
    assert result_path.read_bytes() == before
    assert json.loads(result_path.read_text())["judgment"]["status"] == "missing"
    with pytest.raises(ValueError, match="only replace a missing"):
        apply_supplement([recovered], execution, supplement)
