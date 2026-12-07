"""Run v2 smoke, training, generation, fetch and billing on Modal, only in the configured workspace.

Stages: stage, smoke, train, generate, fetch, billing. --stage is required; a bare run launches
nothing. Importing this file locally runs modal_guard.check_launch before any App, Volume or image
is created, so every local entry (run, deploy, serve, shell, any ::function) refuses in the wrong
workspace or without a budget. Inside the container, every remote function first asks Modal for
its workspace. `stage` only copies files locally; `fetch` and `billing` only read the volume or the
billing API from this guarded process.
Example: MODAL_PROFILE=azq .venv-modal/bin/modal run --detach scripts/v2_modal.py --stage smoke
"""

import hashlib
import json
import os
import shutil
import subprocess
import sys
import time
from pathlib import Path

import modal
import yaml

ROOT = Path(__file__).resolve().parents[1]
PROJECT = Path("/opt/redline-align")
CONFIG_PATH = ROOT / "configs/v2/modal.yaml"
STAGING = Path(os.environ.get("REDLINE_V2_STAGING", ROOT / "dist/v2-modal-input"))
EXECUTION = Path(os.environ.get("REDLINE_V2_EXECUTION", ROOT / "runs/v2-modal-execution"))
STAGES = ("stage", "smoke", "train", "generate", "score", "fetch", "billing")
POLICY_MODULE = "redline_align.v2.policy"
# File names inside a task's volume directory; execute writes them and fetch reads them.
WORK = "work"
RESULT = "result.json"
TRAINER_STATE = "trainer_state.json"
ADAPTER = "adapter"
CLAUSES = "clauses.jsonl"
REWARDS = "rewards.jsonl"
EXECUTION_LOG = "execution.log"
REWARDS_LOG = "execution-rewards.log"
# [GUESS] Unverified Modal list price for L4; check the pricing page before relying on it.
L4_USD_PER_HOUR = 0.80

if modal.is_local():
    sys.path.insert(0, str(ROOT / "src"))
from redline_align.v2 import modal_guard  # noqa: E402

if modal.is_local():
    CONFIG = yaml.safe_load(CONFIG_PATH.read_text())
    # Runs before any App, Volume or image exists; every local entry imports this file.
    WORKSPACE = modal_guard.check_launch(CONFIG)
else:
    CONFIG = json.loads(os.environ["REDLINE_MODAL_CONFIG"])
    # A container may import this file in another workspace; refuse before creating anything.
    WORKSPACE = modal_guard.require_workspace(modal_guard.active_workspace(), CONFIG)

app = modal.App(CONFIG["app_name"])
volume = modal.Volume.from_name(CONFIG["volume_name"], create_if_missing=True)


def sha(path: Path) -> str:
    """Return a file's SHA-256 digest."""

    return hashlib.sha256(path.read_bytes()).hexdigest()


input_id = os.environ.get("REDLINE_INPUT_ID", "")
image = None
if modal.is_local() and (STAGING / "input_manifest.json").exists():
    input_id = sha(STAGING / "input_manifest.json")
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
                "REDLINE_MODAL_CONFIG": json.dumps(CONFIG),
            }
        )
        .add_local_dir(STAGING, str(PROJECT), copy=True)
        .add_local_file(Path(__file__), "/root/v2_modal.py", copy=True)
    )


def task_dir(input_id: str, run_id: str, stage: str, split: str = "") -> str:
    """A task's directory relative to the volume root; the volume is mounted at /results."""

    parts = [input_id, run_id]
    if stage == "generate":
        parts.append(f"generation-{split}")
    elif stage == "score":
        parts.append(f"score-{split}")  # a checkpoint score uses split "<split>-<checkpoint>"
    return "/".join(parts)


def policy_generate_args(
    run_id: str, bundle: Path, adapter: Path | None, scenarios: Path, output: Path
) -> list[str]:
    """Arguments of `policy generate`; adapter None is the base policy, whose id is 'base'."""

    adapter_args = [] if adapter is None else ["--adapter", str(adapter)]
    return [
        "generate",
        "--root",
        str(PROJECT),
        "--policy-id",
        run_id,
        "--bundle",
        str(bundle),
        *adapter_args,
        "--scenarios",
        str(scenarios),
        "--output",
        str(output),
        "--profiles",
        "protect",
        "close",
    ]


