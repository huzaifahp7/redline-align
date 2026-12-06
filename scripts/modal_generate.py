"""Generate all 420 prespecified outputs on L4 from the six completed frozen adapters."""

import hashlib
import json
import os
import subprocess
import sys
import time
from pathlib import Path

import modal

PROJECT = Path("/opt/redline-align")
app = modal.App(os.environ.get("REDLINE_APP_NAME", "redline-align-generation-20261203"))
volume = modal.Volume.from_name("redline-align-study-20261203")
image = None
training_id = os.environ.get("REDLINE_INPUT_ID", "")
inventory_sha = os.environ.get("REDLINE_INVENTORY_SHA", "")
launcher_sha = os.environ.get("REDLINE_GENERATION_LAUNCHER_SHA", "")


def sha(path):
    """Return a staged file's SHA-256 digest."""

    return hashlib.sha256(path.read_bytes()).hexdigest()


if modal.is_local():
    ROOT = Path(__file__).resolve().parents[1]
    STAGING = Path(os.environ.get("REDLINE_STAGING", ROOT / "dist/modal-input-20261203"))
    INVENTORY = Path(
        os.environ.get(
            "REDLINE_INVENTORY", ROOT / "runs/policy-generation-20261203/inventory.private.json"
        )
    )
    training_id, inventory_sha, launcher_sha = (
        sha(STAGING / "input_manifest.json"),
        sha(INVENTORY),
        sha(Path(__file__)),
    )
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
                "REDLINE_INPUT_ID": training_id,
                "REDLINE_INVENTORY_SHA": inventory_sha,
                "REDLINE_GENERATION_LAUNCHER_SHA": launcher_sha,
            }
        )
        .add_local_dir(STAGING, str(PROJECT), copy=True)
        .add_local_file(INVENTORY, str(PROJECT / "generation_inventory.json"), copy=True)
        .add_local_file(Path(__file__), "/root/modal_generate.py", copy=True)
    )


def verify_snapshot():
    """Verify the staged generation snapshot before starting a cloud task."""

    if sha(PROJECT / "input_manifest.json") != training_id:
        raise ValueError("Training snapshot changed")
    record = json.loads((PROJECT / "input_manifest.json").read_text())
    for name, expected in record["files_sha256"].items():
        path = (PROJECT / name).resolve()
        if not path.is_relative_to(PROJECT) or sha(path) != expected:
            raise ValueError(f"Staged file changed: {name}")
    if sha(PROJECT / "generation_inventory.json") != inventory_sha:
        raise ValueError("Generation inventory changed")
    if sha(Path(__file__)) != launcher_sha:
        raise ValueError("Generation launcher changed")
    return record


