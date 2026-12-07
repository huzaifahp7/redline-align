"""One v2 DPO grid run from a verified one-run bundle; records the final validation DPO loss."""

import argparse
import json
import math
import os
import time
from pathlib import Path

from redline_align.artifacts import build_manifest, digest, write_json
from redline_align.training.bundle import load_bundle, sha256
from redline_align.training.runtime import (
    adapter_digest,
    check_environment,
    compute_dtype_name,
    file_hashes,
    load_base,
    make_trainer,
    smoke_code_hashes,
)
from redline_align.training.tokenization import assert_smoke_covers_rows
from redline_align.v2 import policy

GRID_KEYS = ("learning_rate", "seed_values", "beta")
# Stage 3 variant settings (bundle training.json); the smoke need not repeat them.
VARIANT_KEYS = ("loss_type", "label_smoothing", "rpo_alpha", "num_train_epochs", "objective")


def make_sft_trainer(
    model, tokenizer, rows: list[dict], settings: dict, output: Path, seed: int, *, cuda=True
):
    """Preference-conditioned SFT: causal LM loss on each row's chosen clause only (Stage 3)."""
    from datasets import Dataset
    from trl import SFTConfig, SFTTrainer

    from redline_align.training.runtime import lora_config

    dtype = compute_dtype_name(settings)
    data = [{"prompt": row["prompt"], "completion": row["chosen"]} for row in rows]
    config = SFTConfig(
        output_dir=str(output),
        seed=seed,
        data_seed=seed,
        learning_rate=settings["learning_rate"],
        num_train_epochs=settings["num_train_epochs"],
        per_device_train_batch_size=settings["per_device_train_batch_size"],
        gradient_accumulation_steps=settings["gradient_accumulation_steps"],
        gradient_checkpointing=settings["gradient_checkpointing"],
        gradient_checkpointing_kwargs={"use_reentrant": False},
        optim=settings["optimizer"],
        lr_scheduler_type=settings["lr_scheduler_type"],
        warmup_ratio=settings["warmup_ratio"],
        weight_decay=settings["weight_decay"],
        max_grad_norm=settings["max_grad_norm"],
        max_length=settings["max_sequence_length"],
        completion_only_loss=True,
        packing=False,
        bf16=cuda and dtype == "bfloat16",
        fp16=cuda and dtype == "float16",
        use_cpu=not cuda,
        tf32=False,
        report_to="none",
        logging_steps=1,
        save_strategy="steps",
        save_steps=settings.get("save_steps", 50),
    )
    trainer = SFTTrainer(
        model=model,
        args=config,
        train_dataset=Dataset.from_list(data),
        processing_class=tokenizer,
        peft_config=lora_config(settings),
    )
    if any(
        parameter.requires_grad
        for name, parameter in trainer.model.named_parameters()
        if "lora_" not in name
    ):
        raise ValueError("Only LoRA parameters may receive optimizer updates")
    return trainer


def _variant_dpo_config(original):
    """Wrap runtime.dpo_config so label_smoothing and rpo_alpha in the settings reach DPOConfig."""

    def build(settings, output, seed, *, cuda, smoke=False):
        config = original(settings, output, seed, cuda=cuda, smoke=smoke)
        if "label_smoothing" in settings:
            config.label_smoothing = settings["label_smoothing"]
        if "rpo_alpha" in settings:
            config.rpo_alpha = settings["rpo_alpha"]
        return config

    return build


def smoke_matches(smoke: dict, settings: dict, environment: dict, code_hashes: dict) -> bool:
    """Whether a passed GPU smoke report covers these settings, bar the grid's rate, beta, seeds."""
    return (
        smoke.get("status") == "passed"
        and smoke.get("mode") == "qwen4b_qlora_cuda"
        and smoke.get("base_revision") == settings["base_revision"]
        and _without_grid(smoke.get("settings", {})) == _without_grid(settings)
        and smoke.get("code_sha256") == code_hashes
        and smoke.get("environment") == environment
    )