def policy_rewards_args(
    run_id: str, bundle: Path, adapter: Path, rows: Path, output: Path
) -> list[str]:
    """Arguments of `policy rewards` for one trained run on the test split."""

    return [
        "rewards",
        "--root",
        str(PROJECT),
        "--policy-id",
        run_id,
        "--bundle",
        str(bundle),
        "--adapter",
        str(adapter),
        "--rows",
        str(rows),
        "--output",
        str(output),
    ]


def verify_workspace() -> str:
    """Ask Modal for the container's workspace; refuse unless it is the configured one."""

    return modal_guard.require_workspace(modal_guard.active_workspace(), CONFIG)


def verify_snapshot() -> dict:
    """Check the container's copy of the staged inputs against the staged manifest."""

    if sha(PROJECT / "input_manifest.json") != input_id:
        raise ValueError("Remote input manifest changed")
    record = json.loads((PROJECT / "input_manifest.json").read_text())
    if sha(Path(__file__)) != record["launcher_sha256"]:
        raise ValueError("Remote launcher differs from the staged snapshot")
    for name, expected in record["files_sha256"].items():
        path = (PROJECT / name).resolve()
        if not path.is_relative_to(PROJECT) or sha(path) != expected:
            raise ValueError(f"Remote input changed: {name}")
    return record


def allowed_runs(record: dict, stage: str) -> set[str]:
    """Run ids a stage may take; generation and fetch also accept `base` (the untrained policy)."""

    if stage == "smoke":
        return {"smoke"}
    return set(record["runs"]) | ({"base"} if stage in {"generate", "fetch", "score"} else set())


def smoke_passed(base: Path) -> bool:
    """Return whether the workload smoke of this input passed."""

    report = base / "smoke" / WORK / "smoke_report.json"
    return report.is_file() and json.loads(report.read_text()).get("status") == "passed"


def run_logged(command: list[str], label: str, log_path: Path) -> None:
    """Run a command, echo its output, and keep a copy of the log in the volume."""

    with log_path.open("w") as log:
        process = subprocess.Popen(
            command, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True
        )
        for line in process.stdout:
            print(f"[{label}] {line}", end="", flush=True)
            log.write(line)
            log.flush()
        code = process.wait()
    if code:
        raise RuntimeError(f"{label} failed (exit {code}); the log is kept at {log_path}")


def train_summary(work: Path) -> dict:
    """The numbers of a finished training run that the controller summary shows."""

    result = json.loads((work / RESULT).read_text())
    return {
        "training_loss": result["metrics"].get("train_loss"),
        "global_step": result["global_step"],
        "training_seconds": result["elapsed_seconds_this_invocation"],
        "validation_loss": result["validation_loss"],
        "peak_cuda_memory_bytes": result["peak_cuda_memory_bytes"],
    }


