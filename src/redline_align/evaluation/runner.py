"""Execute the frozen blinded judgment grid with bounded, verdict-independent retries."""

import argparse
import json
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from threading import Event
from typing import Literal

from pydantic import StrictBool

from redline_align.artifacts import canonical_json, digest, read_jsonl, write_json, write_jsonl
from redline_align.budget import BudgetExceeded, RequestBudget
from redline_align.config import load_study, load_yaml
from redline_align.evaluation.judging import canonical_judgment
from redline_align.prompts import context_payload, render_prompt
from redline_align.providers import (
    OpenRouterClient,
    ProviderError,
    ProviderHTTPError,
    ProviderTransportError,
)
from redline_align.schemas import Judgment, PolicyOutput, Record, Scenario, Text
from redline_align.training.bundle import sha256


class JudgeResponse(Record):
    """Validate a blinded pairwise verdict and its constraint evidence."""

    a_valid: StrictBool
    b_valid: StrictBool
    winner: Literal["A", "B", "tie"]
    evidence: Text


def displayed(output: PolicyOutput) -> dict:
    """Expose revision content or parsing status without policy provenance."""

    if output.status == "ok":
        return output.revision.model_dump()
    return {"parse_status": output.status, "raw_text": output.raw_text}


def judge_messages(root, scenario, profile, left, right, *, swapped):
    """Render a blinded comparison with its brief and target priorities."""

    a, b = (right, left) if swapped else (left, right)
    prompt = render_prompt(
        root / "prompts",
        "compare.jinja",
        context=context_payload(scenario),
        profile_description=profile.description,
        weights=profile.weights,
        candidate_a=displayed(a),
        candidate_b=displayed(b),
    )
    return [
        {
            "role": "user",
            "content": prompt
            + "\n\nReturn exactly this JSON schema:\n"
            + canonical_json(JudgeResponse.model_json_schema()),
        }
    ]


def metadata(row, model):
    """Attach the fixed comparison identity to a stored judgment."""

    return {
        **{
            key: row[key]
            for key in (
                "id",
                "comparison_id",
                "transaction_id",
                "profile",
                "seed",
                "left_output_id",
                "right_output_id",
                "order",
            )
        },
        "judge": model,
    }


def canonicalize(row, model, response, left, right):
    """Map displayed A/B verdicts back to the fixed policy ordering."""

    if "transport_failure" in {left.status, right.status}:
        raise ValueError("A missing policy response requires a missing judgment")
    a, b = (right, left) if row["swapped"] else (left, right)
    # Require both a parsed response and the judge's validity check.
    return canonical_judgment(
        swapped=row["swapped"],
        a_valid=response.a_valid and a.status == "ok",
        b_valid=response.b_valid and b.status == "ok",
        winner=response.winner,
        evidence=response.evidence,
        **metadata(row, model),
    )


