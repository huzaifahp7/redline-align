"""One-run training bundles in the repository's frozen_training_bundle format (DESIGN section 7)."""

import hashlib
from pathlib import Path

from redline_align.artifacts import write_json, write_jsonl
from redline_align.config import load_yaml
from redline_align.training.bundle import sha256
from redline_align.training.tokenization import validate_lengths
from redline_align.v2.config import V2Study
from redline_align.v2.schemas import RunSpec


def export(
    root: Path,
    output: Path,
    run: RunSpec,
    train_rows: list[dict],
    validation_rows: list[dict],
    study: V2Study,
    tokenizer,
    *,
    variant: str,
    source_digest: str,
) -> dict:
    """Write one run's bundle directory that training.bundle.load_bundle verifies.

    The run's beta, when set, overrides training.yaml's in training.json and the job.
    [GUESS] Only training rows are length-checked; validation rows are scored, not trained on.
    """

    if run.learning_rate is None:
        raise ValueError(f"run {run.run_id!r} has no learning rate")
    if not train_rows:
        raise ValueError("A training bundle needs at least one training row")
    # No run purpose is a smoke run, so an empty validation set is always refused.
    if not validation_rows:
        raise ValueError("A training bundle needs validation rows for its validation loss")
    if {row["scenario_id"] for row in train_rows} & {row["scenario_id"] for row in validation_rows}:
        raise ValueError("Training and validation rows share scenarios")
    if not all(_shows_arm(run.arm, row) for row in train_rows):
        raise ValueError(f"Training rows do not show the {run.arm!r} arm")
    if output.exists() and any(output.iterdir()):
        raise ValueError("Use a new empty bundle directory")
    settings = load_yaml(root / "configs/training.yaml")
    validate_lengths(train_rows, tokenizer, settings["max_sequence_length"])
    beta = run.beta if run.beta is not None else settings["beta"]
    settings = {
        **settings,
        "learning_rate": run.learning_rate,
        "beta": beta,
        "seed_values": [run.seed],
    }
    output.mkdir(parents=True, exist_ok=True)
    data_file, validation_file = f"{run.run_id}-train.jsonl", f"{run.run_id}-validation.jsonl"
    write_jsonl(output / data_file, train_rows)
    write_jsonl(output / validation_file, validation_rows)
    write_json(output / "training.json", settings)
    job = {
        "run_id": run.run_id,
        "arm": run.arm,
        "seed": run.seed,
        "data_file": data_file,
        "rows": len(train_rows),
        "validation_file": validation_file,
        "validation_rows": len(validation_rows),
        "learning_rate": run.learning_rate,
        "beta": beta,
        "source": run.source,
        "variant": variant,
    }
    manifest = {
        "kind": "frozen_training_bundle",
        "study_id": study.study_id,
        "jobs": [job],
        "files_sha256": {p.name: sha256(p) for p in sorted(output.iterdir()) if p.is_file()},
        "base_revision": settings["base_revision"],
        "policy_prompt_sha256": sha256(root / "prompts/v2/policy.jinja"),
        "tokenizer_sha256": _sha_text(tokenizer.backend_tokenizer.to_str()),
        "chat_template_sha256": _sha_text(tokenizer.chat_template),
        "source_digest": source_digest,
        "study_interpretation": "v2",
    }
    write_json(output / "manifest.json", manifest)
    return manifest


def _shows_arm(arm: str, row: dict) -> bool:
    """Whether a rendered row shows the profile line its arm calls for (DESIGN section 7)."""
    if arm == "pooled":
        return row["prompt_profile"] == "unspecified"
    if arm == "shuffled":
        return row["prompt_profile"] != "unspecified"
    return row["prompt_profile"] == row["label_profile"]


def _sha_text(text: str) -> str:
    """Return the SHA-256 of a UTF-8 string, as v1's export_bundle hashes tokenizer and template."""

    return hashlib.sha256(text.encode()).hexdigest()
