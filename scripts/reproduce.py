"""Recompute the paper's analyses from preserved observations without model calls."""

import argparse
import hashlib
import json
import runpy
import shutil
import zipfile
from pathlib import Path, PurePosixPath

from audit_policy_signal import audit
from judge_external import analyze
from profile_switch_audit import export as export_profile_switches
from verify_training import verify as verify_training

from redline_align.artifacts import read_jsonl, write_json
from redline_align.config import load_study
from redline_align.data.study_report import collection_report
from redline_align.data.study_review_report import summarize_human_reviews
from redline_align.evaluation.human import build_report as human_report
from redline_align.evaluation.measurement import DirectRanking, measurement_report
from redline_align.evaluation.report import build_report
from redline_align.schemas import Assessment


def unpack(archive_path, root):
    """Validate every member before extracting, preserving any existing records."""
    root = root.resolve()
    expected_archive = archive_path.with_suffix(".sha256").read_text().split()[0]
    if hashlib.sha256(archive_path.read_bytes()).hexdigest() != expected_archive:
        raise ValueError("Artifact archive checksum mismatch")
    with zipfile.ZipFile(archive_path) as archive:
        names = archive.namelist()
        hashes = json.loads(archive.read("MANIFEST.json"))["sha256"]
        if len(names) != len(set(names)) or set(names) != {*hashes, "MANIFEST.json"}:
            raise ValueError("Archive members differ from the manifest")
        for name, expected in hashes.items():
            target = (root / name).resolve()
            if (
                not target.is_relative_to(root)
                or name.startswith("/")
                or ".." in PurePosixPath(name).parts
                or "\\" in name
            ):
                raise ValueError("Artifact member escapes the destination")
            payload = archive.read(name)
            if hashlib.sha256(payload).hexdigest() != expected:
                raise ValueError(f"Artifact checksum mismatch: {name}")
            if target.exists() and target.read_bytes() != payload:
                raise ValueError(f"Existing artifact differs: {name}")
        for name in hashes:
            target = root / name
            if not target.exists():
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_bytes(archive.read(name))
    return len(hashes)


def compare(actual, expected, label):
    """Fail on any changed reported value while permitting extra diagnostic fields."""
    if isinstance(expected, dict):
        for key, value in expected.items():
            # Explanatory notes were edited after the numerical analysis was saved.
            if key in {"note", "unit_warning"}:
                continue
            if key not in actual:
                raise ValueError(f"Missing reproduced field: {label}.{key}")
            compare(actual[key], value, f"{label}.{key}")
    elif actual != expected:
        raise ValueError(f"Reproduced value differs: {label}")


