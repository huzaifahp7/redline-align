"""Derive run and evaluation counts from a single experiment registry."""

import math

from redline_align.config import Study


def experiment_plan(study: Study, registry: dict, evaluation: dict) -> dict:
    """Count unique generations and judge calls, including all audit orders."""
    arms = {arm["id"]: arm for arm in registry["arms"]}
    if len(arms) != len(registry["arms"]):
        raise ValueError("Experiment arm IDs must be unique")
    seeds = registry["training_seeds"]
    if not seeds or len(set(seeds)) != len(seeds):
        raise ValueError("Training seeds must be nonempty and distinct")
    if len({c["id"] for c in registry["comparisons"]}) != len(registry["comparisons"]):
        raise ValueError("Comparison IDs must be unique")
    transactions = study.split_counts["test"]
    profiles = len(study.profiles)
    if evaluation["audit_unit"] != "transaction" or evaluation["audit_rounding"] != "ceiling":
        raise ValueError("Unsupported audit sampling rule")
    audit_fraction = evaluation["audit_fraction"]
    if not 0 <= audit_fraction <= 1:
        raise ValueError("Audit fraction must lie in [0, 1]")
    audit_transactions = math.ceil(transactions * audit_fraction)
    runs = [
        {"run_id": f"{arm['id']}-seed-{seed}", "arm": arm["id"], "seed": seed}
        for arm in registry["arms"]
        if arm["kind"] == "train"
        for seed in seeds
    ]
    counts = []
    generation_keys = set()
    for comparison in registry["comparisons"]:
        if comparison["left"] == comparison["right"]:
            raise ValueError("Cannot compare an arm against itself")
        if len(set(comparison["seeds"])) != len(comparison["seeds"]):
            raise ValueError("Comparison seeds must be distinct")
        if set(comparison["seeds"]) - set(seeds):
            raise ValueError("Comparison includes an untrained seed")
        for arm_id in (comparison["left"], comparison["right"]):
            if arm_id not in arms:
                raise ValueError(f"Unknown arm {arm_id}")
            for seed in comparison["seeds"]:
                generation_keys.add((arm_id, seed if arms[arm_id]["kind"] == "train" else None))
        original = transactions * profiles * len(comparison["seeds"])
        audited = audit_transactions * profiles * len(comparison["seeds"])
        # The primary judge's original-order audit cells already occur in `original`.
        audit_passes = len(evaluation["audit_judges"]) * len(evaluation["audit_orders"])
        counts.append(
            {
                "id": comparison["id"],
                "confirmatory": comparison["confirmatory"],
                "original_judge_calls": original,
                "audited_original_cases": audited,
                "additional_audit_calls": audited * (audit_passes - 1),
            }
        )
    return {
        "protocol_status": study.status,
        "training_runs": runs,
        "n_training_runs": len(runs),
        "test_transactions": transactions,
        "test_inputs_per_policy": transactions * profiles,
        "unique_policy_outputs": len(generation_keys) * transactions * profiles,
        "audit_transactions": audit_transactions,
        "audit_fraction_realized": audit_transactions / transactions,
        "comparisons": counts,
        "original_judge_calls": sum(c["original_judge_calls"] for c in counts),
        "additional_audit_calls": sum(c["additional_audit_calls"] for c in counts),
        "total_test_judge_calls": sum(
            c["original_judge_calls"] + c["additional_audit_calls"] for c in counts
        ),
        "excluded_from_counts": [
            "scenario/candidate generation",
            "training labels",
            "calibration",
            "pilot work",
            "transport retries",
            "RedlineBench",
            "optional ablations",
        ],
    }