@app.function(
    image=image,
    gpu="L4",
    cpu=(2, 4),
    memory=(16384, 32768),
    volumes={"/results": volume},
    timeout=3600,
    startup_timeout=600,
    max_containers=7,
    min_containers=0,
    scaledown_window=2,
    retries=0,
    single_use_containers=True,
    include_source=False,
)
def generate(run_id: str):
    """Run one declared policy generation job on the allocated GPU."""

    verify_snapshot()
    volume.reload()
    source = Path("/results") / training_id
    destination = source / "generation" / inventory_sha / run_id
    work = destination / "work"
    destination.mkdir(parents=True, exist_ok=True)
    marker = destination / "attempt.json"
    if marker.exists():
        raise ValueError("An attempt already exists. Inspect it before recovery.")
    attempt = {
        "run_id": run_id,
        "training_id": training_id,
        "inventory_sha256": inventory_sha,
        "launcher_sha256": launcher_sha,
        "started_unix": time.time(),
        "reservation_usd": 2,
        "timeout_seconds": 3600,
        "automatic_retries": 0,
    }
    with marker.open("x") as handle:
        json.dump(attempt, handle, indent=2)
    volume.commit()
    command = [
        sys.executable,
        "-u",
        "-m",
        "redline_align.evaluation.generation",
        "--root",
        str(PROJECT),
        "--bundle",
        str(PROJECT / "bundle"),
        "--inventory",
        str(PROJECT / "generation_inventory.json"),
        "--run-id",
        run_id,
        "--output",
        str(work),
    ]
    if run_id != "base":
        command.extend(["--training-output", str(source / run_id / "work")])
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
            if process.wait():
                raise RuntimeError(f"Generation failed for {run_id}. Raw artifacts are preserved.")
        return json.loads((work / "result.json").read_text())
    finally:
        (destination / "invocation.json").write_text(
            json.dumps(
                {
                    **attempt,
                    "elapsed_seconds": time.monotonic() - started,
                    "actual_billed_usd": None,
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
    timeout=5400,
    startup_timeout=600,
    max_containers=1,
    min_containers=0,
    scaledown_window=2,
    retries=0,
    single_use_containers=True,
    include_source=False,
)
def orchestrate():
    """Dispatch the fixed generation jobs and persist their call identities."""

    record = verify_snapshot()
    volume.reload()
    source = Path("/results") / training_id
    for job in record["jobs"]:
        result = json.loads((source / job / "work/result.json").read_text())
        if result["status"] != "complete" or result["run_id"] != job:
            raise ValueError("All six final checkpoints must be complete before evaluation")
    output = source / "generation" / inventory_sha
    output.mkdir(parents=True, exist_ok=True)
    marker = output / "dispatch.json"
    if marker.exists():
        raise ValueError("The fixed generation batch was already dispatched")
    state = {"calls": {}, "completed": {}, "failed": {}, "inventory_sha256": inventory_sha}
    marker.write_text(json.dumps(state, indent=2))
    volume.commit()
    calls = []
    for run_id in ["base", *record["jobs"]]:
        call = generate.spawn(run_id)
        state["calls"][run_id] = call.object_id
        marker.write_text(json.dumps(state, indent=2))
        volume.commit()
        calls.append((run_id, call))
    for run_id, call in calls:
        try:
            state["completed"][run_id] = call.get()
        except Exception as exc:
            state["failed"][run_id] = str(exc)
        marker.write_text(json.dumps(state, indent=2))
        volume.commit()
    return state


@app.local_entrypoint()
def main():
    """Parse command-line arguments and run the selected task."""

    import yaml

    budget = yaml.safe_load((ROOT / "configs/execution_budget.yaml").read_text())
    allocation = os.environ.get("REDLINE_BUDGET_ALLOCATION", "gpu_inference")
    if sum(budget["allocations_usd"].values()) > budget["total_limit_usd"]:
        raise ValueError("Project allocations exceed the authorized total")
    if budget["allocations_usd"].get(allocation, 0) < 15:
        raise ValueError("Allocate USD 15 before dispatch: seven USD 2 calls plus USD 1 setup")
    local = Path(os.environ.get("REDLINE_EXECUTION", ROOT / "runs/modal-generation-20261203"))
    local.mkdir(parents=True, exist_ok=True)
    ledger = local / "reservation.json"
    if ledger.exists():
        raise ValueError("Already reserved. Inspect the recorded controller.")
    reservation = {
        "reserved_usd": 15,
        "actual_billed_usd": None,
        "training_id": training_id,
        "inventory_sha256": inventory_sha,
        "launcher_sha256": launcher_sha,
        "status": "dispatching",
    }
    # Save the reservation before starting any GPU calls.
    ledger.write_text(json.dumps(reservation, indent=2))
    call = orchestrate.spawn()
    reservation.update(status="submitted", controller_call_id=call.object_id)
    ledger.write_text(json.dumps(reservation, indent=2))
    state = call.get()
    (local / "controller.json").write_text(json.dumps(state, indent=2))
    reservation["status"] = "complete" if len(state["completed"]) == 7 else "incomplete"
    ledger.write_text(json.dumps(reservation, indent=2))
    print(json.dumps({"completed": len(state["completed"]), "failed": state["failed"]}))


if __name__ == "__main__":
    print(
        json.dumps(
            {
                "training_id": training_id,
                "inventory_sha256": inventory_sha,
                "outputs": 420,
                "gpu": "L4",
                "required_allowance_usd": 15,
            },
            indent=2,
        )
    )
