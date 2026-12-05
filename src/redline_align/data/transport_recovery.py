"""Preserve received outputs and prepare one bounded, separately budgeted recovery."""

import argparse
import json
import shutil
from datetime import UTC, datetime
from pathlib import Path

import yaml

from redline_align.artifacts import write_json
from redline_align.collection import run_collection
from redline_align.config import load_yaml
from redline_align.training.bundle import sha256


def transport_only_caches(parent: Path) -> dict[str, dict]:
    """Locate request caches containing only unresolved transport failures."""

    recoverable = {}
    for directory in sorted((parent / "api_cache").iterdir()):
        request = directory / "request.json"
        if not directory.is_dir() or not request.exists() or (directory / "response.json").exists():
            continue
        attempts = [json.loads(p.read_text()) for p in sorted(directory.glob("attempt-*.json"))]
        if not attempts:
            continue  # No dispatch occurred; ordinary first attempts remain eligible.
        rid = json.loads(request.read_text())["request_id"]
        if (
            not rid.endswith("/pass-1")
            or not 1 <= len(attempts) <= 3
            or any(a["status"] != "transport_failure" or "response" in a for a in attempts)
        ):
            raise ValueError("Recovery is restricted to unreturned first-pass transport failures")
        recoverable[rid] = {
            "cache_directory": directory.name,
            "prior_attempts": len(attempts),
            "original_files_sha256": {
                p.name: sha256(p) for p in directory.iterdir() if p.is_file()
            },
        }
    return recoverable


def prepare_recovery(parent: Path, source: Path, output: Path, root: Path) -> dict:
    """No API calls; parent ledger/cache/labels stay unchanged and unknown charges stay reserved."""
    if (parent / "collection.lock").exists() or (parent / "label_summary.json").exists():
        raise ValueError("Recover only a stopped, incomplete collection")
    if source.exists() or output.exists():
        raise ValueError("Use new recovery source and run directories")
    manifest = json.loads((parent / "manifest.json").read_text())
    if manifest.get("recovery"):
        raise ValueError("This helper permits only one additional recovery batch")
    for relative, expected in manifest["inputs"].items():
        path = (parent / "snapshot" / relative).resolve()
        if not path.is_relative_to((parent / "snapshot").resolve()) or sha256(path) != expected:
            raise ValueError(f"Original snapshot changed: {relative}")
    recovered = transport_only_caches(parent)
    if not recovered:
        raise ValueError("No unreturned transport failures to recover")
    selected = set(json.loads((parent / "calibration_ids.json").read_text()))
    if any(rid.split("/pass-")[0].rsplit("-c", 1)[0] in selected for rid in recovered):
        raise ValueError("This recovery preserves the completed original calibration")
    allocation = load_yaml(root / "configs/execution_budget.yaml")
    if sum(allocation["allocations_usd"].values()) > allocation["total_limit_usd"] or (
        allocation["total_limit_usd"] != 100 or allocation["allocations_usd"]["study_data"] < 33
    ):
        raise ValueError("Record the USD 8 reallocation inside the authorized USD 100 total")
    construction = manifest["configuration"]["construction_refill"]["origin_budget"]["path"]
    prior_budgets = [
        parent / "snapshot" / construction,
        *(root / f"runs/study-v{i}/budget_summary.json" for i in (1, 2, 3)),
    ]
    prior_cost = sum(json.loads(p.read_text())["accounted_cost_usd"] for p in prior_budgets)
    ceiling = prior_cost + manifest["configuration"]["budget_usd"] + 8
    if ceiling > allocation["allocations_usd"]["study_data"]:
        raise ValueError("Historical reservations plus both execution caps exceed the allocation")
    for relative in manifest["inputs"]:
        target = source / relative
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes((parent / "snapshot" / relative).read_bytes())
    for relative in (
        "src/redline_align/providers.py",
        "src/redline_align/collection.py",
        "src/redline_align/data/collection_handoff.py",
    ):
        (source / relative).write_bytes((root / relative).read_bytes())
    config_path = source / manifest["config_path"]
    config = load_yaml(config_path)
    config["budget_usd"] = 8.0
    config["http_attempts_per_request"] = 1
    config_path.write_text(yaml.safe_dump(config, sort_keys=False))
    run_collection(source, output, config_path, initialize_only=True)
    omitted_caches = {x["cache_directory"] for x in recovered.values()}
    for directory in (parent / "api_cache").iterdir():
        if directory.is_dir() and directory.name not in omitted_caches:
            shutil.copytree(directory, output / "api_cache" / directory.name)
    retained = 0
    for path in (parent / "tasks").glob("*.json"):
        task = json.loads(path.read_text())
        if task["request_id"] in recovered:
            if task["status"] != "failed" or task.get("error_type") != "ProviderError":
                raise ValueError("Never discard a received task outcome for recovery")
            continue
        target = output / "tasks" / path.name
        target.parent.mkdir(exist_ok=True)
        shutil.copyfile(path, target)
        retained += 1
    shutil.copytree(parent / "scenario_slots", output / "scenario_slots")
    for name in (
        "catalog.json",
        "scenarios.jsonl",
        "scenario_dispositions.json",
        "splits.json",
        "scenario_screen.json",
        "candidates.jsonl",
        "calibration_ids.json",
        "calibration.json",
    ):
        shutil.copyfile(parent / name, output / name)
    for name in ("invalid_assessments", "evaluation-design"):
        if (parent / name).exists():
            shutil.copytree(parent / name, output / name)
    record = {
        "kind": "transport_only_collection_recovery",
        "recorded_at": datetime.now(UTC).isoformat(),
        "parent": str(parent),
        "parent_manifest_sha256": sha256(parent / "manifest.json"),
        "parent_budget": json.loads((parent / "budget_summary.json").read_text()),
        "parent_budget_sha256": sha256(parent / "budget_summary.json"),
        "allocation_sha256": sha256(root / "configs/execution_budget.yaml"),
        "new_allowance_usd": 8,
        "cumulative_data_dispatch_ceiling_usd": ceiling,
        "prior_budget_sha256": {str(p.relative_to(root)): sha256(p) for p in prior_budgets},
        "max_new_http_attempts_per_request": 1,
        "stop_batch_on_transport_error": True,
        "original_unknown_reservations_released": False,
        "completed_calibration_reused": True,
        "retained_task_files": retained,
        "requeued": recovered,
        "model_parameters_prompts_seeds_request_ids_changed": False,
        "received_schema_failures_retried": False,
        "user_explanation": "User reported closing the laptop and explicitly requested resumption.",
    }
    write_json(output / "recovery.json", record)
    new_manifest = json.loads((output / "manifest.json").read_text())
    new_manifest["recovery"] = {
        "parent": str(parent),
        "record_sha256": sha256(output / "recovery.json"),
    }
    write_json(output / "manifest.json", new_manifest)
    write_json(
        parent / "retired.json",
        {
            "kind": "superseded_execution",
            "successor": str(output),
            "data_excluded": False,
            "reason": (
                "Preserve all received results and reservations; resume only the bounded recovery."
            ),
        },
    )
    return record


def main():
    """Parse command-line arguments and run this module's entry point."""

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=Path.cwd())
    parser.add_argument("--parent", type=Path, required=True)
    parser.add_argument("--source", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    result = prepare_recovery(
        args.parent.resolve(), args.source.resolve(), args.output.resolve(), args.root.resolve()
    )
    print(
        json.dumps(
            {
                "requeued_requests": len(result["requeued"]),
                "retained_tasks": result["retained_task_files"],
                "new_allowance_usd": result["new_allowance_usd"],
            }
        )
    )


if __name__ == "__main__":
    main()
