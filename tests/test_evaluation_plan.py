import copy
from collections import Counter, defaultdict

import pytest

from redline_align.config import load_yaml
from redline_align.evaluation.plan import evaluation_design


@pytest.fixture
def design_case(root, study, corpus):
    test = [
        corpus[0][i % len(corpus[0])].model_copy(
            update={
                "id": f"test-{i}",
                "transaction_id": f"tx-{i}",
                "duplicate_group": f"g-{i}",
            }
        )
        for i in range(30)
    ]
    registry = load_yaml(root / "configs/experiments.yaml")
    evaluation = load_yaml(root / "configs/evaluation.yaml")
    return test, study, registry, evaluation


def test_registry_grid_base_reuse_and_balanced_blinding(design_case):
    plan = evaluation_design(*design_case)
    assert len(plan["outputs"]) == 420
    assert len(plan["comparisons"]) == 480
    assert len(plan["judgments"]) == 864
    assert len({row["id"] for row in plan["judgments"]}) == 864
    assert len(plan["audit_transaction_ids"]) == 8
    by_stratum = defaultdict(list)
    outputs = {row["id"]: row for row in plan["outputs"]}
    for case in plan["comparisons"]:
        by_stratum[(case["comparison_id"], case["profile"], case["seed"])].append(case)
    assert all(
        len(rows) == 30 and sum(r["swapped"] for r in rows) == 15 for rows in by_stratum.values()
    )
    base = [row for row in plan["outputs"] if row["arm"] == "base"]
    assert len(base) == 60
    assert all(row["seed"] is None and row["run_id"] == "base" for row in base)
    uses = Counter(
        case["right_output_id"]
        for case in plan["comparisons"]
        if case["comparison_id"] in {"conditional_vs_base", "pooled_vs_base"}
    )
    assert len(uses) == 60 and set(uses.values()) == {4}
    # Pooled's evaluation prompt includes the target profile, as prespecified.
    assert all(row["prompt_profile"] == row["profile"] for row in outputs.values())
    assert plan == evaluation_design(design_case[0][::-1], *design_case[1:])


def test_audit_orders_and_human_sample_are_fixed_without_outputs(design_case):
    plan = evaluation_design(*design_case)
    grouped = defaultdict(list)
    for row in plan["judgments"]:
        grouped[row["case_id"]].append(row)
    for rows in grouped.values():
        expected = 4 if rows[0]["transaction_id"] in plan["audit_transaction_ids"] else 1
        assert len(rows) == expected
        originals = [r["swapped"] for r in rows if r["order"] == "original"]
        reversals = [r["swapped"] for r in rows if r["order"] == "reversed"]
        assert len(set(originals)) == 1
        assert all(value != originals[0] for value in reversals)
    by_id = {row["id"]: row for row in plan["outputs"]}
    sample = [by_id[oid] for oid in plan["human_audit_output_ids"]]
    assert len(sample) == len({row["id"] for row in sample}) == 30
    for key in ("arm", "profile", "issue_family", "seed"):
        assert {row[key] for row in sample} == {row[key] for row in plan["outputs"]}
    assert all("raw_text" not in row and "winner" not in row for row in plan["outputs"])
    changed = copy.deepcopy(design_case[3])
    changed["human_audit_sampling_seed"] += 1
    different = evaluation_design(*design_case[:3], changed)
    assert different["human_audit_output_ids"] != plan["human_audit_output_ids"]
    assert different["judgments"] == plan["judgments"]


def test_incomplete_test_grid_cannot_be_planned(design_case):
    with pytest.raises(ValueError, match="exact distinct test"):
        evaluation_design(design_case[0][:-1], *design_case[1:])
