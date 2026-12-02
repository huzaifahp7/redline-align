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
    return hashlib.sha256(path.read_bytes()).hexdigest()


def export_bundle(root: Path, source: Path, output: Path, tokenizer) -> dict:
    """Export only a reviewed study freeze; demonstration and pilot data are forbidden."""
    study = load_study(source / "study.yaml")
    freeze = json.loads((source / "freeze.json").read_text())
    if study.status != "frozen" or freeze.get("status") != "reviewed":
        raise ValueError("Complete the study freeze and author training-pair audit first")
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
    if tokenizer.init_kwargs.get("_commit_hash") != settings["base_revision"]:
        raise ValueError("Tokenizer revision differs from the pinned base revision")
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
    }
    write_json(output / "manifest.json", manifest)
    return manifest


def load_bundle(bundle: Path) -> dict:
    manifest = json.loads((bundle / "manifest.json").read_text())
    if manifest.get("kind") != "frozen_training_bundle":
        raise ValueError("A frozen study training bundle is required")
    for name, expected in manifest["files_sha256"].items():
        path = (bundle / name).resolve()
        if not path.is_relative_to(bundle.resolve()) or sha256(path) != expected:
            raise ValueError(f"Training bundle changed: {name}")
    return manifest
