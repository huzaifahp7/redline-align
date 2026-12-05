"""Run one final-checkpoint DPO job from a verified six-job study bundle."""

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


def train_job(
    root: Path,
    bundle: Path,
    run_id: str,
    output: Path,
    smoke_report: Path,
    *,
    resume: Path | None = None,
) -> dict:
    """Run one frozen training job and save its adapter and execution receipt."""

    import torch
    from transformers import set_seed

    manifest = load_bundle(bundle)
    jobs = {job["run_id"]: job for job in manifest["jobs"]}
    if run_id not in jobs:
        raise ValueError("Run ID is not declared in the frozen bundle")
    job = jobs[run_id]
    settings = json.loads((bundle / "training.json").read_text())
    environment = check_environment(cuda=True, compute_dtype=compute_dtype_name(settings))
    smoke = json.loads(smoke_report.read_text())
    if (
        smoke.get("status") != "passed"
        or smoke.get("mode") != "qwen4b_qlora_cuda"
        or smoke.get("base_revision") != settings["base_revision"]
        or smoke.get("settings") != settings
        or smoke.get("code_sha256") != smoke_code_hashes(root)
        or smoke.get("environment") != environment
    ):
        raise ValueError("Run a successful GPU smoke test with these exact settings/environment")
    inputs = [
        root / "configs/training.yaml",
        root / "training/requirements.txt",
        *sorted((root / "src/redline_align/training").glob("*.py")),
    ]
    fingerprint = digest(
        {
            "bundle": sha256(bundle / "manifest.json"),
            "job": job,
            "code": {str(p.relative_to(root)): sha256(p) for p in inputs},
        }
    )
    output.mkdir(parents=True, exist_ok=True)
    if (output / "result.json").exists():
        result = json.loads((output / "result.json").read_text())
        if result["input_fingerprint"] != fingerprint:
            raise ValueError("Completed run belongs to different inputs")
        if result["artifact_sha256"] != file_hashes(output / "adapter"):
            raise ValueError("Completed adapter artifacts changed")
        return result
    if (output / "manifest.json").exists():
        saved = json.loads((output / "manifest.json").read_text())
        if saved["input_fingerprint"] != fingerprint or resume is None:
            raise ValueError("Interrupted job requires the same inputs and an explicit checkpoint")
    elif any(output.iterdir()) or resume is not None:
        raise ValueError("New job requires an empty directory and no external checkpoint")
    if resume is not None and (
        not resume.resolve().is_relative_to(output.resolve())
        or not (resume / "trainer_state.json").is_file()
    ):
        raise ValueError("Resume only a saved checkpoint from this run")
    lock = output / "training.lock"
    fd = os.open(lock, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
    os.close(fd)
    try:
        if not (output / "manifest.json").exists():
            provenance = build_manifest(root, inputs, kind="dpo_training")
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
        rows = [json.loads(line) for line in (bundle / job["data_file"]).read_text().splitlines()]
        if len(rows) != job["rows"]:
            raise ValueError("Training row count changed")
        assert_smoke_covers_rows(rows, tokenizer, smoke.get("fixture_token_lengths", []))
        trainer = make_trainer(model, tokenizer, rows, settings, output, job["seed"], cuda=True)
        before = adapter_digest(trainer.model)
        started = time.monotonic()
        trained = trainer.train(resume_from_checkpoint=str(resume) if resume else None)
        if not math.isfinite(trained.training_loss):
            raise ValueError(
                "Nonfinite training loss; retain artifacts and inspect before proceeding"
            )
        if adapter_digest(trainer.model) == before:
            raise ValueError("No adapter update detected")
        trainer.save_model(str(output / "adapter"))
        tokenizer.save_pretrained(output / "adapter")
        trainer.save_state()
        result = {
            "status": "complete",
            "run_id": run_id,
            "input_fingerprint": fingerprint,
            "global_step": trained.global_step,
            "metrics": trained.metrics,
            "elapsed_seconds_this_invocation": time.monotonic() - started,
            "peak_cuda_memory_bytes": torch.cuda.max_memory_allocated(),
            "artifact_sha256": file_hashes(output / "adapter"),
            "checkpoint_selection": "final",
        }
        write_json(output / "result.json", result)
        return result
    finally:
        lock.unlink(missing_ok=True)


def main():
    """Parse command-line arguments and run this module's entry point."""

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=Path.cwd())
    parser.add_argument("--bundle", type=Path, required=True)
    parser.add_argument("--run-id", required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--smoke-report", type=Path, required=True)
    parser.add_argument("--resume", type=Path)
    args = parser.parse_args()
    result = train_job(
        args.root.resolve(),
        args.bundle.resolve(),
        args.run_id,
        args.output.resolve(),
        args.smoke_report,
        resume=args.resume,
    )
    print({key: result[key] for key in ("status", "run_id", "global_step")})


if __name__ == "__main__":
    main()