@app.function(
    image=image,
    gpu=CONFIG["gpu"],
    cpu=(2, 4),
    memory=(16384, 32768),
    volumes={"/results": volume},
    timeout=CONFIG["timeout_seconds"],
    startup_timeout=600,
    max_containers=CONFIG["max_containers"],
    min_containers=0,
    scaledown_window=2,
    retries=0,
    single_use_containers=True,
    include_source=False,
)
def execute(stage: str, run_id: str, split: str, scenarios_text: str, rows_text: str) -> dict:
    """Run one smoke, training or generation task on the GPU."""

    workspace = verify_workspace()
    record = verify_snapshot()
    volume.reload()
    base = Path("/results") / input_id
    destination = Path("/results") / task_dir(input_id, run_id, stage, split)
    work = destination / WORK
    adapter = Path("/results") / task_dir(input_id, run_id, "train") / WORK / ADAPTER
    if (stage == "score" or (stage == "generate" and split == "validation")) and rows_text:
        # score (and validation generate) read adapters trained under an earlier input id,
        # passed in rows_text as "<input_id>" or "<input_id>:<checkpoint dir>"
        # (e.g. checkpoint-100, a mid-run adapter).
        source_input, _, checkpoint = rows_text.strip().partition(":")
        adapter = (
            Path("/results")
            / task_dir(source_input, run_id, "train")
            / WORK
            / (checkpoint or ADAPTER)
        )
    if stage == "score" and run_id != "base" and not adapter.is_dir():
        raise ValueError(f"score needs the trained adapter at {adapter}")
    if stage == "train" and not smoke_passed(base):
        raise ValueError("The workload smoke must pass before any training")
    if stage == "generate" and run_id != "base" and not adapter.is_dir():
        raise ValueError("Generation needs the trained adapter of this run")
    destination.mkdir(parents=True, exist_ok=True)
    marker = destination / "attempt.json"
    if marker.exists():
        raise ValueError("An earlier attempt exists; inspect it before an identical restart")
    attempt = {
        "stage": stage,
        "run_id": run_id,
        "split": split or None,
        "input_id": input_id,
        "workspace": workspace,
        "gpu": CONFIG["gpu"],
        "timeout_seconds": CONFIG["timeout_seconds"],
        "automatic_retries": 0,
        "started_unix": time.time(),
    }
    with marker.open("x") as handle:
        json.dump(attempt, handle, indent=2)
    volume.commit()
    started = time.monotonic()
    summary = {}
    try:
        if stage == "smoke":
            run_logged(
                [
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
                ],
                run_id,
                destination / EXECUTION_LOG,
            )
        elif stage == "train":
            run_logged(
                [
                    sys.executable,
                    "-u",
                    "-m",
                    "redline_align.v2.train",
                    "--root",
                    str(PROJECT),
                    "--bundle",
                    str(PROJECT / record["runs"][run_id]),
                    "--run-id",
                    run_id,
                    "--output",
                    str(work),
                    "--smoke-report",
                    str(base / "smoke" / WORK / "smoke_report.json"),
                ],
                run_id,
                destination / EXECUTION_LOG,
            )
            summary = train_summary(work)
        elif stage == "score":
            # Rows are the bundle's own <run>-<split>.jsonl; base scores the first bundle's rows
            # (every bundle of one dataset holds the same pairs).
            source = record["runs"].get(run_id, next(iter(record["runs"].values())))
            bundle = PROJECT / source
            rows = bundle / f"{Path(source).name}-{split.split('-')[0]}.jsonl"
            is_base = run_id == "base"
            run_logged(
                [
                    sys.executable,
                    "-u",
                    "-m",
                    POLICY_MODULE,
                    "scores",
                    "--root",
                    str(PROJECT),
                    "--policy-id",
                    run_id,
                    "--bundle",
                    str(bundle),
                    "--adapter",
                    "NONE" if is_base else str(adapter),
                    "--rows",
                    str(rows),
                    "--output",
                    str(work / "scores.json"),
                ],
                run_id,
                destination / EXECUTION_LOG,
            )
        else:
            # [GUESS] base generation has no bundle of its own; it reads the base model
            # settings, which the first staged bundle carries.
            bundle = PROJECT / record["runs"].get(run_id, next(iter(record["runs"].values())))
            scenarios = destination / "scenarios.jsonl"
            scenarios.write_text(scenarios_text)
            is_base = run_id == "base"
            run_logged(
                [
                    sys.executable,
                    "-u",
                    "-m",
                    POLICY_MODULE,
                    *policy_generate_args(
                        run_id, bundle, None if is_base else adapter, scenarios, work / CLAUSES
                    ),
                ],
                run_id,
                destination / EXECUTION_LOG,
            )
            if not is_base and split == "test":
                rows = destination / "rows.jsonl"
                rows.write_text(rows_text)
                run_logged(
                    [
                        sys.executable,
                        "-u",
                        "-m",
                        POLICY_MODULE,
                        *policy_rewards_args(run_id, bundle, adapter, rows, work / REWARDS),
                    ],
                    run_id,
                    destination / REWARDS_LOG,
                )
    finally:
        (destination / "outcome.json").write_text(
            json.dumps({"elapsed_seconds": time.monotonic() - started}, indent=2)
        )
        volume.commit()
    return {
        "stage": stage,
        "run_id": run_id,
        "split": split or None,
        "output": str(work),
        **summary,
    }


