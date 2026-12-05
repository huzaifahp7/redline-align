"""Generate the fixed test inventory once, preserving raw text and invalid outputs."""

import argparse
import hashlib
import json
import time
from pathlib import Path

from pydantic import ValidationError

from redline_align.artifacts import digest, read_jsonl, write_json
from redline_align.config import load_study, load_yaml
from redline_align.prompts import context_payload, render_prompt
from redline_align.schemas import PolicyOutput, Revision, Scenario
from redline_align.training.bundle import load_bundle, sha256


def generation_inventory(root: Path, collection: Path, design: Path) -> list[dict]:
    """Enumerate policy outputs required by the fixed evaluation design."""

    plan = json.loads(design.read_text())
    if plan.get("kind") != "pre_generation_evaluation_design" or plan["policy_outcomes_observed"]:
        raise ValueError("Use the prospective evaluation design")
    for name, expected in plan["protocol_sha256"].items():
        if sha256(root / name) != expected:
            raise ValueError(f"Evaluation protocol changed: {name}")
    for name, expected in plan["collection_sha256"].items():
        if sha256(collection / name) != expected:
            raise ValueError(f"Evaluation collection changed: {name}")
    scenarios = {s.id: s for s in read_jsonl(collection / "scenarios.jsonl", Scenario)}
    assignments = json.loads((collection / "splits.json").read_text())
    study = load_study(collection / "snapshot/configs/study.yaml")
    rows = []
    for output in plan["outputs"]:
        scenario = scenarios[output["scenario_id"]]
        if assignments[scenario.id] != "test" or output["prompt_profile"] != output["profile"]:
            raise ValueError("Generate only fixed test rows with the target profile for every arm")
        prompt = render_prompt(
            root / "prompts",
            "policy.jinja",
            context=context_payload(scenario),
            profile_description=study.profiles[output["profile"]].description,
        )
        rows.append({**output, "messages": [{"role": "user", "content": prompt}]})
    if len(rows) != 420 or len({row["id"] for row in rows}) != 420:
        raise ValueError("The declared evaluation inventory requires exactly 420 distinct outputs")
    return rows


def parse_output(row: dict, raw: str, *, finish_reason: str) -> PolicyOutput:
    """No code-fence stripping, substring extraction, repair or selective regeneration."""
    parsed = None
    if finish_reason == "eos":
        try:
            parsed = Revision.model_validate_json(raw)
        except ValidationError:
            pass
    return PolicyOutput(
        **{key: row[key] for key in ("id", "scenario_id", "profile", "arm", "seed", "run_id")},
        raw_text=raw,
        revision=parsed,
        status="ok" if parsed is not None else "malformed",
    )


def inventory_rows(record: dict, run_id: str) -> list[dict]:
    """Select and validate the output inventory for one policy run."""

    kind = record.get("kind")
    rows = record["outputs"]
    selected = [row for row in rows if row["run_id"] == run_id]
    if kind == "frozen_policy_generation_inventory":
        total, per_run = 420, 60
    elif kind in {"frozen_external_generation_inventory", "frozen_external_expansion_inventory"}:
        cases = ["RB01", "RB02", "RB03"]
        if kind == "frozen_external_expansion_inventory":
            cases = record["case_ids"]
            if not cases or len(set(cases)) != len(cases) or set(cases) & {"RB01", "RB02", "RB03"}:
                raise ValueError("Declare distinct additional external cases")
        total, per_run = len(cases) * 8, len(cases) * 2
        runs = {f"{arm}-seed-{seed}" for arm in ("conditional", "pooled") for seed in (17, 29)}
        expected = {
            (case, profile, run)
            for case in cases
            for profile in ("protect", "close")
            for run in runs
        }
        actual = {(r["scenario_id"], r["profile"], r["run_id"]) for r in rows}
        if actual != expected:
            raise ValueError(
                "External generation must preserve the declared cases and matched runs"
            )
        for row in rows:
            arm, seed = row["run_id"].split("-seed-")
            if row.get("arm", arm) != arm or row.get("seed", int(seed)) != int(seed):
                raise ValueError("External run identity disagrees with its arm or seed")
    else:
        raise ValueError("Use a declared frozen generation inventory")
    if len(rows) != total or len({r["id"] for r in rows}) != total or len(selected) != per_run:
        raise ValueError("Generation inventory differs from its declared grid")
    return selected


