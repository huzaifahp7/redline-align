"""Offline collection diagnostics; never change the saved margin or issue API requests."""

import argparse
import json
from collections import Counter
from pathlib import Path

from redline_align.artifacts import read_jsonl, write_json
from redline_align.collection import calibration_ids
from redline_align.config import load_study
from redline_align.data.preferences import calibrate_margin
from redline_align.data.splits import validate_partitions
from redline_align.pilot_report import pilot_report
from redline_align.schemas import Assessment, Candidate, Scenario
from redline_align.training.bundle import sha256


def collection_report(source: Path) -> dict:
    """Reuse the tested transaction bootstrap for the preselected calibration set."""
    names = (
        "scenarios.jsonl",
        "candidates.jsonl",
        "assessments.jsonl",
        "splits.json",
        "calibration_ids.json",
        "calibration.json",
        "label_summary.json",
        "snapshot/configs/study.yaml",
    )
    inputs = {name: sha256(source / name) for name in names}
    study = load_study(source / "snapshot/configs/study.yaml")
    scenarios = read_jsonl(source / "scenarios.jsonl", Scenario)
    candidates = read_jsonl(source / "candidates.jsonl", Candidate)
    assessments = read_jsonl(source / "assessments.jsonl", Assessment)
    assignments = json.loads((source / "splits.json").read_text())
    selected = json.loads((source / "calibration_ids.json").read_text())
    saved = json.loads((source / "calibration.json").read_text())
    validate_partitions(scenarios, assignments)
    if len({c.id for c in candidates}) != len(candidates) or len(
        {a.id for a in assessments}
    ) != len(assessments):
        raise ValueError("Duplicate candidate/assessment IDs in collected data")
    if len(selected) != study.preferences.calibration_contexts or len(set(selected)) != len(
        selected
    ):
        raise ValueError("Calibration selection does not contain the declared distinct contexts")
    if any(assignments[sid] != "validation" for sid in selected):
        raise ValueError("Calibration may use only the predefined validation contexts")
    if selected != calibration_ids(scenarios, assignments, study):
        raise ValueError("Calibration selection differs from the predeclared sampling seed")
    if any(assignments[c.scenario_id] == "test" for c in candidates):
        raise ValueError("Test candidates cannot enter collection diagnostics")
    chosen = [c for c in candidates if c.scenario_id in selected]
    chosen_ids = {c.id for c in chosen}
    first = [a for a in assessments if a.candidate_id in chosen_ids and a.id.endswith("-pass-1")]
    repeat = [a for a in assessments if a.candidate_id in chosen_ids and a.id.endswith("-pass-2")]
    contexts = [s for s in scenarios if s.id in selected]
    complete = (
        len(chosen) == 4 * len(selected)
        and set(Counter(c.scenario_id for c in chosen).values()) == {4}
        and len(first) == len(repeat) == len(chosen)
        and {a.candidate_id for a in first} == {a.candidate_id for a in repeat} == chosen_ids
    )
    if complete:
        recomputed = calibrate_margin(contexts, chosen, first, repeat, study)
        if recomputed != saved:
            raise ValueError("Saved margin decision does not reproduce from the original labels")
    elif saved.get("reliability_met") or saved.get("interpretation") != "exploratory_only":
        raise ValueError("Incomplete calibration must retain exploratory status")
    # The shared diagnostic is a pure function; its original caller is the pilot runner.
    diagnostics = pilot_report(contexts, chosen, first, repeat, study)
    if not complete:
        # Do not present partial-grid repeatability as the declared calibration result.
        diagnostics["margin_diagnostics"] = []
        diagnostics["scoring_complete"] = False
    return {
        "kind": "main_pretraining_diagnostics",
        "policy_outcomes_observed": False,
        "source_sha256": inputs,
        "label_summary": json.loads((source / "label_summary.json").read_text()),
        "saved_calibration": saved,
        "calibration_grid_complete": complete,
        "calibration_diagnostics": diagnostics,
        "bootstrap_note": (
            "Whole calibration contexts are resampled, retaining both profiles and all pairs; "
            "resamples with zero retained pairs do not define an agreement ratio and are omitted. "
            "Intervals describe uncertainty; they do not change the saved point-estimate gate."
        ),
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--collection", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    report = collection_report(args.collection)
    if args.output.exists() and json.loads(args.output.read_text()) != report:
        raise ValueError("Use a new report path; preserve previous diagnostics")
    write_json(args.output, report)
    print(json.dumps({"report": str(args.output), "calibration": report["saved_calibration"]}))


if __name__ == "__main__":
    main()
