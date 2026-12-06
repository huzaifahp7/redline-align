"""Run the L4 workload check and six matched DPO jobs.

Use .venv-modal/bin/modal run --detach scripts/modal_study.py --stage smoke
Then, after reviewing the successful report, use the same command with --stage train.
"""

import hashlib
import json
import os
import subprocess
import sys
import time
from pathlib import Path

import modal

PROJECT = Path("/opt/redline-align")
app = modal.App(os.environ.get("REDLINE_APP_NAME", "redline-align-study-20261203"))
volume = modal.Volume.from_name("redline-align-study-20261203", create_if_missing=True)
image = None
input_id = os.environ.get("REDLINE_INPUT_ID", "")
if modal.is_local():
    LOCAL_ROOT = Path(__file__).resolve().parents[1]
    STAGING = Path(os.environ.get("REDLINE_STAGING", LOCAL_ROOT / "dist/modal-input-20261203"))
    input_id = hashlib.sha256((STAGING / "input_manifest.json").read_bytes()).hexdigest()
    image = (
        modal.Image.from_registry(
            "python:3.12.10-slim-bookworm@"
            "sha256:fd95fa221297a88e1cf49c55ec1828edd7c5a428187e67b5d1805692d11588db"
        )
        .apt_install("git", "libgomp1")
        .pip_install_from_requirements(str(STAGING / "training/requirements.txt"))
        .env(
            {
                "PYTHONPATH": str(PROJECT / "src"),
                "HF_HOME": "/results/hf-cache",
                "HF_HUB_DISABLE_IMPLICIT_TOKEN": "1",
                "TOKENIZERS_PARALLELISM": "false",
                "PYTHONUNBUFFERED": "1",
                "REDLINE_INPUT_ID": input_id,
            }
        )
        .add_local_dir(STAGING, str(PROJECT), copy=True)
        .add_local_file(Path(__file__), "/root/modal_study.py", copy=True)
    )