class JudgmentStore:
    """Persist judgment attempts and their canonical outcomes."""

    def __init__(self, output, client, models, config):
        self.output, self.client, self.models, self.config = output, client, models, config
        self.halted = Event()

    def run(self, row, messages, left, right):
        model = self.models["roles"][row["judge_role"]]
        parameters = self.config["parameters"][row["judge_role"]]
        identity = digest(
            {
                "row": row,
                "messages": messages,
                "parameters": parameters,
                "model": model,
                "left": left.model_dump(),
                "right": right.model_dump(),
            }
        )
        folder = self.output / "tasks" / row["id"]
        final = folder / "result.json"
        if final.exists():
            saved = json.loads(final.read_text())
            if saved["input_hash"] != identity:
                raise ValueError("Judgment inputs changed on resume")
            return Judgment.model_validate(saved["judgment"])
        if "transport_failure" in {left.status, right.status}:
            judgment = Judgment(
                **metadata(row, model),
                status="missing",
                winner=None,
                left_valid=None,
                right_valid=None,
                evidence="A policy response is missing after an infrastructure failure.",
            )
            write_json(final, {"input_hash": identity, "judgment": judgment.model_dump()})
            return judgment
        for attempt in range(1, 4):
            if self.halted.is_set():
                raise ProviderError("Judgment batch halted after an infrastructure interruption")
            path = folder / f"attempt-{attempt}.json"
            if path.exists():
                prior = json.loads(path.read_text())
                if prior["input_hash"] != identity:
                    raise ValueError("Judgment attempt inputs changed")
                if prior["status"] == "complete":
                    judgment = canonicalize(
                        row, model, JudgeResponse.model_validate(prior["raw_judgment"]), left, right
                    )
                    write_json(final, {"input_hash": identity, "judgment": judgment.model_dump()})
                    return judgment
                if prior["status"] != "schema_failure":
                    recovery_path = folder / "recovery.json"
                    recovery = (
                        json.loads(recovery_path.read_text()) if recovery_path.exists() else {}
                    )
                    inspected = (
                        prior["status"] == "infrastructure_interruption"
                        and recovery.get("kind") == "infrastructure_retry_disposition"
                        and recovery.get("preserve_unknown_cost") is True
                        and recovery.get("attempt_sha256", {}).get(path.name) == sha256(path)
                    )
                    if not inspected:
                        raise ProviderError(
                            "Inspect the preserved interrupted judgment before recovery"
                        )
                continue
            item = {"input_hash": identity, "attempt": attempt, "status": "started"}
            write_json(path, item)
            try:
                # Exactly one HTTP attempt here: the outer loop is the total three-attempt cap.
                response = self.client.complete_json(
                    model=model,
                    messages=messages,
                    request_id=f"judgment-{row['id']}-attempt-{attempt}",
                    parameters=parameters,
                )
                parsed = JudgeResponse.model_validate(response["content"])
            except (BudgetExceeded, ProviderHTTPError, ProviderTransportError) as exc:
                write_json(
                    path,
                    {
                        **item,
                        "status": "infrastructure_interruption",
                        "error_type": type(exc).__name__,
                    },
                )
                self.halted.set()
                raise
            except (ValueError, ProviderError) as exc:
                # Raw attempts remain in the provider cache. A valid verdict never retries.
                write_json(
                    path, {**item, "status": "schema_failure", "error_type": type(exc).__name__}
                )
                continue
            judgment = canonicalize(row, model, parsed, left, right)
            write_json(
                path,
                {
                    **item,
                    "status": "complete",
                    "raw_judgment": parsed.model_dump(),
                    "response": {k: v for k, v in response.items() if k != "content"},
                },
            )
            write_json(final, {"input_hash": identity, "judgment": judgment.model_dump()})
            return judgment
        judgment = Judgment(
            **metadata(row, model),
            status="missing",
            winner=None,
            left_valid=None,
            right_valid=None,
            evidence="Three response/schema attempts exhausted. Raw records are retained.",
        )
        write_json(final, {"input_hash": identity, "judgment": judgment.model_dump()})
        return judgment


def load_inputs(root, collection, design, generations):
    """Verify the evaluation design, generated responses and their identities."""

    plan = json.loads(design.read_text())
    if plan.get("kind") != "pre_generation_evaluation_design" or plan["policy_outcomes_observed"]:
        raise ValueError("Use the prospective evaluation plan")
    for name, expected in plan["protocol_sha256"].items():
        if sha256(root / name) != expected:
            raise ValueError(f"Evaluation protocol changed: {name}")
    for name, expected in plan["collection_sha256"].items():
        if sha256(collection / name) != expected:
            raise ValueError(f"Evaluation collection changed: {name}")
    outputs, hashes = {}, {}
    results = {}
    for row in plan["outputs"]:
        run = row["run_id"]
        if run not in results:
            results[run] = json.loads((generations / run / "result.json").read_text())
            if results[run]["status"] != "complete" or results[run]["outputs"] != 60:
                raise ValueError("Complete every fixed generation job before judging")
        path = generations / run / f"{row['id']}.json"
        hashes[str(path.relative_to(generations))] = sha256(path)
        if sha256(path) != results[run]["output_sha256"][row["id"]]:
            raise ValueError("Saved policy output hash mismatch")
        saved = json.loads(path.read_text())
        if saved["input_fingerprint"] != results[run]["input_fingerprint"]:
            raise ValueError("Output and generation job have different fingerprints")
        policy = PolicyOutput.model_validate(saved["output"])
        if any(
            getattr(policy, key) != row[key]
            for key in ("id", "scenario_id", "arm", "profile", "seed", "run_id")
        ):
            raise ValueError("Policy identity differs from the fixed inventory")
        outputs[policy.id] = policy
    if len(outputs) != 420 or len(plan["judgments"]) != 864:
        raise ValueError("Do not change the frozen evaluation grid")
    scenarios = {s.id: s for s in read_jsonl(collection / "scenarios.jsonl", Scenario)}
    study = load_study(collection / "snapshot/configs/study.yaml")
    return plan, outputs, scenarios, study, hashes


