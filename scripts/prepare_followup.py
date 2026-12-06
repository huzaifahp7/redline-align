"""Export the approved margin sensitivity using the original scored candidates."""

import argparse
import hashlib
import json
from collections import Counter, defaultdict
from pathlib import Path

from redline_align.artifacts import read_jsonl, write_json, write_jsonl
from redline_align.config import load_study, load_yaml
from redline_align.data.preferences import build_pairs
from redline_align.schemas import Assessment, Candidate, PreferencePair, Scenario
from redline_align.training.bundle import load_bundle, sha256
from redline_align.training.dataset import build_training_views
from redline_align.training.tokenization import sequence_length


def prepare(root, source, original_bundle, tokenizer_path, output):
    """Rebuild pairs from saved grades and verify every matched training view."""
    protocol = load_yaml(root / "configs/followup.yaml")
    original = load_bundle(original_bundle)
    if sha256(source / "freeze.json") != protocol["source_freeze_sha256"]:
        raise ValueError("Source freeze differs from the approved follow-up")
    if sha256(original_bundle / "manifest.json") != protocol["original_bundle_sha256"]:
        raise ValueError("Original training bundle changed")
    freeze = json.loads((source / "freeze.json").read_text())
    for directory, hashes in (
        (source, freeze["files_sha256"]),
        (root, freeze["protocol_inputs_sha256"]),
    ):
        for name, expected in hashes.items():
            path = (directory / name).resolve()
            if not path.is_relative_to(directory.resolve()) or sha256(path) != expected:
                raise ValueError(f"Frozen input changed: {name}")
    if output.exists() and any(output.iterdir()):
        raise ValueError("Use an empty output directory")
    study = load_study(source / "study.yaml")
    scenarios = read_jsonl(source / "scenarios.jsonl", Scenario)
    candidates = read_jsonl(source / "candidates.jsonl", Candidate)
    assignments = json.loads((source / "splits.json").read_text())
    disposition = json.loads((source / "author-objective-disposition.json").read_text())
    excluded = {cid for case in disposition["cases"] for cid in case["candidate_ids"]}
    grades = [
        a
        for a in read_jsonl(source / "assessments.jsonl", Assessment)
        if a.id.endswith("-pass-1") and a.candidate_id not in excluded
    ]
    scored = {a.candidate_id for a in grades}
    candidates = [c for c in candidates if c.id in scored]
    pairs, _ = build_pairs(scenarios, candidates, grades, study, protocol["margin"])
    train = [p for p in pairs if assignments[p.scenario_id] == "train"]
    previous = read_jsonl(source / "pairs.jsonl", PreferencePair)
    validation = [p for p in previous if assignments[p.scenario_id] == "validation"]

    def key(pair):
        return pair.scenario_id, pair.profile, pair.chosen_id, pair.rejected_id

    old_train = [p for p in previous if assignments[p.scenario_id] == "train"]
    if not {key(p) for p in old_train} <= {key(p) for p in train}:
        raise ValueError("Follow-up must preserve all original training comparisons")
    if (
        len(train) != protocol["expected_training_pairs"]
        or len(validation) != protocol["expected_validation_pairs"]
    ):
        raise ValueError("Pair counts differ from the approved follow-up")

    from transformers import AutoTokenizer

    tokenizer = AutoTokenizer.from_pretrained(
        tokenizer_path, local_files_only=True, trust_remote_code=False
    )
    identities = {
        "tokenizer_sha256": hashlib.sha256(
            tokenizer.backend_tokenizer.to_str().encode()
        ).hexdigest(),
        "chat_template_sha256": hashlib.sha256(tokenizer.chat_template.encode()).hexdigest(),
    }
    if any(value != original[name] for name, value in identities.items()):
        raise ValueError("Tokenizer differs from the original execution")
    settings = load_yaml(root / "configs/training.yaml")
    output.mkdir(parents=True, exist_ok=True)
    jobs, exclusions = [], {}
    for split, records in (("train", train), ("validation", validation)):
        for seed in settings["seed_values"]:
            views, omitted = build_training_views(
                scenarios,
                candidates,
                records,
                assignments,
                study,
                root / "prompts",
                seed=seed,
                split=split,
                sequence_length=sequence_length(tokenizer),
                max_sequence_length=settings["max_sequence_length"],
            )
            if omitted:
                raise ValueError("Unexpected length exclusions require a new follow-up decision")
            exclusions[f"{split}-{seed}"] = omitted
            for arm, rows in views.items():
                filename = f"{arm}-seed-{seed}-{split}.jsonl"
                write_jsonl(output / filename, rows)
                if (
                    split == "validation"
                    and sha256(output / filename) != original["files_sha256"][filename]
                ):
                    raise ValueError("Validation view differs from the original execution")
                if split == "train":
                    jobs.append(
                        {
                            "run_id": f"{arm}-seed-{seed}",
                            "arm": arm,
                            "seed": seed,
                            "data_file": filename,
                            "rows": len(rows),
                            "unchanged_profile_fraction": sum(
                                r["prompt_profile"] == r["label_profile"] for r in rows
                            )
                            / len(rows),
                        }
                    )
    groups = defaultdict(dict)
    for pair in train:
        groups[(pair.scenario_id, *sorted((pair.chosen_id, pair.rejected_id)))][pair.profile] = pair
    opposing = [
        g for g in groups.values() if len(g) == 2 and g["protect"].chosen_id != g["close"].chosen_id
    ]
    summary = {
        "training_pairs": len(train),
        "training_contexts": len({p.scenario_id for p in train}),
        "profiles": dict(Counter(p.profile for p in train)),
        "opposing_candidate_pairs": len(opposing),
        "opposing_contexts": len({g["protect"].scenario_id for g in opposing}),
        "original_comparisons_retained": len(old_train),
        "validation_pairs": len(validation),
        "excluded_candidates": sorted(excluded),
        "new_human_review_completed": False,
    }
    write_json(output / "followup.json", {"protocol": protocol, "summary": summary})
    write_jsonl(output / "pairs-train.jsonl", train)
    write_jsonl(output / "pairs-validation.jsonl", validation)
    write_json(output / "exclusions.json", exclusions)
    write_json(output / "training.json", settings)
    manifest = {
        "kind": "frozen_training_bundle",
        "study_id": protocol["study_id"],
        "jobs": jobs,
        "files_sha256": {p.name: sha256(p) for p in output.iterdir() if p.is_file()},
        "source_freeze_sha256": sha256(source / "freeze.json"),
        "base_revision": settings["base_revision"],
        "study_interpretation": protocol["interpretation"],
        "policy_prompt_sha256": sha256(root / "prompts/policy.jinja"),
        "preparation_code_sha256": sha256(Path(__file__)),
        **identities,
    }
    write_json(output / "manifest.json", manifest)
    load_bundle(output)
    return summary


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=Path(__file__).resolve().parents[1])
    for name in ("source", "original-bundle", "tokenizer", "output"):
        parser.add_argument(f"--{name}", type=Path, required=True)
    args = parser.parse_args()
    print(
        json.dumps(
            prepare(args.root, args.source, args.original_bundle, args.tokenizer, args.output),
            indent=2,
        )
    )
