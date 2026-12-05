"""Run a frozen external clause check with the saved final adapters."""

import hashlib
import json
import os
import subprocess
import sys
import time
from pathlib import Path

import modal

PROJECT = Path("/opt/redline-align")
app = modal.App("redline-align-external-20261203")
volume = modal.Volume.from_name("redline-align-study-20261203")
image = None
gpu_timeout = int(os.environ.get("REDLINE_EXTERNAL_TIMEOUT", "900"))


def sha(path):
    """Return a staged file's SHA-256 digest."""

    return hashlib.sha256(path.read_bytes()).hexdigest()


if modal.is_local():
    ROOT = Path(__file__).resolve().parents[1]
    STAGING = ROOT / "dist/modal-input-20261203"
    EXTERNAL = ROOT / os.environ.get("REDLINE_EXTERNAL_DIR", "runs/external-check-20261203")
    SOURCE_NAME = "src/redline_align/evaluation/generation.py"
    SOURCE = EXTERNAL / "generation.py"
    if not SOURCE.exists():
        SOURCE = ROOT / SOURCE_NAME
    plan = json.loads((EXTERNAL / "plan.json").read_text())
    gpu_timeout = plan.get("budget", {}).get("gpu_timeout_seconds", 900)
    if sha(SOURCE) != plan["source_override_sha256"][SOURCE_NAME]:
        raise ValueError("External generation code changed after its freeze")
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
                "REDLINE_TRAINING_ID": sha(STAGING / "input_manifest.json"),
                "REDLINE_EXTERNAL_ID": sha(EXTERNAL / "inventory.json"),
                "REDLINE_EXTERNAL_SOURCE": sha(SOURCE),
                "REDLINE_EXTERNAL_LAUNCHER": sha(Path(__file__)),
                "REDLINE_EXTERNAL_TIMEOUT": str(gpu_timeout),
            }
        )
        .add_local_dir(STAGING, str(PROJECT), copy=True)
        .add_local_file(SOURCE, str(PROJECT / SOURCE_NAME), copy=True)
        .add_local_file(EXTERNAL / "inventory.json", str(PROJECT / "external.json"), copy=True)
        .add_local_file(Path(__file__), "/root/modal_external.py", copy=True)
    )


def verify():
    """Validate the frozen external generation payload."""

    if sha(PROJECT / "input_manifest.json") != os.environ["REDLINE_TRAINING_ID"]:
        raise ValueError("Training snapshot changed")
    record = json.loads((PROJECT / "input_manifest.json").read_text())
    for name, expected in record["files_sha256"].items():
        if name == "src/redline_align/evaluation/generation.py":
            expected = os.environ["REDLINE_EXTERNAL_SOURCE"]
        if sha(PROJECT / name) != expected:
            raise ValueError(f"External execution source changed: {name}")
    if sha(PROJECT / "external.json") != os.environ["REDLINE_EXTERNAL_ID"]:
        raise ValueError("External prompts changed")
    if sha(Path(__file__)) != os.environ["REDLINE_EXTERNAL_LAUNCHER"]:
        raise ValueError("External launcher changed")
    volume.reload()
    source = Path("/results") / os.environ["REDLINE_TRAINING_ID"]
    return source, source / "external" / os.environ["REDLINE_EXTERNAL_ID"]


@app.function(
    image=image,
    gpu="L4",
    cpu=(2, 4),
    memory=(16384, 32768),
    volumes={"/results": volume},
    timeout=gpu_timeout,
    startup_timeout=600,
    max_containers=4,
    scaledown_window=2,
    retries=0,
    single_use_containers=True,
    include_source=False,
)
def generate(run_id):
    """Generate the external clauses with one declared adapter."""

    source, output = verify()
    folder = output / run_id
    folder.mkdir(parents=True, exist_ok=True)
    attempt = folder / "attempt.json"
    with attempt.open("x") as handle:
        json.dump(
            {"run_id": run_id, "started_unix": time.time(), "timeout_seconds": gpu_timeout}, handle
        )
    volume.commit()
    started = time.monotonic()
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
        str(PROJECT / "external.json"),
        "--run-id",
        run_id,
        "--output",
        str(folder / "work"),
        "--training-output",
        str(source / run_id / "work"),
    ]
    try:
        with (folder / "execution.log").open("w") as log:
            subprocess.run(command, stdout=log, stderr=subprocess.STDOUT, check=True)
        return json.loads((folder / "work/result.json").read_text())
    finally:
        (folder / "invocation.json").write_text(
            json.dumps(
                {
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
    timeout=3600,
    startup_timeout=600,
    max_containers=1,
    scaledown_window=2,
    retries=0,
    single_use_containers=True,
    include_source=False,
)
def orchestrate():
    """Dispatch the four fixed external generation jobs with bounded retries."""

    _, output = verify()
    output.mkdir(parents=True, exist_ok=True)
    marker = output / "dispatch.json"
    state = {"calls": {}, "completed": {}, "failed": {}}
    with marker.open("x") as handle:
        json.dump(state, handle)
    volume.commit()
    calls = []
    for arm in ("conditional", "pooled"):
        for seed in (17, 29):
            run_id = f"{arm}-seed-{seed}"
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
    stage = plan.get("budget", {"allocation": "external_check", "gpu_usd": 5, "judging_usd": 3})
    needed = stage["gpu_usd"] + stage["judging_usd"]
    if (
        budget["allocations_usd"].get(stage["allocation"], 0) < needed
        or sum(budget["allocations_usd"].values()) > budget["total_limit_usd"]
    ):
        raise ValueError("The external stage must fit its allocation and the project ceiling")
    ledger = EXTERNAL / "reservation.json"
    reservation = {
        "gpu_reserved_usd": stage["gpu_usd"],
        "judge_allowance_usd": stage["judging_usd"],
        "actual_billed_usd": None,
        "inventory_sha256": sha(EXTERNAL / "inventory.json"),
        "launcher_sha256": sha(Path(__file__)),
        "status": "dispatching",
    }
    with ledger.open("x") as handle:
        json.dump(reservation, handle, indent=2)
    call = orchestrate.spawn()
    reservation.update(status="submitted", controller_call_id=call.object_id)
    ledger.write_text(json.dumps(reservation, indent=2))
    state = call.get()
    (EXTERNAL / "controller.json").write_text(json.dumps(state, indent=2))
    reservation["status"] = "complete" if len(state["completed"]) == 4 else "incomplete"
    ledger.write_text(json.dumps(reservation, indent=2))
    print(json.dumps({"completed": len(state["completed"]), "failed": state["failed"]}))
