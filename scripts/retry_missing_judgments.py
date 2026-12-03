"""Run one additional attempt for the nine author-selected missing judgments."""

import argparse
import json
from pathlib import Path

from redline_align.artifacts import write_json
from redline_align.budget import BudgetExceeded, RequestBudget
from redline_align.evaluation.runner import JudgeResponse, canonicalize, judge_messages, load_inputs
from redline_align.providers import (
    OpenRouterClient,
    ProviderError,
    ProviderHTTPError,
    ProviderTransportError,
)
from redline_align.training.bundle import sha256


def retry_one(client, row, model, messages, parameters, left, right, destination):
    saved = destination / "tasks" / row["id"] / "result.json"
    if saved.exists():
        return json.loads(saved.read_text())
    record = {"judgment_id": row["id"], "additional_attempt": 1, "predeclared": False}
    try:
        response = client.complete_json(
            model=model,
            messages=messages,
            parameters=parameters,
            request_id=f"posthoc-nine-{row['id']}-attempt-1",
        )
        parsed = JudgeResponse.model_validate(response["content"])
    except (BudgetExceeded, ProviderHTTPError, ProviderTransportError) as exc:
        write_json(saved, record | {"status": "interrupted", "error_type": type(exc).__name__})
        raise
    except (ValueError, ProviderError) as exc:
        record.update(status="missing", error_type=type(exc).__name__)
    else:
        record.update(
            status="ok", judgment=canonicalize(row, model, parsed, left, right).model_dump()
        )
    write_json(saved, record)
    return record


def run(root, collection, design, generations, execution, destination, execute=False):
    selection = json.loads((destination / "selection.json").read_text())
    manifest = json.loads((execution / "input_manifest.json").read_text())
    if selection["primary_input_manifest_sha256"] != sha256(execution / "input_manifest.json"):
        raise ValueError("The original judging inputs changed")
    if (
        len(selection["original_result_sha256"]) != 9
        or selection["additional_attempts_per_judgment"] != 1
    ):
        raise ValueError("Keep the authorized nine-judgment, one-attempt scope")
    for name, expected in manifest["code_sha256"].items():
        if sha256(root / name) != expected:
            raise ValueError(f"Judging source changed: {name}")
    plan, outputs, scenarios, study, hashes = load_inputs(root, collection, design, generations)
    if hashes != manifest["outputs_sha256"]:
        raise ValueError("Policy outputs differ from the original judging inputs")
    rows = {r["id"]: r for r in plan["judgments"]}
    for task, expected in selection["original_result_sha256"].items():
        original = execution / "tasks" / task / "result.json"
        if (
            sha256(original) != expected
            or json.loads(original.read_text())["judgment"]["status"] != "missing"
        ):
            raise ValueError("Retry only the preserved missing judgments")
    snapshot = {
        "selection_sha256": sha256(destination / "selection.json"),
        "source_sha256": sha256(Path(__file__)),
        "primary_input_manifest_sha256": sha256(execution / "input_manifest.json"),
        "predeclared": False,
        "shared_budget_usd": 30,
    }
    snapshot_path = destination / "input_manifest.json"
    if snapshot_path.exists() and json.loads(snapshot_path.read_text()) != snapshot:
        raise ValueError("Supplemental retry inputs changed")
    write_json(snapshot_path, snapshot)
    if not execute:
        return {"status": "prepared", "additional_attempts": 9}
    config = manifest["execution"]
    budget = RequestBudget(
        execution / "budget.sqlite",
        limit_usd=config["budget_usd"],
        max_attempts=config["max_http_attempts"],
        prices=config["price_limits"],
    )
    # Both passes share the original spending ledger.
    with OpenRouterClient(
        cache_dir=destination / "cache",
        env_file=root / ".env",
        max_attempts=1,
        budget=budget,
        halt_on_transport_error=True,
    ) as client:
        for task in selection["original_result_sha256"]:
            row = rows[task]
            left, right = outputs[row["left_output_id"]], outputs[row["right_output_id"]]
            messages = judge_messages(
                root,
                scenarios[row["scenario_id"]],
                study.profiles[row["profile"]],
                left,
                right,
                swapped=row["swapped"],
            )
            result = retry_one(
                client,
                row,
                manifest["models"]["roles"][row["judge_role"]],
                messages,
                config["parameters"][row["judge_role"]],
                left,
                right,
                destination,
            )
            print(json.dumps({"judgment_id": task, "status": result["status"]}), flush=True)
    results = [json.loads(p.read_text()) for p in destination.glob("tasks/*/result.json")]
    summary = {
        "expected": 9,
        "recorded": len(results),
        "recovered": sum(r["status"] == "ok" for r in results),
        "predeclared": False,
        "shared_budget": budget.summary(),
    }
    write_json(destination / "execution_summary.json", summary)
    return summary


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=Path.cwd())
    for name in ("collection", "design", "generations", "execution", "destination"):
        parser.add_argument(f"--{name}", type=Path, required=True)
    parser.add_argument("--execute", action="store_true")
    print(json.dumps(run(**vars(parser.parse_args()))))
