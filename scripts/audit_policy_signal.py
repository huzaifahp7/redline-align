"""Summarize frozen training preferences and exact generated-clause overlap offline."""

import argparse
import json
from collections import Counter, defaultdict
from pathlib import Path

from redline_align.artifacts import digest, write_json
from redline_align.data.splits import normalize_text
from redline_align.evaluation.runner import load_inputs
from redline_align.schemas import Revision
from redline_align.training.bundle import load_bundle, sha256


def training_signal(bundle):
    """Count retained profile labels and opposing winners in each frozen training view."""

    manifest = load_bundle(bundle)
    summaries = {}
    for job in manifest["jobs"]:
        rows = [json.loads(line) for line in (bundle / job["data_file"]).read_text().splitlines()]
        if len(rows) != job["rows"] or len({r["pair_id"] for r in rows}) != len(rows):
            raise ValueError("Training row count or pair identities changed")
        grouped = defaultdict(dict)
        for row in rows:
            clauses = [
                normalize_text(
                    Revision.model_validate_json(row[key][0]["content"]).replacement_clause
                )
                for key in ("chosen", "rejected")
            ]
            # Group by clause text so candidate IDs cannot hide repeated comparisons.
            key = (row["scenario_id"], *sorted(clauses))
            profile = row["label_profile"]
            if profile in grouped[key]:
                raise ValueError("Repeated clause pair under one profile")
            grouped[key][profile] = clauses[0]
        shared = [values for values in grouped.values() if len(values) > 1]
        summaries[job["run_id"]] = {
            "rows": len(rows),
            "contexts": len({row["scenario_id"] for row in rows}),
            "label_counts": dict(Counter(row["label_profile"] for row in rows)),
            "pairs_under_both_profiles": len(shared),
            "pairs_with_opposing_winners": sum(len(set(v.values())) > 1 for v in shared),
            "unchanged_prompt_profiles": sum(
                row["prompt_profile"] == row["label_profile"] for row in rows
            ),
        }
    return summaries


def audit(root, bundle, collection, design, generations, destination):
    """Verify generated responses and write clause-level overlap diagnostics."""

    training = training_signal(bundle)
    plan, outputs, _, _, hashes = load_inputs(root, collection, design, generations)
    if any(output.status != "ok" for output in outputs.values()):
        raise ValueError("This diagnostic requires all generated revisions to parse")
    overlap = defaultdict(Counter)
    for row in plan["comparisons"]:
        left = outputs[row["left_output_id"]].revision
        right = outputs[row["right_output_id"]].revision
        count = overlap[row["comparison_id"]]
        count["comparisons"] += 1
        count["identical_clause"] += left.replacement_clause == right.replacement_clause
        count["identical_clause_and_rationale"] += left == right
    result = {
        "kind": "posthoc_policy_signal_diagnostics",
        "confirmatory": False,
        "additional_model_calls": 0,
        "training": training,
        "output_overlap": dict(overlap),
        "provenance": {
            "script_sha256": sha256(Path(__file__)),
            "bundle_sha256": sha256(bundle / "manifest.json"),
            "design_sha256": sha256(design),
            "output_hashes_digest": digest(hashes),
        },
        "interpretation": (
            "Exact output equality and retained label overlap are descriptive. "
            "They do not establish the cause of the observed policy result. "
            "Training comparisons use normalized clause text within each scenario. "
            "Generated-clause comparisons use exact text."
        ),
    }
    write_json(destination, result)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("bundle", "collection", "design", "generations", "destination"):
        parser.add_argument(f"--{name}", type=Path, required=True)
    audit(Path.cwd(), **vars(parser.parse_args()))
