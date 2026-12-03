from redline_align.evaluation.report import agreement
from redline_align.schemas import Judgment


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