def reproduce(root):
    """Rebuild numerical analyses and compare them with the manuscript inputs."""
    count = unpack(root / "data/study/artifacts.zip", root)
    saved = json.loads((root / "data/study/results.json").read_text())
    output = root / "runs/reproduced"
    output.mkdir(parents=True, exist_ok=True)
    collection = root / "runs/study-v4-recovery"
    bundle = root / "runs/frozen-training-20261203"
    design = collection / "evaluation-design/plan.private.json"
    execution = root / "runs/policy-evaluation-20261203"
    pretraining = collection_report(collection)
    for key in ("supervision_by_split", "pre_margin_directions_by_split"):
        compare(pretraining[key], saved["pretraining"][key], f"pretraining.{key}")
    write_json(output / "pretraining.json", pretraining)
    print("Verified calibration, pair reconstruction and pretraining signal", flush=True)
    for name, supplement in (("strict", None), ("completed", execution / "primary-four-recovery")):
        report = build_report(root, collection, design, bundle, execution, supplement)
        for key in ("comparisons", "audit", "validity_consistency"):
            compare(report[key], saved[f"{name}_evaluation"][key], f"{name}.{key}")
        write_json(output / f"{name}.json", report)
    print("Verified strict and recovered comparisons, intervals and judge audits", flush=True)
    followup = root / "runs/training-expansion-20261205"
    for name, supplement in (("strict", None), ("completed", followup / "format-recovery")):
        report = build_report(
            root, collection, design, followup / "bundle", followup / "evaluation", supplement
        )
        for key in ("comparisons", "audit", "validity_consistency"):
            compare(report[key], saved["followup"][name][key], f"followup.{name}.{key}")
        write_json(output / f"followup_{name}.json", report)
    audit(
        root,
        followup / "bundle",
        collection,
        design,
        followup / "outputs",
        output / "followup_signal.json",
    )
    followup_signal = json.loads((output / "followup_signal.json").read_text())
    for key in ("training", "output_overlap"):
        compare(followup_signal[key], saved["followup"]["signal"][key], f"followup.signal.{key}")
    print("Verified larger-data comparisons, judge audits and retained preferences", flush=True)
    audit(
        root,
        bundle,
        collection,
        design,
        root / "runs/policy-outputs-20261203",
        output / "signal.json",
    )
    signal = json.loads((output / "signal.json").read_text())
    for key in ("training", "output_overlap"):
        compare(signal[key], saved["signal"][key], f"signal.{key}")
    selection = (root / "runs/policy-profile-review-20261203/selection.json").read_bytes()
    (output / "profile_selection.json").write_bytes(selection)
    export_profile_switches(
        root,
        collection,
        design,
        root / "runs/policy-outputs-20261203",
        output / "profile_selection.json",
        output / "profile_switches",
    )
    freeze = root / "runs/study-frozen-20261203"
    training_reviews = summarize_human_reviews(
        json.loads((freeze / "audit-packet.json").read_text()),
        [json.loads((freeze / f"author-review-{i}.json").read_text()) for i in (1, 2)],
    )
    compare(
        training_reviews["agreement"],
        saved["human_training"]["agreement"],
        "human_training.agreement",
    )
    write_json(output / "human_training.json", training_reviews)
    human = human_report(root / "runs/policy-human-review-20261203")
    # Source paths differ when the package is extracted into another checkout.
    compare(
        human,
        {k: v for k, v in saved["human_test_review"].items() if k != "source_sha256"},
        "human_test_review",
    )
    write_json(output / "human_test.json", human)
    measurement = root / "runs/measurement-v1"
    measured = measurement_report(
        json.loads((measurement / "scenario_screen.json").read_text())["slots"],
        json.loads((measurement / "candidate_freeze.json").read_text())["pairs"],
        read_jsonl(measurement / "assessments.jsonl", Assessment),
        read_jsonl(measurement / "rankings.jsonl", DirectRanking),
        load_study(measurement / "snapshot/configs/study.yaml"),
    )
    original = json.loads((measurement / "report.json").read_text())
    compare(measured, {k: v for k, v in original.items() if k in measured}, "measurement.original")
    stable = [
        case
        for case in measured["cases"]
        if all(
            row["both_valid"] and set(row["directions"].values()) == {"A", "B"}
            for row in case["rating_passes"]
        )
        and case["rating_passes"][0]["directions"] == case["rating_passes"][1]["directions"]
    ]
    measured["stable_weighted_reversal_cases"] = len(stable)
    measured["stable_weighted_reversals_above_margin"] = {
        margin: sum(
            all(
                row["margins"][profile]["strictly_above"][margin]
                for row in case["rating_passes"]
                for profile in ("protect", "close")
            )
            for case in stable
        )
        for margin in ("0.05", "0.1", "0.2")
    }
    compare(
        measured,
        {k: v for k, v in saved["measurement"].items() if k in measured},
        "measurement.summary",
    )
    write_json(output / "measurement.json", measured)
    checks = [("external", "external-check-20261203", saved["external"])]
    extension = root / "data/study/external_expansion.json"
    if extension.exists():
        checks.append(
            ("external_expansion", "external-expansion-20261203", json.loads(extension.read_text()))
        )
    for name, directory, expected in checks:
        external = root / "runs" / directory
        # Analyze a copy because the external reporter writes beside its inputs.
        shutil.copytree(external / "judging", output / name, dirs_exist_ok=True)
        external_report = analyze(external, external / "outputs", output / name)
        compare(
            external_report,
            {k: v for k, v in expected.items() if k != "analysis_code_sha256"},
            name,
        )
    print(
        "Verified clause overlap, author audits, measurement diagnostic and RedlineBench check",
        flush=True,
    )
    heldout = root / "data/study/heldout_extension.json"
    if heldout.exists():
        directory = root / "runs/heldout-extension-20261206"
        reporter = runpy.run_path(str(directory / "evaluate.py"))
        reporter["summarize"]()
        report = json.loads((directory / "report.json").read_text())
        compare(report, json.loads(heldout.read_text()), "heldout_extension")
        write_json(output / "heldout_extension.json", report)
        print("Verified the fresh held-out comparison and evaluator checks", flush=True)
    receipt = {
        "status": "verified",
        "artifact_files": count,
        "model_calls": 0,
        "results_sha256": hashlib.sha256(
            (root / "data/study/results.json").read_bytes()
        ).hexdigest(),
    }
    write_json(output / "reproduction.json", receipt)
    return receipt


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=Path.cwd())
    parser.add_argument(
        "--weights", type=Path, help="Optional adapter ZIP for full weight verification"
    )
    args = parser.parse_args()
    root = args.root.resolve()
    print(json.dumps(reproduce(root), indent=2))
    if args.weights:
        unpack(args.weights.resolve(), root)
        print(
            json.dumps(
                verify_training(
                    root / "runs/frozen-training-20261203",
                    root / "runs/modal-training-20261203",
                    root / "data/study/training.json",
                ),
                indent=2,
            )
        )