def train_run(root: Path, bundle: Path, run_id: str, output: Path, smoke_report: Path) -> dict:
    """Train one bundle job to its final checkpoint and save its adapter and receipt.

    [GUESS] The input fingerprint also covers v2/train.py and v2/policy.py.
    """

    import torch
    from transformers import set_seed

    manifest = load_bundle(bundle)
    jobs = {job["run_id"]: job for job in manifest["jobs"]}
    if run_id not in jobs:
        raise ValueError("Run ID is not declared in the frozen bundle")
    job = jobs[run_id]
    settings = json.loads((bundle / "training.json").read_text())
    if (
        settings["learning_rate"] != job["learning_rate"]
        or settings["beta"] != job["beta"]
        or settings["seed_values"] != [job["seed"]]
    ):
        raise ValueError("Bundle settings must carry this run's learning rate, beta and seed")
    environment = check_environment(cuda=True, compute_dtype=compute_dtype_name(settings))
    smoke = json.loads(smoke_report.read_text())
    if not smoke_matches(smoke, settings, environment, smoke_code_hashes(root)):
        raise ValueError("Run a successful GPU smoke test with these settings and environment")
    inputs = [
        root / "configs/training.yaml",
        root / "training/requirements.txt",
        *sorted((root / "src/redline_align/training").glob("*.py")),
        root / "src/redline_align/v2/train.py",
        root / "src/redline_align/v2/policy.py",
    ]
    fingerprint = digest(
        {
            "bundle": sha256(bundle / "manifest.json"),
            "job": job,
            "code": {str(p.relative_to(root)): sha256(p) for p in inputs},
        }
    )
    if (output / "result.json").exists():
        result = json.loads((output / "result.json").read_text())
        if result["input_fingerprint"] != fingerprint:
            raise ValueError("Completed run belongs to different inputs")
        if result["artifact_sha256"] != file_hashes(output / "adapter"):
            raise ValueError("Completed adapter artifacts changed")
        return result
    if output.exists() and any(output.iterdir()):
        raise ValueError("Unfinished run directory: use a new empty output directory")
    output.mkdir(parents=True, exist_ok=True)
    lock = output / "training.lock"
    fd = os.open(lock, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
    os.close(fd)
    try:
        provenance = build_manifest(root, inputs, kind="v2_dpo_training")
        provenance.update(
            {
                "input_fingerprint": fingerprint,
                "job": job,
                "settings": settings,
                "environment": environment,
                "bundle_manifest": manifest,
            }
        )
        write_json(output / "manifest.json", provenance)
        set_seed(job["seed"])
        model, tokenizer = load_base(settings)
        rows = _rows(bundle / job["data_file"], job["rows"])
        validation_rows = _rows(bundle / job["validation_file"], job["validation_rows"])
        assert_smoke_covers_rows(rows, tokenizer, smoke.get("fixture_token_lengths", []))
        from redline_align.training import runtime

        runtime.dpo_config = _variant_dpo_config(runtime.dpo_config)
        if settings.get("objective") == "sft":
            trainer = make_sft_trainer(model, tokenizer, rows, settings, output, job["seed"])
        else:
            trainer = make_trainer(model, tokenizer, rows, settings, output, job["seed"], cuda=True)
        before = adapter_digest(trainer.model)
        started = time.monotonic()
        # shortcut: no --resume as in v1 train_job; an interrupted run restarts in a new directory,
        # upgrade when a run nears the job time limit
        trained = trainer.train()
        if not math.isfinite(trained.training_loss):
            raise ValueError("Nonfinite training loss; retain artifacts and inspect")
        if adapter_digest(trainer.model) == before:
            raise ValueError("No adapter update detected")
        # Save before scoring so a validation failure cannot lose the trained adapter.
        trainer.save_model(str(output / "adapter"))
        tokenizer.save_pretrained(output / "adapter")
        trainer.save_state()
        validation_loss, validation_reward = policy.validation_scores(
            trainer.model, tokenizer, validation_rows, settings["beta"]
        )
        if not math.isfinite(validation_loss):
            raise ValueError("Nonfinite validation loss; retain artifacts and inspect")
        result = {
            "status": "complete",
            "run_id": run_id,
            "learning_rate": job["learning_rate"],
            "input_fingerprint": fingerprint,
            "global_step": trained.global_step,
            "metrics": trained.metrics,
            "validation_loss": validation_loss,
            "validation_reward": validation_reward,
            "elapsed_seconds_this_invocation": time.monotonic() - started,
            "peak_cuda_memory_bytes": torch.cuda.max_memory_allocated(),
            "artifact_sha256": file_hashes(output / "adapter"),
            "checkpoint_selection": "final",
            "variant_settings": {key: settings[key] for key in VARIANT_KEYS if key in settings},
        }
        write_json(output / "result.json", result)
        return result
    finally:
        lock.unlink(missing_ok=True)


def _without_grid(settings: dict) -> dict:
    """Settings with the keys that the learning-rate grid is allowed to change removed."""
    return {key: value for key, value in settings.items() if key not in (*GRID_KEYS, *VARIANT_KEYS)}


def _rows(path: Path, expected: int) -> list[dict]:
    """Read a bundle JSONL file and check its declared row count."""
    rows = [json.loads(line) for line in path.read_text().splitlines()]
    if len(rows) != expected:
        raise ValueError(f"Row count changed in {path.name}")
    return rows


def main():
    """Parse command-line arguments and run this module's entry point."""

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=Path.cwd())
    parser.add_argument("--bundle", type=Path, required=True)
    parser.add_argument("--run-id", required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--smoke-report", type=Path, required=True)
    args = parser.parse_args()
    result = train_run(
        args.root.resolve(),
        args.bundle.resolve(),
        args.run_id,
        args.output.resolve(),
        args.smoke_report,
    )
    print({key: result[key] for key in ("status", "run_id", "global_step", "validation_loss")})


if __name__ == "__main__":
    main()