@app.function(
    image=image,
    gpu="L4",
    cpu=(2, 4),
    memory=(16384, 32768),
    volumes={"/results": volume},
    timeout=7200,
    startup_timeout=600,
    max_containers=6,
    min_containers=0,
    scaledown_window=2,
    retries=0,
    single_use_containers=True,
    include_source=False,
)
def execute(run_id: str) -> dict:
    """Run the requested smoke or training stage against the verified cloud payload."""

    from redline_align.training.bundle import load_bundle, sha256
    from redline_align.training.runtime import file_hashes, smoke_code_hashes

    volume.reload()
    record_path = PROJECT / "input_manifest.json"
    if sha256(record_path) != input_id:
        raise ValueError("Remote input manifest changed")
    record = json.loads(record_path.read_text())
    if sha256(Path(__file__)) != record["launcher_sha256"]:
        raise ValueError("Remote launcher differs from the staged snapshot")
    for name, expected in record["files_sha256"].items():
        path = (PROJECT / name).resolve()
        if not path.is_relative_to(PROJECT) or sha256(path) != expected:
            raise ValueError(f"Remote input changed: {name}")
    manifest = load_bundle(PROJECT / "bundle")
    if run_id not in ["smoke", *record["jobs"]]:
        raise ValueError("Only the smoke and six declared jobs may run")
    destination = Path("/results") / input_id / run_id
    destination.mkdir(parents=True, exist_ok=True)
    work = destination / "work"
    result_path = work / ("smoke_report.json" if run_id == "smoke" else "result.json")
    if result_path.exists():
        result = json.loads(result_path.read_text())
        if run_id == "smoke":
            assert result["status"] == "passed" and result["code_sha256"] == smoke_code_hashes(
                PROJECT
            )
        else:
            assert result["status"] == "complete"
            assert result["artifact_sha256"] == file_hashes(work / "adapter")
        return {"run_id": run_id, "result": result, "already_complete": True}
    marker = destination / "attempt.json"
    if marker.exists():
        raise ValueError(
            "An earlier attempt exists; inspect it before authorizing an identical restart"
        )
    if run_id != "smoke":
        smoke = destination.parent / "smoke/work/smoke_report.json"
        if not smoke.is_file() or json.loads(smoke.read_text()).get("status") != "passed":
            raise ValueError("The workload smoke must pass before any study training")
    attempt = {
        "run_id": run_id,
        "started_unix": time.time(),
        "input_id": input_id,
        "timeout_seconds": 7200,
        "gpu": "L4",
        "automatic_retries": 0,
        "compute_reservation_usd": 3.0,
        "bundle_sha256": sha256(PROJECT / "bundle/manifest.json"),
        "declared_jobs": len(manifest["jobs"]),
    }
    with marker.open("x") as handle:
        json.dump(attempt, handle, indent=2)
    volume.commit()
    if run_id == "smoke":
        command = [
            sys.executable,
            "-u",
            "-m",
            "redline_align.training.smoke",
            "--root",
            str(PROJECT),
            "--output",
            str(work),
            "--prompt-tokens",
            "1536",
            "--completion-tokens",
            "512",
        ]
    else:
        command = [
            sys.executable,
            "-u",
            "-m",
            "redline_align.training.train",
            "--root",
            str(PROJECT),
            "--bundle",
            str(PROJECT / "bundle"),
            "--run-id",
            run_id,
            "--output",
            str(work),
            "--smoke-report",
            str(destination.parent / "smoke/work/smoke_report.json"),
        ]
    # Metadata/logs live outside the trainer's initially empty output directory.
    started = time.monotonic()
    try:
        with (destination / "execution.log").open("w") as log:
            process = subprocess.Popen(
                command, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True
            )
            for line in process.stdout:
                print(f"[{run_id}] {line}", end="", flush=True)
                log.write(line)
                log.flush()
            code = process.wait()
        if code:
            raise RuntimeError(f"{run_id} failed (exit {code}); original log retained")
        result_path = work / ("smoke_report.json" if run_id == "smoke" else "result.json")
        result = json.loads(result_path.read_text())
        return {"run_id": run_id, "result": result, "elapsed_seconds": time.monotonic() - started}
    finally:
        (destination / "invocation.json").write_text(
            json.dumps(
                {
                    **attempt,
                    "elapsed_seconds": time.monotonic() - started,
                    "billing_note": (
                        "Elapsed compute estimate only; reconcile against Modal billed usage."
                    ),
                },
                indent=2,
            )
        )
        volume.commit()


@app.function(
    image=image,
    cpu=(0.125, 0.25),
    memory=(256, 512),
    volumes={"/results": volume},
    timeout=9000,
    startup_timeout=600,
    max_containers=1,
    min_containers=0,
    scaledown_window=2,
    retries=0,
    single_use_containers=True,
    include_source=False,
)
def orchestrate(jobs: list[str]) -> dict:
    """Keep every GPU call attached to one cloud controller."""
    record = json.loads((PROJECT / "input_manifest.json").read_text())
    if jobs != record["jobs"]:
        raise ValueError("The cloud controller must dispatch exactly the declared six jobs")
    volume.reload()
    output = Path("/results") / input_id / "orchestration"
    output.mkdir(parents=True, exist_ok=True)
    marker = output / "dispatch.json"
    if marker.exists():
        raise ValueError("This frozen batch was already dispatched; inspect recorded call IDs")
    state = {"input_id": input_id, "calls": {}, "completed": {}, "failed": {}}
    marker.write_text(json.dumps(state, indent=2))
    volume.commit()
    calls = []
    for job in jobs:
        call = execute.spawn(job)
        state["calls"][job] = call.object_id
        marker.write_text(json.dumps(state, indent=2))
        volume.commit()
        calls.append((job, call))
    for job, call in calls:
        try:
            result = call.get()
            state["completed"][job] = result
        except Exception as exc:
            state["failed"][job] = str(exc)
        marker.write_text(json.dumps(state, indent=2))
        volume.commit()
    return state