@app.function(
    image=image,
    cpu=(0.125, 0.25),
    memory=(256, 512),
    volumes={"/results": volume},
    timeout=86400,  # [GUESS] longest function timeout; children may run in queue for a while
    startup_timeout=600,
    max_containers=1,
    min_containers=0,
    scaledown_window=2,
    retries=0,
    single_use_containers=True,
    include_source=False,
)
def orchestrate(
    stage: str, runs: list[str], split: str, scenarios_text: str, rows_text: str
) -> dict:
    """Dispatch every child task from one cloud controller so none are orphaned."""

    verify_workspace()
    record = verify_snapshot()
    unknown = sorted(set(runs) - allowed_runs(record, stage))
    if unknown:
        raise ValueError(f"Runs not in the staged bundles, nothing dispatched: {unknown}")
    volume.reload()
    dispatch_id = hashlib.sha256(json.dumps([stage, split, runs]).encode()).hexdigest()[:16]
    output = Path("/results") / input_id / "orchestration"
    output.mkdir(parents=True, exist_ok=True)
    marker = output / f"{stage}-{dispatch_id}.json"
    if marker.exists():
        raise ValueError("This batch was already dispatched; inspect the recorded call IDs")
    state = {"calls": {}, "completed": {}, "failed": {}}
    marker.write_text(json.dumps(state, indent=2))
    volume.commit()
    calls = []
    for run_id in runs:
        call = execute.spawn(stage, run_id, split, scenarios_text, rows_text)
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


def fetch_plan(input_id: str, run_id: str, split: str, output: Path) -> list[tuple[str, Path]]:
    """(volume path, local path) pairs that fetch copies for one run. Adapters are never listed."""

    # [GUESS] volume paths are written with a leading slash, the volume's root, as in /<input_id>/.
    plan = []
    if run_id != "base":
        train = task_dir(input_id, run_id, "train")
        plan += [
            (f"/{train}/{WORK}/{RESULT}", output / "results" / run_id / RESULT),
            (f"/{train}/{WORK}/{TRAINER_STATE}", output / "results" / run_id / TRAINER_STATE),
            (f"/{train}/{EXECUTION_LOG}", output / "logs" / f"{run_id}-train.log"),
        ]
    generation = task_dir(input_id, run_id, "generate", split)
    plan += [
        (f"/{generation}/{WORK}/{CLAUSES}", output / "generations" / f"{run_id}__{split}.jsonl"),
        (f"/{generation}/{EXECUTION_LOG}", output / "logs" / f"{run_id}-{split}-generation.log"),
    ]
    if split == "test" and run_id != "base":
        plan += [
            (f"/{generation}/{WORK}/{REWARDS}", output / "rewards" / f"{run_id}.jsonl"),
            (f"/{generation}/{REWARDS_LOG}", output / "logs" / f"{run_id}-test-rewards.log"),
        ]
    return plan


def fetch_runs(input_id: str, runs: list[str], split: str, output: Path) -> dict:
    """Copy each run's results from the volume to local files; missing remote files are reported."""

    fetched, missing = [], []
    for run_id in runs:
        for remote, local in fetch_plan(input_id, run_id, split, output):
            try:
                data = b"".join(volume.read_file(remote))
            except FileNotFoundError:
                missing.append(remote)
                continue
            local.parent.mkdir(parents=True, exist_ok=True)
            local.write_bytes(data)
            fetched.append(str(local))
    return {"fetched": fetched, "missing": missing}


