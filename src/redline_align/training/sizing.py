"""Measure actual candidate token lengths without loading a model or exporting training data."""

import argparse
import hashlib
import json
from pathlib import Path

import numpy as np

from redline_align.artifacts import canonical_json, read_jsonl, write_json
from redline_align.config import load_study, load_yaml
from redline_align.data.splits import validate_partitions
from redline_align.prompts import context_payload, render_prompt
from redline_align.schemas import Candidate, Scenario
from redline_align.training.bundle import sha256
from redline_align.training.tokenization import encode_pair


def measure_candidates(source: Path, tokenizer, maximum: int) -> dict:
    """Measure every possible profile view; never silently truncate or drop a candidate."""
    study = load_study(source / "snapshot/configs/study.yaml")
    scenarios = read_jsonl(source / "scenarios.jsonl", Scenario)
    candidates = read_jsonl(source / "candidates.jsonl", Candidate)
    assignments = json.loads((source / "splits.json").read_text())
    validate_partitions(scenarios, assignments)
    if any(assignments[c.scenario_id] == "test" for c in candidates):
        raise ValueError("Test candidates cannot enter training workload sizing")
    contexts = {s.id: s for s in scenarios}
    profiles = {name: profile.description for name, profile in study.profiles.items()}
    profiles["unspecified"] = "Client priorities are unspecified."
    prompts, rows = {}, []
    for candidate in sorted(candidates, key=lambda c: c.id):
        completion = [{"role": "assistant", "content": canonical_json(candidate.revision)}]
        for profile, description in profiles.items():
            key = (candidate.scenario_id, profile)
            if key not in prompts:
                prompts[key] = [
                    {
                        "role": "user",
                        "content": render_prompt(
                            source / "snapshot/prompts",
                            "policy.jinja",
                            context=context_payload(contexts[candidate.scenario_id]),
                            profile_description=description,
                        ),
                    }
                ]
            encoded = encode_pair(
                {"prompt": prompts[key], "chosen": completion, "rejected": completion}, tokenizer
            )
            prompt, response = len(encoded["prompt_input_ids"]), len(encoded["chosen_input_ids"])
            rows.append(
                {
                    "candidate_id": candidate.id,
                    "scenario_id": candidate.scenario_id,
                    "split": assignments[candidate.scenario_id],
                    "profile": profile,
                    "prompt_tokens": prompt,
                    "completion_tokens": response,
                    "total_tokens": prompt + response,
                    "overlength": prompt + response > maximum,
                }
            )
    distributions = {}
    for field in ("prompt_tokens", "completion_tokens", "total_tokens"):
        values = [r[field] for r in rows]
        distributions[field] = (
            {
                "min": min(values),
                "median": float(np.median(values)),
                "p95": float(np.quantile(values, 0.95)),
                "max": max(values),
            }
            if values
            else None
        )
    return {
        "kind": "pre_freeze_candidate_workload_sizing",
        "is_training_export": False,
        "changes_data_selection": False,
        "requested_candidates": 4 * sum(split != "test" for split in assignments.values()),
        "parsed_candidates": len(candidates),
        "profile_views": len(rows),
        "maximum_sequence_length": maximum,
        "distributions": distributions,
        "candidates_overlength_in_any_view": len(
            {r["candidate_id"] for r in rows if r["overlength"]}
        ),
        "source_sha256": {
            name: sha256(source / name)
            for name in (
                "scenarios.jsonl",
                "candidates.jsonl",
                "splits.json",
                "snapshot/configs/study.yaml",
                "snapshot/prompts/policy.jinja",
            )
        },
        "note": (
            "Raw candidates before validity/margin/human review. Actual memory still requires "
            "a GPU check; token counts alone do not qualify training."
        ),
        "views": rows,
    }


def main():
    """Parse command-line arguments and run this module's entry point."""

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=Path.cwd())
    parser.add_argument("--collection", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    settings = load_yaml(args.root / "configs/training.yaml")
    from transformers import AutoTokenizer

    tokenizer = AutoTokenizer.from_pretrained(
        settings["base_model"],
        revision=settings["base_revision"],
        trust_remote_code=False,
        token=False,
        local_files_only=True,
    )
    report = measure_candidates(args.collection, tokenizer, settings["max_sequence_length"])
    report.update(
        {
            "base_model": settings["base_model"],
            "base_revision": settings["base_revision"],
            "tokenizer_sha256": hashlib.sha256(
                tokenizer.backend_tokenizer.to_str().encode()
            ).hexdigest(),
            "chat_template_sha256": hashlib.sha256(tokenizer.chat_template.encode()).hexdigest(),
            "training_config_sha256": sha256(args.root / "configs/training.yaml"),
        }
    )
    if args.output.exists() and json.loads(args.output.read_text()) != report:
        raise ValueError("Use a new report path; preserve the prior workload measurement")
    write_json(args.output, report)
    print(json.dumps({key: value for key, value in report.items() if key != "views"}, indent=2))


if __name__ == "__main__":
    main()