def generate_job(
    root: Path,
    bundle: Path,
    inventory: Path,
    run_id: str,
    output: Path,
    *,
    training_output: Path | None = None,
) -> dict:
    """Generate the fixed test responses for a base or adapter policy."""

    import torch
    from transformers import set_seed

    from redline_align.training.runtime import check_environment, file_hashes, load_base

    manifest = load_bundle(bundle)
    settings = json.loads((bundle / "training.json").read_text())
    if settings["quantization"]["compute_dtype"] != "bfloat16":
        raise ValueError("This generation snapshot requires the frozen shared BF16 setting")
    evaluation = load_yaml(root / "configs/evaluation.yaml")
    if evaluation["decoding"] != {"do_sample": False, "max_new_tokens": 768}:
        raise ValueError("Do not change decoding after freezing the evaluation design")
    inventory_record = json.loads(inventory.read_text())
    rows = inventory_rows(inventory_record, run_id)
    for name, expected in inventory_record["protocol_sha256"].items():
        if sha256(root / name) != expected:
            raise ValueError(f"Generation protocol changed: {name}")
    declared = {job["run_id"]: job for job in manifest["jobs"]}
    if run_id != "base" and run_id not in declared:
        raise ValueError("Unknown policy run")
    adapter = None
    training_result = None
    if run_id != "base":
        if training_output is None:
            raise ValueError("A completed frozen training run is required")
        training_result = json.loads((training_output / "result.json").read_text())
        training_manifest = json.loads((training_output / "manifest.json").read_text())
        adapter = training_output / "adapter"
        if (
            training_result.get("status") != "complete"
            or training_result["run_id"] != run_id
            or training_manifest["bundle_manifest"] != manifest
            or training_result["artifact_sha256"] != file_hashes(adapter)
        ):
            raise ValueError("Training artifacts do not match the declared final checkpoint")
    elif training_output is not None:
        raise ValueError("The unchanged base policy cannot load an adapter")
    environment = check_environment(cuda=True)
    fingerprint = digest(
        {
            "inventory": sha256(inventory),
            "bundle": sha256(bundle / "manifest.json"),
            "run_id": run_id,
            "training_result": training_result,
            "generation_source": sha256(Path(__file__)),
            "environment": environment,
            "decoding": evaluation["decoding"],
            "total_context_budget": 3072,
        }
    )
    output.mkdir(parents=True, exist_ok=True)
    run_manifest = output / "manifest.json"
    if run_manifest.exists():
        if json.loads(run_manifest.read_text())["input_fingerprint"] != fingerprint:
            raise ValueError("Generation inputs changed; preserve this run")
    else:
        if any(output.iterdir()):
            raise ValueError("New generation requires an empty output directory")
        write_json(
            run_manifest,
            {
                "input_fingerprint": fingerprint,
                "run_id": run_id,
                "environment": environment,
                "rows": len(rows),
                "decoding": evaluation["decoding"],
                "context_budget": 3072,
                "repair": False,
            },
        )
    set_seed(0 if run_id == "base" else declared[run_id]["seed"])
    model, tokenizer = load_base(settings)
    if (
        hashlib.sha256(tokenizer.backend_tokenizer.to_str().encode()).hexdigest()
        != manifest["tokenizer_sha256"]
    ):
        raise ValueError("Generation tokenizer differs from the frozen bundle")
    if (
        hashlib.sha256(tokenizer.chat_template.encode()).hexdigest()
        != manifest["chat_template_sha256"]
    ):
        raise ValueError("Generation chat template differs from the frozen bundle")
    if adapter is not None:
        from peft import PeftModel

        model = PeftModel.from_pretrained(model, adapter, is_trainable=False)
    model.eval()
    model.config.use_cache = True
    eos = model.generation_config.eos_token_id or tokenizer.eos_token_id
    eos_ids = set(eos if isinstance(eos, list) else [eos])
    for row in sorted(rows, key=lambda value: value["id"]):
        path = output / f"{row['id']}.json"
        if path.exists():
            saved = json.loads(path.read_text())
            if saved["input_fingerprint"] != fingerprint or saved["output"]["id"] != row["id"]:
                raise ValueError("An existing policy output has different inputs")
            PolicyOutput.model_validate(saved["output"])
            continue
        attempts = sorted(output.glob(f"{row['id']}.attempt-*.json"))
        if len(attempts) >= 3:
            raise ValueError("Infrastructure-attempt limit exhausted; preserve as missing")
        prompt = tokenizer.apply_chat_template(
            row["messages"], tokenize=False, add_generation_prompt=True
        )
        inputs = tokenizer(prompt, return_tensors="pt", add_special_tokens=False).to(model.device)
        prompt_tokens = inputs.input_ids.shape[-1]
        if prompt_tokens + 768 > 3072:
            raise ValueError(
                "Full test prompt plus output allowance exceeds the frozen context budget"
            )
        started = time.monotonic()
        attempt_path = output / f"{row['id']}.attempt-{len(attempts) + 1}.json"
        attempt = {
            "input_fingerprint": fingerprint,
            "output_id": row["id"],
            "attempt": len(attempts) + 1,
            "status": "started",
        }
        write_json(attempt_path, attempt)
        # Hardware/runtime failures abort without generating a replacement content sample.
        try:
            with torch.inference_mode(), torch.autocast("cuda", dtype=torch.bfloat16):
                generated = model.generate(
                    **inputs,
                    do_sample=False,
                    max_new_tokens=768,
                    use_cache=True,
                    temperature=None,
                    top_p=None,
                    top_k=None,
                    pad_token_id=tokenizer.pad_token_id,
                )
        except Exception as exc:
            write_json(
                attempt_path,
                {
                    **attempt,
                    "status": "infrastructure_failure",
                    "error_type": type(exc).__name__,
                    "error": str(exc),
                },
            )
            raise
        completion = generated[0, prompt_tokens:].tolist()
        finish_reason = "eos" if completion and completion[-1] in eos_ids else "length"
        raw = tokenizer.decode(completion, skip_special_tokens=True)
        result = parse_output(row, raw, finish_reason=finish_reason)
        record = {
            "input_fingerprint": fingerprint,
            "output": result.model_dump(),
            "generation": {
                "finish_reason": finish_reason,
                "prompt_tokens": prompt_tokens,
                "completion_tokens": len(completion),
                "completion_token_ids": completion,
                "decoded_with_special_tokens": tokenizer.decode(
                    completion, skip_special_tokens=False
                ),
                "elapsed_seconds": time.monotonic() - started,
            },
        }
        temporary = path.with_suffix(".tmp")
        write_json(temporary, record)
        temporary.replace(path)
        write_json(
            attempt_path, {**attempt, "status": "response_preserved", "output_sha256": sha256(path)}
        )
        print(json.dumps({"id": row["id"], "run_id": run_id, "status": result.status}), flush=True)
    result = {
        "run_id": run_id,
        "status": "complete",
        "outputs": len(rows),
        "input_fingerprint": fingerprint,
        "output_sha256": {row["id"]: sha256(output / f"{row['id']}.json") for row in rows},
        "peak_cuda_memory_bytes": torch.cuda.max_memory_allocated(),
    }
    write_json(output / "result.json", result)
    return result


def main():
    """Parse command-line arguments and run this module's entry point."""

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=Path.cwd())
    parser.add_argument("--bundle", type=Path, required=True)
    parser.add_argument("--inventory", type=Path, required=True)
    parser.add_argument("--run-id", required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--training-output", type=Path)
    args = parser.parse_args()
    print(
        generate_job(
            args.root,
            args.bundle,
            args.inventory,
            args.run_id,
            args.output,
            training_output=args.training_output,
        )
    )


if __name__ == "__main__":
    main()