def billing_report() -> dict:
    """Return the workspace's metered and billed cost for the current billing cycle."""

    try:
        # [GUESS: unexecuted] Workspace.billing.summary() with no cycle, which Modal's SDK
        # documents as the current billing month.
        summary = modal.Workspace.from_context().billing.summary()
    except Exception as exc:  # reported, not raised: the owner reads the error
        return {"workspace": WORKSPACE, "error": f"{type(exc).__name__}: {exc}"}
    return {
        "workspace": WORKSPACE,
        "cycle_start": summary.start.isoformat(),
        "cycle_end": summary.end.isoformat(),
        "metered_cost_usd": str(summary.metered_cost),
        "billed_cost_usd": str(summary.billed_cost),
        "metered_cost_breakdown_usd": {
            k: str(v) for k, v in summary.metered_cost_breakdown.items()
        },
        "adjustments_usd": {k: str(v) for k, v in summary.adjustments.items()},
    }


def stage(bundles: list[Path], output: Path) -> dict:
    """Copy src, configs, prompts, requirements and one bundle per run into a staging directory."""

    ledger_path = EXECUTION / "reservations.json"
    manifest_path = output / "input_manifest.json"
    if manifest_path.exists() and ledger_path.exists():
        prefix = sha(manifest_path) + "/"
        if any(
            key.startswith(prefix) for key in json.loads(ledger_path.read_text())["reservations"]
        ):
            raise ValueError("This snapshot was dispatched; stage into a new directory")
    if output.exists():
        shutil.rmtree(output)
    files = []
    for directory, pattern in (("src", "*.py"), ("configs", "*.yaml"), ("prompts", "*.jinja")):
        files.extend((path, path.relative_to(ROOT)) for path in (ROOT / directory).rglob(pattern))
    files.append((ROOT / "training/requirements.txt", Path("training/requirements.txt")))
    runs = {}
    for bundle in bundles:
        jobs = json.loads((bundle / "manifest.json").read_text())["jobs"]
        if len(jobs) != 1:
            raise ValueError(f"{bundle} must hold exactly one run")
        run_id = jobs[0]["run_id"]
        if run_id in runs or run_id == "base":
            raise ValueError(f"Bundle run id {run_id!r} is duplicated or reserved")
        runs[run_id] = f"bundles/{bundle.name}"
        files.extend(
            (path, Path("bundles") / bundle.name / path.name)
            for path in bundle.iterdir()
            if path.is_file()
        )
    for source, relative in files:
        (output / relative).parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(source, output / relative)
    record = {
        "kind": "v2_modal_input",
        "workspace": CONFIG["workspace"],
        "gpu": CONFIG["gpu"],
        "runs": runs,
        "files_sha256": {
            str(rel): sha(output / rel) for _, rel in sorted(files, key=lambda f: str(f[1]))
        },
        "launcher_sha256": sha(Path(__file__)),
        "includes_credentials": False,
    }
    manifest_path.write_text(json.dumps(record, indent=2))
    return {
        "staging": str(output),
        "input_manifest_sha256": sha(manifest_path),
        "runs": sorted(runs),
    }


build_snapshot = stage  # the entrypoint's --stage argument shadows the name `stage` inside main


RETRYABLE = {"failed_or_unknown", "submitted", "dispatching"}


def plan_retry(reservations: dict, keys: dict[str, str]) -> dict[str, tuple[str, int]]:
    """For --retry: each run's new ledger key `<key>#retry<n>` and n; refuse what is not retryable.

    A run is retryable only when its latest reservation (the original key or its last retry) did
    not complete. Earlier entries are never changed, so every attempt stays visible and counts
    toward the ceiling.
    """
    plan = {}
    for run, key in keys.items():
        if key not in reservations:
            raise ValueError(f"--retry {run}: no earlier reservation to retry")
        retries = [k for k in reservations if k.startswith(key + "#retry")]
        latest = reservations[key + f"#retry{len(retries)}"] if retries else reservations[key]
        if latest["status"] not in RETRYABLE:
            raise ValueError(f"--retry {run}: latest attempt is {latest['status']!r}, not failed")
        plan[run] = (key + f"#retry{len(retries) + 1}", len(retries) + 1)
    return plan