@app.local_entrypoint()
def main(stage: str = "smoke"):
    """Parse command-line arguments and run the selected task."""

    import yaml

    budget = yaml.safe_load((LOCAL_ROOT / "configs/execution_budget.yaml").read_text())
    allocation = os.environ.get("REDLINE_BUDGET_ALLOCATION", "gpu")
    if sum(budget["allocations_usd"].values()) > budget["total_limit_usd"]:
        raise ValueError("Project allocations exceed the authorized total")
    if budget["allocations_usd"].get(allocation, 0) < 22:
        raise ValueError("Allocate USD 22 before dispatching smoke and training")
    record = json.loads((STAGING / "input_manifest.json").read_text())
    if stage not in {"smoke", "train"}:
        raise ValueError("Use smoke or train")
    jobs = ["smoke"] if stage == "smoke" else record["jobs"]
    local = Path(os.environ.get("REDLINE_EXECUTION", LOCAL_ROOT / "runs/modal-execution-20261203"))
    local.mkdir(parents=True, exist_ok=True)
    ledger_path = local / "reservations.json"
    ledger = (
        json.loads(ledger_path.read_text())
        if ledger_path.exists()
        else {"cap_usd": 22, "reservations": {}}
    )
    keys = [f"{input_id}/{job}" for job in jobs]
    if any(key in ledger["reservations"] for key in keys):
        raise ValueError(
            "These calls were already reserved; inspect remote artifacts instead of redispatching"
        )
    if sum(row["reserved_usd"] for row in ledger["reservations"].values()) + 3 * len(jobs) > 21:
        raise ValueError(
            "Bounded first-stage compute allowance exhausted; "
            "USD 1 remains for image/build overhead"
        )
    for key in keys:
        ledger["reservations"][key] = {
            "reserved_usd": 3,
            "status": "dispatching",
            "actual_billed_usd": None,
        }
    ledger_path.write_text(json.dumps(ledger, indent=2))
    if stage == "train":
        # Detached local entrypoints retain only their last triggered function.
        # One remote parent owns every child, so a laptop disconnect cannot orphan five jobs.
        call = orchestrate.spawn(jobs)
        for key in keys:
            ledger["reservations"][key].update(
                status="submitted", controller_call_id=call.object_id
            )
        ledger_path.write_text(json.dumps(ledger, indent=2))
        state = call.get()
        (local / f"{input_id[:12]}-training-controller.json").write_text(
            json.dumps(state, indent=2)
        )
        for key, job in zip(keys, jobs, strict=True):
            result = state["completed"].get(job)
            ledger["reservations"][key].update(
                status="completed" if result else "failed_or_unknown",
                call_id=state["calls"].get(job),
            )
            if result:
                (local / f"{input_id[:12]}-{job}.json").write_text(json.dumps(result, indent=2))
        ledger_path.write_text(json.dumps(ledger, indent=2))
        if state["failed"]:
            raise RuntimeError(json.dumps(state["failed"]))
        print(
            json.dumps(
                {"stage": "train", "completed": len(state["completed"]), "input_id": input_id}
            )
        )
        return
    calls = []
    for key, job in zip(keys, jobs, strict=True):
        call = execute.spawn(job)
        ledger["reservations"][key].update(status="submitted", call_id=call.object_id)
        ledger_path.write_text(json.dumps(ledger, indent=2))
        calls.append((key, job, call))
    errors = []
    for key, job, call in calls:
        try:
            result = call.get()
            (local / f"{input_id[:12]}-{job}.json").write_text(json.dumps(result, indent=2))
            ledger["reservations"][key]["status"] = "completed"
            print(json.dumps({"run_id": job, "status": "completed", "input_id": input_id}))
        except Exception as exc:
            ledger["reservations"][key]["status"] = "failed_or_unknown"
            errors.append(f"{job}: {exc}")
        ledger_path.write_text(json.dumps(ledger, indent=2))
    if errors:
        raise RuntimeError("; ".join(errors))


if __name__ == "__main__":
    print(
        json.dumps(
            {
                "input_id": input_id,
                "gpu": "L4",
                "timeout_seconds": 7200,
                "max_containers": 6,
                "reserved_first_stage_usd": 22,
            },
            indent=2,
        )
    )
