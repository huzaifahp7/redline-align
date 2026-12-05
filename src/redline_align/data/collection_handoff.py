"""Preserve bounded construction attrition in a separate, pre-label collection."""

import argparse
import hashlib
import json
import math
from collections import Counter
from datetime import UTC, datetime
from pathlib import Path

import yaml

from redline_align.artifacts import read_jsonl, write_json
from redline_align.config import load_study
from redline_align.schemas import Scenario


def sha256(path: Path) -> str:
    """Return the SHA-256 digest of a file."""

    return hashlib.sha256(path.read_bytes()).hexdigest()


def load_precollected_scenarios(
    root: Path, config: dict, study, slots: list[dict], *, refill: bool = False
):
    """Verify the exact accepted corpus, unchanged label rules, and cumulative cap."""
    descriptor = config["construction_refill" if refill else "precollected_scenarios"]
    names = {"origin_manifest", "origin_budget", "dispositions", "scenarios", "amendment"}
    if set(descriptor) != names:
        raise ValueError("Construction handoff must bind all original inputs and the amendment")
    paths = {}
    for name, item in descriptor.items():
        path = (root / item["path"]).resolve()
        if not path.is_relative_to(root.resolve()):
            raise ValueError("Imported input escapes the source snapshot")
        if sha256(path) != item["sha256"]:
            raise ValueError(f"Imported input changed: {name}")
        paths[name] = path
    original = json.loads(paths["origin_manifest"].read_text())
    if original.get("kind") != "study_collection":
        raise ValueError("Expected an original study-collection manifest")
    dispositions = json.loads(paths["dispositions"].read_text())
    if [d["slot"] for d in dispositions] != slots:
        raise ValueError("Every original construction slot must have a terminal disposition")
    cap = original["configuration"]["max_scenario_attempts_per_slot"]
    for item in dispositions:
        attempts = item["attempts"]
        if not 1 <= len(attempts) <= cap:
            raise ValueError("Construction attempt count is outside the original bounds")
        if any(a["disposition"] == "accepted" for a in attempts[:-1]):
            raise ValueError("Construction must retain the first accepted attempt")
        if item["scenario"] is None:
            if len(attempts) != cap or attempts[-1]["disposition"] == "accepted":
                raise ValueError("Missing scenarios must have exhausted the bounded attempts")
        elif attempts[-1] != {"scenario_id": item["scenario"]["id"], "disposition": "accepted"}:
            raise ValueError("Accepted scenario does not match its terminal attempt")
    scenarios = read_jsonl(paths["scenarios"], Scenario)
    accepted = [Scenario.model_validate(d["scenario"]) for d in dispositions if d["scenario"]]
    if scenarios != accepted:
        raise ValueError("Import must retain every accepted scenario unchanged, in slot order")
    if not 60 < len(scenarios) <= 200:
        raise ValueError("Accepted corpus must support the fixed validation and test sets")
    expected_study = original["study"]
    if expected_study["split_counts"] != {"train": 140, "validation": 30, "test": 30}:
        raise ValueError("Expected the original 200-context construction design")
    if not refill:
        expected_study["split_counts"]["train"] = len(scenarios) - 60
    if study.model_dump() != expected_study:
        raise ValueError("Handoff may change only training size; all other study rules stay fixed")
    omitted = {
        "collection_id",
        "budget_usd",
        "precollected_scenarios",
        "construction_refill",
        "http_attempts_per_request",
    }
    if {k: v for k, v in config.items() if k not in omitted} != {
        k: v for k, v in original["configuration"].items() if k not in omitted
    }:
        raise ValueError("Construction handoff cannot change candidate/scoring request settings")
    budget = json.loads(paths["origin_budget"].read_text())
    spent = budget["accounted_cost_usd"]
    if (
        not math.isfinite(spent)
        or spent < 0
        or (spent + config["budget_usd"] > original["configuration"]["budget_usd"] + 1e-9)
    ):
        raise ValueError("Combined construction and labeling allowances exceed the original cap")
    for relative, expected in original["inputs"].items():
        if refill and relative == "prompts/scenario_spec.jinja":
            continue
        if relative.startswith("prompts/") or relative in {
            original["configuration"].get("models_config", "configs/models.yaml"),
            "pyproject.toml",
            "uv.lock",
        }:
            if sha256(root / relative) != expected:
                raise ValueError(f"Original label dependency changed: {relative}")
    amendment = json.loads(paths["amendment"].read_text())
    decision = (
        "refill_exhausted_slots_once" if refill else "retain_all_accepted_keep_validation_test_30"
    )
    if amendment.get("decision") != decision or (
        amendment.get("accepted_count") != len(scenarios)
        or amendment.get("labels_observed") is not False
        or not amendment.get("recorded_at")
        or not amendment.get("rationale")
    ):
        raise ValueError("A complete pre-label shortfall amendment is required")
    if refill:
        if "construction_refill" in original["configuration"] or (
            amendment.get("additional_attempts_per_exhausted_slot") != cap
        ):
            raise ValueError("Only one separately declared bounded refill batch is supported")
        inherited = {d["slot"]["id"]: d for d in dispositions if d["scenario"] is not None}
        return inherited, list(paths.values())
    return scenarios, list(paths.values())


