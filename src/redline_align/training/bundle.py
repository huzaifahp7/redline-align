"""Tokenizer-filtered, hashed datasets shared by all six matched training jobs."""

import hashlib
import json
from pathlib import Path

from redline_align.artifacts import read_jsonl, write_json, write_jsonl
from redline_align.config import load_study, load_yaml
from redline_align.schemas import Candidate, PreferencePair, Scenario
from redline_align.training.dataset import build_training_views
from redline_align.training.tokenization import sequence_length


def sha256(path: Path) -> str:
    """Return the SHA-256 digest of a file."""

    return hashlib.sha256(path.read_bytes()).hexdigest()


def export_bundle(root: Path, source: Path, output: Path) -> dict:
    """Export only a reviewed study freeze; demonstration and pilot data are forbidden."""
    study = load_study(source / "study.yaml")
    freeze = json.loads((source / "freeze.json").read_text())
    if study.status != "frozen" or freeze.get("status") != "reviewed":
        raise ValueError("Complete the study freeze and author training-pair audit first")
    for name, expected in freeze["protocol_inputs_sha256"].items():
        path = (root / name).resolve()
        if not path.is_relative_to(root.resolve()) or sha256(path) != expected:
            raise ValueError(f"Protocol changed after study freeze: {name}")
    required = {"study.yaml", "scenarios.jsonl", "candidates.jsonl", "pairs.jsonl", "splits.json"}
    if not required <= set(freeze["files_sha256"]):
        raise ValueError("Study freeze omits required source artifacts")
    for name, expected in freeze["files_sha256"].items():
        path = (source / name).resolve()
        if not path.is_relative_to(source.resolve()) or sha256(path) != expected:
            raise ValueError(f"Frozen source changed: {name}")
    if output.exists() and any(output.iterdir()):
        raise ValueError("Use a new empty bundle directory")
    scenarios = read_jsonl(source / "scenarios.jsonl", Scenario)
    if any(s.id.startswith(("pilot-", "fixture-", "engineering-")) for s in scenarios):
        raise ValueError("Development examples cannot enter a study bundle")
    candidates = read_jsonl(source / "candidates.jsonl", Candidate)
    pairs = read_jsonl(source / "pairs.jsonl", PreferencePair)
    assignments = json.loads((source / "splits.json").read_text())
    settings = load_yaml(root / "configs/training.yaml")
    from transformers import AutoTokenizer

    revision = settings["base_revision"]
    if not isinstance(revision, str) or len(revision) != 40:
        raise ValueError("Pin the tokenizer to the immutable model revision")
    # Fast tokenizers do not retain _commit_hash in init_kwargs. Load the exact
    # revision here and record the actual tokenizer/template content instead.
    tokenizer = AutoTokenizer.from_pretrained(
        settings["base_model"], revision=revision, trust_remote_code=False
    )
    output.mkdir(parents=True, exist_ok=True)
    jobs, exclusions, expected_retained = [], {}, None
    for split in ("train", "validation"):
        split_pairs = [pair for pair in pairs if assignments[pair.scenario_id] == split]
        for seed in settings["seed_values"]:
            views, omitted = build_training_views(
                scenarios,
                candidates,
                split_pairs,
                assignments,
                study,
                root / "prompts",
                seed=seed,
                split=split,
                sequence_length=sequence_length(tokenizer),
                max_sequence_length=settings["max_sequence_length"],
            )
            exclusions[f"{split}-{seed}"] = omitted
            retained = sorted(row["pair_id"] for row in views["conditional"])
            if split == "train":
                if not retained:
                    raise ValueError("No training pairs survived the fixed margin/length filters")
                if expected_retained is not None and retained != expected_retained:
                    raise ValueError("Matched seeds must retain identical training pairs")
                expected_retained = retained
            for arm, rows in views.items():
                filename = f"{arm}-seed-{seed}-{split}.jsonl"
                write_jsonl(output / filename, rows)
                if split == "train":
                    jobs.append(
                        {
                            "run_id": f"{arm}-seed-{seed}",
                            "arm": arm,
                            "seed": seed,
                            "data_file": filename,
                            "rows": len(rows),
                            "unchanged_profile_fraction": sum(
                                row["prompt_profile"] == row["label_profile"] for row in rows
                            )
                            / len(rows),
                        }
                    )
    write_json(output / "exclusions.json", exclusions)
    write_json(output / "training.json", settings)
    files = {p.name: sha256(p) for p in output.iterdir() if p.is_file()}
    manifest = {
        "kind": "frozen_training_bundle",
        "study_id": study.study_id,
        "jobs": jobs,
        "files_sha256": files,
        "source_freeze_sha256": sha256(source / "freeze.json"),
        "base_revision": settings["base_revision"],
        "study_interpretation": freeze["interpretation"],
        "policy_prompt_sha256": sha256(root / "prompts/policy.jinja"),
        "tokenizer_sha256": hashlib.sha256(
            tokenizer.backend_tokenizer.to_str().encode()
        ).hexdigest(),
        "chat_template_sha256": hashlib.sha256(tokenizer.chat_template.encode()).hexdigest(),
    }
    write_json(output / "manifest.json", manifest)
    return manifest


def main():
    """Parse command-line arguments and run this module's entry point."""

    import argparse

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=Path.cwd())
    parser.add_argument("--source", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    manifest = export_bundle(args.root.resolve(), args.source.resolve(), args.output.resolve())
    print({"jobs": len(manifest["jobs"]), "rows_per_job": manifest["jobs"][0]["rows"]})


def load_bundle(bundle: Path) -> dict:
    """Verify the frozen bundle manifest and every referenced dataset digest."""

    manifest = json.loads((bundle / "manifest.json").read_text())
    if manifest.get("kind") != "frozen_training_bundle":
        raise ValueError("A frozen study training bundle is required")
    for name, expected in manifest["files_sha256"].items():
        path = (bundle / name).resolve()
        if not path.is_relative_to(bundle.resolve()) or sha256(path) != expected:
            raise ValueError(f"Training bundle changed: {name}")
    return manifest


if __name__ == "__main__":
    main()
