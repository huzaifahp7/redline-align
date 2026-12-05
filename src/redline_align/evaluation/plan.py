"""Freeze policy-output identities, blinded judge grids, and audits before outcomes."""

import argparse
import json
import random
from pathlib import Path

from redline_align.artifacts import build_manifest, digest, read_jsonl, write_json
from redline_align.config import load_study, load_yaml
from redline_align.data.splits import validate_partitions
from redline_align.evaluation.judging import balanced_orders
from redline_align.experiments import experiment_plan
from redline_align.schemas import Scenario
from redline_align.training.bundle import sha256


def evaluation_design(test: list[Scenario], study, registry: dict, evaluation: dict) -> dict:
    """Fix outputs, paired comparisons and audit samples before generation."""

    expected = experiment_plan(study, registry, evaluation)
    if len(test) != expected["test_transactions"] or len({s.transaction_id for s in test}) != len(
        test
    ):
        raise ValueError("Evaluation requires the exact distinct test transactions")
    if set(evaluation["profiles"]) != set(study.profiles) or (
        evaluation["seeds"] != registry["training_seeds"]
        or evaluation["audit_judges"] != ["evaluation_judge", "audit_judge"]
        or evaluation["audit_orders"] != ["original", "reversed"]
    ):
        raise ValueError("Evaluation profiles, matched seeds, and audit roles must agree")
    if evaluation["human_audit_selection"] != "greedy_category_coverage_then_fixed_shuffle":
        raise ValueError("Unknown prospective human-audit sampling rule")
    test = sorted(test, key=lambda s: s.id)
    arms = {a["id"]: a for a in registry["arms"]}
    outputs, cases = {}, []
    for comparison in registry["comparisons"]:
        for profile in study.profiles:
            for seed in comparison["seeds"]:
                stratum = []
                for scenario in test:
                    output_ids = []
                    for arm in (comparison["left"], comparison["right"]):
                        actual_seed = seed if arms[arm]["kind"] == "train" else None
                        oid = digest(["policy", scenario.id, profile, arm, actual_seed])[:24]
                        outputs[oid] = {
                            "id": oid,
                            "scenario_id": scenario.id,
                            "transaction_id": scenario.transaction_id,
                            "issue_family": scenario.issue_family,
                            "profile": profile,
                            "prompt_profile": profile,
                            "arm": arm,
                            "seed": actual_seed,
                            "run_id": f"{arm}-seed-{seed}" if actual_seed is not None else "base",
                        }
                        output_ids.append(oid)
                    cid = digest(["comparison", comparison["id"], scenario.id, profile, seed])[:24]
                    stratum.append(
                        {
                            "id": cid,
                            "comparison_id": comparison["id"],
                            "scenario_id": scenario.id,
                            "transaction_id": scenario.transaction_id,
                            "profile": profile,
                            "seed": seed,
                            "left_output_id": output_ids[0],
                            "right_output_id": output_ids[1],
                        }
                    )
                order_seed = int(
                    digest([evaluation["presentation_seed"], comparison["id"], profile, seed])[:16],
                    16,
                )
                orders = balanced_orders([c["id"] for c in stratum], order_seed)
                cases.extend({**case, "swapped": orders[case["id"]]} for case in stratum)
    audit_ids = sorted(
        random.Random(evaluation["audit_sampling_seed"]).sample(
            sorted(s.transaction_id for s in test), expected["audit_transactions"]
        )
    )
    judgments = []
    for case in cases:
        for role, order in (
            ("evaluation_judge", "original"),
            ("evaluation_judge", "reversed"),
            ("audit_judge", "original"),
            ("audit_judge", "reversed"),
        ):
            if (role, order) != ("evaluation_judge", "original") and case[
                "transaction_id"
            ] not in audit_ids:
                continue
            judgments.append(
                {
                    **case,
                    "id": digest([case["id"], role, order])[:24],
                    "case_id": case["id"],
                    "judge_role": role,
                    "order": order,
                    "swapped": case["swapped"] if order == "original" else not case["swapped"],
                }
            )
    available = sorted(outputs.values(), key=lambda row: row["id"])
    count = evaluation["human_audit_outputs"]
    if not 0 < count <= len(available):
        raise ValueError("Human audit size must fit the declared output inventory")
    random.Random(evaluation["human_audit_sampling_seed"]).shuffle(available)
    covered, human_ids = set(), []

    def features(row):
        return {(key, row[key]) for key in ("arm", "profile", "issue_family", "seed")}

    while len(human_ids) < count:
        index = max(range(len(available)), key=lambda i: len(features(available[i]) - covered))
        row = available.pop(index)
        human_ids.append(row["id"])
        covered.update(features(row))
    all_features = set().union(*(features(row) for row in outputs.values()))
    if covered != all_features:
        raise ValueError("The declared human sample does not cover every observed category")
    if (
        len(outputs) != expected["unique_policy_outputs"]
        or len(judgments) != expected["total_test_judge_calls"]
    ):
        raise ValueError("Evaluation inventory differs from the experiment registry")
    return {
        "kind": "pre_generation_evaluation_design",
        "policy_outcomes_observed": False,
        "counts": expected,
        "outputs": sorted(outputs.values(), key=lambda row: row["id"]),
        "comparisons": cases,
        "judgments": judgments,
        "audit_transaction_ids": audit_ids,
        "human_audit_output_ids": human_ids,
        "human_sampling_note": (
            "Cover arm/profile/issue/seed categories greedily with a fixed shuffled tie order; "
            "then retain that order. No output content enters selection. This covers marginal "
            "categories. Category combinations can remain uncovered. Sampling favors coverage."
        ),
        "pooled_prompt_note": (
            "Every arm receives the target profile at evaluation; pooled saw unspecified "
            "priorities during training."
        ),
    }