def prepare_handoff(
    origin: Path, destination: Path, runtime_root: Path, *, rationale: str, refill: bool = False
):
    """Copy verified construction inputs; never modify or regenerate original cases."""
    if (origin / "collection.lock").exists():
        raise ValueError("Finish the active construction invocation before preparing its handoff")
    if destination.exists():
        raise ValueError("Use a new handoff source directory")
    if any((origin / name).exists() for name in ("candidates.jsonl", "calibration.json")):
        raise ValueError("Shortfall disposition must precede candidate/label collection")
    for path in (origin / "tasks").glob("*.json"):
        rid = json.loads(path.read_text())["request_id"]
        if not rid.endswith(("/specification", "/audit")):
            raise ValueError("Construction already contains candidate or label requests")
    manifest = json.loads((origin / "manifest.json").read_text())
    for relative, expected in manifest["inputs"].items():
        path = (origin / "snapshot" / relative).resolve()
        if not path.is_relative_to((origin / "snapshot").resolve()) or sha256(path) != expected:
            raise ValueError(f"Original construction snapshot changed: {relative}")
    # Preserve original prompt/model/config inputs. Only the import path and exact-
    # equivalent duplicate-screen implementation are added to the collector runtime.
    for relative in manifest["inputs"]:
        target = destination / relative
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes((origin / "snapshot" / relative).read_bytes())
    for relative in (
        "src/redline_align/collection.py",
        "src/redline_align/data/splits.py",
        "src/redline_align/data/collection_handoff.py",
    ):
        (destination / relative).write_bytes((runtime_root / relative).read_bytes())
    if refill:
        for relative in ("prompts/scenario_spec.jinja", "src/redline_align/data/scenario_specs.py"):
            (destination / relative).write_bytes((runtime_root / relative).read_bytes())
    config = manifest["configuration"].copy()
    budget = json.loads((origin / "budget_summary.json").read_text())
    scenarios = read_jsonl(origin / "scenarios.jsonl", Scenario)
    dispositions = json.loads((origin / "scenario_dispositions.json").read_text())
    amendment = {
        "recorded_at": datetime.now(UTC).isoformat(),
        "decision": "refill_exhausted_slots_once"
        if refill
        else "retain_all_accepted_keep_validation_test_30",
        "rationale": rationale,
        "origin": str(origin.resolve()),
        "labels_observed": False,
        "accepted_count": len(scenarios),
        "split_counts": {
            "train": 140 if refill else len(scenarios) - 60,
            "validation": 30,
            "test": 30,
        },
        "accepted_by_family": dict(Counter(s.issue_family for s in scenarios)),
        "exhausted_slots": [d["slot"] for d in dispositions if d["scenario"] is None],
        "construction_accounted_usd": budget["accounted_cost_usd"],
        "duplicate_screen": (
            "unchanged 0.92 ordered SequenceMatcher ratio; exact upper-bound pruning"
        ),
    }
    if refill:
        amendment["additional_attempts_per_exhausted_slot"] = config[
            "max_scenario_attempts_per_slot"
        ]
        amendment["accepted_cases_revised"] = False
    import_dir = destination / "construction_import"
    sources = {
        "origin_manifest": origin / "manifest.json",
        "origin_budget": origin / "budget_summary.json",
        "dispositions": origin / "scenario_dispositions.json",
        "scenarios": origin / "scenarios.jsonl",
    }
    import_dir.mkdir()
    descriptor = {}
    for name, source in sources.items():
        target = import_dir / source.name
        target.write_bytes(source.read_bytes())
        descriptor[name] = {"path": str(target.relative_to(destination)), "sha256": sha256(target)}
    target = import_dir / "amendment.json"
    write_json(target, amendment)
    descriptor["amendment"] = {
        "path": str(target.relative_to(destination)),
        "sha256": sha256(target),
    }
    config["collection_id"] += "-refill" if refill else "-labels"
    config["budget_usd"] = (
        math.floor((config["budget_usd"] - budget["accounted_cost_usd"]) * 100) / 100
    )
    if config["budget_usd"] <= 0:
        raise ValueError("No construction allowance remains for labeling")
    config["construction_refill" if refill else "precollected_scenarios"] = descriptor
    (destination / manifest["config_path"]).write_text(yaml.safe_dump(config, sort_keys=False))
    study_config = manifest["study"].copy()
    study_config["split_counts"] = amendment["split_counts"]
    study_path = destination / "configs/study.yaml"
    study_path.write_text(yaml.safe_dump(study_config, sort_keys=False))
    from redline_align.collection import coverage_slots

    load_precollected_scenarios(
        destination, config, load_study(study_path), coverage_slots(), refill=refill
    )
    return amendment


def main():
    """Parse command-line arguments and run this module's entry point."""

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--origin", type=Path, required=True)
    parser.add_argument("--destination", type=Path, required=True)
    parser.add_argument("--runtime-root", type=Path, default=Path.cwd())
    parser.add_argument("--rationale", required=True)
    parser.add_argument("--refill", action="store_true")
    args = parser.parse_args()
    print(
        json.dumps(
            prepare_handoff(
                args.origin.resolve(),
                args.destination.resolve(),
                args.runtime_root.resolve(),
                rationale=args.rationale,
                refill=args.refill,
            ),
            indent=2,
        )
    )


if __name__ == "__main__":
    main()
