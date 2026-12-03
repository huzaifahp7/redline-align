"""Verify and release processed diagnostic observations without credentials or caches."""

import argparse
import hashlib
import json
from pathlib import Path

from redline_align.artifacts import read_jsonl
from redline_align.config import load_study
from redline_align.evaluation.measurement import DirectRanking, measurement_report
from redline_align.schemas import Assessment

FILES = (
    "scenarios.jsonl",
    "scenario_specs.jsonl",
    "scenario_audits.jsonl",
    "scenario_screen.json",
    "candidates.jsonl",
    "candidate_freeze.json",
    "assessments.jsonl",
    "rankings.jsonl",
    "measurement_schedule.json",
    "report.json",
    "budget_summary.json",
    "review/packet.json",
    "review/packet.md",
    "review/mapping.private.json",
)


def export_run(source: Path, destination: Path):
    manifest = json.loads((source / "manifest.json").read_text())
    if manifest["kind"] != "measurement_diagnostic" or not manifest["excluded_from_study"]:
        raise ValueError("Expected an excluded measurement diagnostic")
    snapshot = source / "snapshot"
    for relative, expected in manifest["inputs"].items():
        path = (snapshot / relative).resolve()
        if not path.is_relative_to(snapshot.resolve()):
            raise ValueError("Snapshot path escapes its root")
        if hashlib.sha256(path.read_bytes()).hexdigest() != expected:
            raise ValueError(f"Snapshot hash mismatch: {relative}")
    report = json.loads((source / "report.json").read_text())
    reproduced = measurement_report(
        json.loads((source / "scenario_screen.json").read_text())["slots"],
        json.loads((source / "candidate_freeze.json").read_text())["pairs"],
        read_jsonl(source / "assessments.jsonl", Assessment),
        read_jsonl(source / "rankings.jsonl", DirectRanking),
        load_study(snapshot / "configs/study.yaml"),
    )
    if any(report.get(k) != v for k, v in reproduced.items()):
        raise ValueError("Report does not reproduce from saved observations")
    contents = {name: (source / name).read_bytes() for name in FILES}
    metadata = {
        "kind": "processed_measurement_release",
        "excluded_from_study": True,
        "source_commit": manifest["git_commit"],
        "source_dirty": manifest["git_dirty"],
        "source_manifest_sha256": hashlib.sha256(
            (source / "manifest.json").read_bytes()
        ).hexdigest(),
        "source_input_sha256": manifest["inputs"],
        "file_sha256": {name: hashlib.sha256(data).hexdigest() for name, data in contents.items()},
        "report_reproduced": True,
        "raw_request_archive": (
            "Retained locally in the source run. This release contains processed observations."
        ),
    }
    contents["provenance.json"] = (json.dumps(metadata, indent=2, sort_keys=True) + "\n").encode()
    for name, data in contents.items():
        target = destination / name
        if target.exists() and target.read_bytes() != data:
            raise ValueError("Existing release differs; preserve it and use a new version")
    for name, data in contents.items():
        target = destination / name
        if not target.exists():
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(data)
    return metadata


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--run", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    metadata = export_run(args.run, args.output)
    print(f"Verified and released {len(metadata['file_sha256'])} processed files.")


if __name__ == "__main__":
    main()