def save_design(root: Path, collection: Path, output: Path) -> dict:
    """Preserve the prospective evaluation design and its source digests."""

    scenarios = read_jsonl(collection / "scenarios.jsonl", Scenario)
    assignments = json.loads((collection / "splits.json").read_text())
    validate_partitions(scenarios, assignments)
    screen = json.loads((collection / "scenario_screen.json").read_text())
    if not screen["complete"] or not screen["label_collection_allowed"]:
        raise ValueError("Resolve construction screening before evaluation planning")
    study = load_study(collection / "snapshot/configs/study.yaml")
    registry, evaluation = (
        load_yaml(root / "configs/experiments.yaml"),
        load_yaml(root / "configs/evaluation.yaml"),
    )
    result = evaluation_design(
        [s for s in scenarios if assignments[s.id] == "test"], study, registry, evaluation
    )
    files = [
        root / "configs/experiments.yaml",
        root / "configs/evaluation.yaml",
        root / "prompts/policy.jinja",
        root / "prompts/compare.jinja",
    ]
    result["protocol_sha256"] = {str(p.relative_to(root)): sha256(p) for p in files}
    result["collection_sha256"] = {
        name: sha256(collection / name)
        for name in (
            "scenarios.jsonl",
            "splits.json",
            "scenario_screen.json",
            "snapshot/configs/study.yaml",
        )
    }
    path = output / "plan.private.json"
    if path.exists():
        if json.loads(path.read_text()) != result:
            raise ValueError("Preserve the existing design; use a new prospective version")
        return result
    if output.exists() and any(output.iterdir()):
        raise ValueError("New evaluation design requires an empty directory")
    write_json(path, result)
    write_json(
        output / "manifest.json",
        build_manifest(
            root,
            [
                *files,
                root / "src/redline_align/evaluation/plan.py",
                root / "src/redline_align/evaluation/judging.py",
                root / "src/redline_align/experiments.py",
            ],
            kind="evaluation_design",
        ),
    )
    return result


def main():
    """Parse command-line arguments and run this module's entry point."""

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=Path.cwd())
    parser.add_argument("--collection", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    plan = save_design(args.root.resolve(), args.collection.resolve(), args.output.resolve())
    print(
        json.dumps(
            {
                "outputs": len(plan["outputs"]),
                "judge_calls": len(plan["judgments"]),
                "audit_transactions": len(plan["audit_transaction_ids"]),
                "human_audit_outputs": len(plan["human_audit_output_ids"]),
            }
        )
    )


if __name__ == "__main__":
    main()