def move_attempt(vol, task: str, n: int) -> list[str]:
    """Move a task directory's attempt files on the volume into `<task>/preempted-<n>/`.

    Copies file by file (V1 volumes refuse recursive copies), then removes the originals; earlier
    preempted-* folders and a training run's generation-* folders stay where they are.
    """
    target = f"/{task}/preempted-{n}"
    try:
        entries = vol.listdir(f"/{task}")
    except (FileNotFoundError, modal.exception.NotFoundError):
        return []  # nothing on the volume for this task
    names = [
        entry.path.rsplit("/", 1)[-1]
        for entry in entries
        if not entry.path.rsplit("/", 1)[-1].startswith(("preempted-", "generation-", "score-"))
    ]
    prefix = task.strip("/") + "/"
    for name in names:
        files = [
            e.path
            for e in vol.listdir(f"/{task}/{name}", recursive=True)
            if e.type == modal.volume.FileEntryType.FILE
        ]
        for path in files:
            relative = path.strip("/").removeprefix(prefix)
            parent = relative.rsplit("/", 1)[0] if "/" in relative else ""
            vol.copy_files([f"/{path.strip('/')}"], f"{target}/{parent}".rstrip("/"))
    for name in names:
        vol.remove_file(f"/{task}/{name}", recursive=True)
    return names


def plan_targets(
    stage: str, names: list[str], split: str, scenarios: str, rows: str, record: dict
) -> list[str]:
    """Return the run ids one dispatch takes, or raise before anything is reserved."""

    if stage == "smoke":
        targets = ["smoke"]
    else:
        targets = list(record["runs"]) if names == ["all"] else names
    unknown = sorted(set(targets) - allowed_runs(record, stage))
    if not targets or unknown:
        raise ValueError(f"Unknown or empty run ids: {unknown or 'none given'}")
    if len(targets) > CONFIG["max_containers"]:
        raise ValueError(
            f"{len(targets)} tasks exceed max_containers {CONFIG['max_containers']}: a dispatch "
            "waits in queue longer than the orchestrator's timeout covers. Dispatch in batches of "
            f"at most {CONFIG['max_containers']} run ids, one --runs per batch."
        )
    if stage == "score" and split.split("-")[0] not in {"train", "validation"}:
        raise ValueError("score needs --split train|validation[-<label>] (the bundle's rows)")
    if stage == "generate":
        if split not in {"validation", "test"} or not scenarios:
            raise ValueError("generate needs --split validation|test and --scenarios FILE")
        if split == "validation" and rows:
            raise ValueError("--rows is only for --split test: validation runs no rewards")
        if split == "test" and any(run != "base" for run in targets) and not rows:
            raise ValueError("generate --split test of a trained run needs --rows FILE for rewards")
    return targets