def run_evaluation(
    root,
    collection,
    design,
    generations,
    output,
    *,
    execute=False,
    budget_allocation="policy_evaluation",
):
    """Execute the bounded judging schedule while preserving completed requests."""

    plan, outputs, scenarios, study, hashes = load_inputs(root, collection, design, generations)
    config = load_yaml(root / "configs/judging_execution.yaml")
    models = load_yaml(root / "configs/models.yaml")
    evaluation = load_yaml(root / "configs/evaluation.yaml")
    if evaluation["max_judge_attempts"] != 3 or config["max_http_attempts"] != 864 * 3:
        raise ValueError("Preserve the three-attempt judgment bound")
    project_budget = load_yaml(root / "configs/execution_budget.yaml")
    if sum(project_budget["allocations_usd"].values()) > project_budget["total_limit_usd"]:
        raise ValueError("Project allocations exceed the authorized total")
    if config["budget_usd"] > project_budget["allocations_usd"].get(budget_allocation, 0):
        raise ValueError("Evaluation budget exceeds its project allocation")
    source_files = [
        "configs/judging_execution.yaml",
        "configs/models.yaml",
        "src/redline_align/evaluation/runner.py",
        "src/redline_align/evaluation/judging.py",
        "src/redline_align/providers.py",
        "src/redline_align/budget.py",
    ]
    snapshot = {
        "design_sha256": sha256(design),
        "outputs_sha256": hashes,
        "code_sha256": {name: sha256(root / name) for name in source_files},
        "execution": config,
        "models": models,
    }
    if budget_allocation != "policy_evaluation":
        snapshot["budget_allocation"] = budget_allocation
    path = output / "input_manifest.json"
    if path.exists() and json.loads(path.read_text()) != snapshot:
        raise ValueError("Evaluation inputs changed on resume")
    write_json(path, snapshot)
    budget = RequestBudget(
        output / "budget.sqlite",
        limit_usd=config["budget_usd"],
        max_attempts=config["max_http_attempts"],
        prices=config["price_limits"],
    )
    if not execute:
        return {"status": "prepared", "judgments": 864, "budget": budget.summary()}
    with OpenRouterClient(
        cache_dir=output / "cache",
        env_file=root / ".env",
        max_attempts=1,
        budget=budget,
        halt_on_transport_error=True,
    ) as client:
        catalog_path = output / "catalog.json"
        if not catalog_path.exists():
            catalog = {row["id"]: row for row in client.catalog()}
            selected = {}
            for role, params in config["parameters"].items():
                model = models["roles"][role]
                entry = catalog[model]
                if (set(params) | {"response_format"}) - set(entry["supported_parameters"]):
                    raise ValueError(f"Unsupported judge parameters: {role}")
                for key in ("prompt", "completion"):
                    if float(entry["pricing"][key]) * 1e6 > config["price_limits"][model][key]:
                        raise ValueError(f"Judge price exceeds the declared ceiling: {role}")
                selected[role] = entry
            write_json(catalog_path, selected)
        store = JudgmentStore(output, client, models, config)

        def one(row):
            left, right = outputs[row["left_output_id"]], outputs[row["right_output_id"]]
            messages = judge_messages(
                root,
                scenarios[row["scenario_id"]],
                study.profiles[row["profile"]],
                left,
                right,
                swapped=row["swapped"],
            )
            result = store.run(row, messages, left, right)
            print(json.dumps({"judgment_id": row["id"], "status": result.status}), flush=True)
            return result

        try:
            with ThreadPoolExecutor(max_workers=config["workers"]) as pool:
                list(pool.map(one, plan["judgments"]))
        finally:
            completed = [
                json.loads(p.read_text())["judgment"]
                for p in sorted((output / "tasks").glob("*/result.json"))
            ]
            write_jsonl(output / "judgments.private.jsonl", completed)
            write_json(
                output / "execution_summary.json",
                {
                    "expected": 864,
                    "recorded": len(completed),
                    "ok": sum(j["status"] == "ok" for j in completed),
                    "missing": 864 - sum(j["status"] == "ok" for j in completed),
                    "budget": budget.summary(),
                    "confirmatory": False,
                    "reliability_status": "exploratory_only",
                },
            )
    return json.loads((output / "execution_summary.json").read_text())


def main():
    """Parse command-line arguments and run this module's entry point."""

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=Path.cwd())
    for name in ("collection", "design", "generations", "output"):
        parser.add_argument(f"--{name}", type=Path, required=True)
    parser.add_argument("--execute", action="store_true")
    parser.add_argument("--budget-allocation", default="policy_evaluation")
    args = parser.parse_args()
    print(
        json.dumps(
            run_evaluation(
                args.root.resolve(),
                args.collection,
                args.design,
                args.generations,
                args.output,
                execute=args.execute,
                budget_allocation=args.budget_allocation,
            ),
            indent=2,
        )
    )


if __name__ == "__main__":
    main()
