"""Export completed pilot observations for offline analysis, excluding credentials/caches."""

import argparse
import hashlib
import json
import shutil
from pathlib import Path


def export_run(source: Path, destination: Path) -> None:
    """Preserve exact processed observations and their inference provenance."""
    if (source / "pilot.lock").exists():
        raise ValueError("Cannot release a run while it is being written")
    report = json.loads((source / "report.json").read_text())
    if "assessments" not in report["stages_run"] or not report["scoring_complete"]:
        raise ValueError("Eligible scoring must finish before a release snapshot is exported")
    names = [
        "scenarios.jsonl",
        "scenario_audits.jsonl",
        "candidates.jsonl",
        "assessments.jsonl",
        "report.json",
    ]
    manifest = json.loads((source / "manifest.json").read_text())
    metadata = {
        "kind": "processed_pilot_release",
        "pilot_id": report["plan"]["pilot_id"],
        "excluded_from_study": True,
        "source_execution_status": report["execution_status"],
        "inference_git_commit": manifest["git_commit"],
        "input_fingerprint": manifest["input_fingerprint"],
        "inference_inputs_sha256": manifest["inputs"],
        "configuration": manifest["configuration"],
        "study": manifest["study"],
        "models": manifest["models"],
        "files_sha256": {
            name: hashlib.sha256((source / name).read_bytes()).hexdigest() for name in names
        },
        "interpretation": (
            "All processed observations, including invalid candidates and flagged scenarios. "
            "Raw transport/cache files and credentials are excluded. API aliases are not "
            "claims of immutable serving weights. This release supports offline analysis."
        ),
    }
    destination.mkdir(parents=True, exist_ok=True)
    for name in names:
        target = destination / name
        if target.exists() and target.read_bytes() != (source / name).read_bytes():
            raise ValueError(
                "Existing release differs; create a new version rather than overwriting"
            )
        shutil.copyfile(source / name, target)
    serialized = json.dumps(metadata, indent=2, sort_keys=True) + "\n"
    provenance = destination / "provenance.json"
    if provenance.exists() and provenance.read_text() != serialized:
        raise ValueError("Existing release provenance differs")
    provenance.write_text(serialized)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--run", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    export_run(args.run, args.output)
    print(f"Released processed observations to {args.output}")


if __name__ == "__main__":
    main()