@app.local_entrypoint()
def main(
    stage: str,
    runs: str = "",
    split: str = "",
    scenarios: str = "",
    rows: str = "",
    bundles: str = "",
    output: str = "runs/v2",
    retry: bool = False,
    adapter_input: str = "",
):
    """Run one v2 stage; the workspace and budget were already checked at import.

    --retry (train/generate only) relaunches runs whose last attempt did not complete, e.g. after
    preemption: the remote attempt moves to `<task>/preempted-<n>/` and the new reservation is
    recorded as `<key>#retry<n>`. Without it, an earlier reservation refuses the launch.
    """

    budget = modal_guard.require_budget(CONFIG)
    print(json.dumps({"verified_workspace": WORKSPACE, "stage": stage, "gpu": CONFIG["gpu"]}))
    if stage not in STAGES:
        raise ValueError(f"--stage is required and must be one of: {', '.join(STAGES)}")
    if stage == "billing":
        print(json.dumps(billing_report(), indent=2))
        return
    if stage == "stage":
        dirs = [Path(item.strip()).resolve() for item in bundles.split(",") if item.strip()]
        print(json.dumps(build_snapshot(dirs, STAGING), indent=2))
        return
    names = [item.strip() for item in runs.split(",") if item.strip()]
    if not input_id:
        raise ValueError("No staged snapshot; run --stage stage with --bundles first")
    record = json.loads((STAGING / "input_manifest.json").read_text())
    if stage == "fetch":
        if split not in {"validation", "test"}:
            raise ValueError("fetch needs --split validation|test")
        unknown = sorted(set(names) - allowed_runs(record, "fetch"))
        if not names or unknown:
            raise ValueError(f"Unknown or empty run ids: {unknown or 'none given'}")
        print(json.dumps(fetch_runs(input_id, names, split, Path(output)), indent=2))
        return
    targets = plan_targets(stage, names, split, scenarios, rows, record)
    scenarios_text = Path(scenarios).read_text() if stage == "generate" else ""
    rows_text = Path(rows).read_text() if stage == "generate" and rows else ""
    if stage == "score" or (stage == "generate" and split == "validation" and adapter_input):
        rows_text = adapter_input  # input id whose trained adapters this stage reads
    keys = {run: f"{input_id}/{stage}/{split or '-'}/{run}" for run in targets}
    EXECUTION.mkdir(parents=True, exist_ok=True)
    ledger_path = EXECUTION / "reservations.json"
    ledger = json.loads(ledger_path.read_text()) if ledger_path.exists() else {"reservations": {}}
    ledger["cap_usd"] = budget
    if retry:
        if stage not in {"train", "generate", "score"}:
            raise ValueError("--retry applies to train, generate and score only")
        retries = plan_retry(ledger["reservations"], keys)
        for run, (_, n) in retries.items():
            moved = move_attempt(volume, task_dir(input_id, run, stage, split), n)
            print(json.dumps({"retry": run, "n": n, "moved_to_preempted": moved}))
        # The controller refuses a batch it has dispatched before; a retried batch's record
        # moves to orchestration/preempted-<n>/ like the attempt files.
        batch = hashlib.sha256(json.dumps([stage, split, list(targets)]).encode()).hexdigest()
        marker = f"{input_id}/orchestration/{stage}-{batch[:16]}.json"
        n = max(n for _, n in retries.values())
        try:
            volume.copy_files([f"/{marker}"], f"/{input_id}/orchestration/preempted-{n}")
            volume.remove_file(f"/{marker}")
        except (FileNotFoundError, modal.exception.NotFoundError, modal.exception.InvalidError):
            pass  # no earlier controller record for exactly this batch
        keys = {run: retries[run][0] for run in keys}
    elif any(key in ledger["reservations"] for key in keys.values()):
        raise ValueError("These tasks were already reserved; inspect the remote results first")
    reserve = round(CONFIG["timeout_seconds"] / 3600 * L4_USD_PER_HOUR, 2)
    spent = sum(row["reserved_usd"] for row in ledger["reservations"].values())
    total = spent + reserve * len(keys)
    if total > budget:
        raise ValueError(
            f"{len(keys)} task(s) at USD {reserve:.2f} each bring the reservations to "
            f"USD {total:.2f}, above gpu_budget_usd {budget:g}; raise the budget or request "
            "fewer runs"
        )
    for key in keys.values():
        ledger["reservations"][key] = {
            "reserved_usd": reserve,
            "status": "dispatching",
            "workspace": WORKSPACE,
        }
    ledger_path.write_text(json.dumps(ledger, indent=2))
    call = orchestrate.spawn(stage, targets, split, scenarios_text, rows_text)
    for key in keys.values():
        ledger["reservations"][key].update(status="submitted", controller_call_id=call.object_id)
    ledger_path.write_text(json.dumps(ledger, indent=2))
    state = call.get()
    (EXECUTION / f"{input_id[:12]}-{stage}-controller.json").write_text(json.dumps(state, indent=2))
    for run, key in keys.items():
        done = run in state["completed"]
        ledger["reservations"][key]["status"] = "completed" if done else "failed_or_unknown"
    ledger_path.write_text(json.dumps(ledger, indent=2))
    if state["failed"]:
        raise RuntimeError(json.dumps(state["failed"]))
    print(
        json.dumps(
            {"stage": stage, "completed": sorted(state["completed"]), "input_id": input_id},
            indent=2,
        )
    )
