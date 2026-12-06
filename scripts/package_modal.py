"""Stage an explicit credential-free Modal input snapshot from a reviewed bundle."""

import argparse
import json
import shutil
from pathlib import Path

from redline_align.artifacts import write_json
from redline_align.training.bundle import load_bundle, sha256


def main():
    """Parse command-line arguments and run the selected task."""

    root = Path(__file__).resolve().parents[1]
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--bundle", type=Path, default=root / "runs/frozen-training-20261203")
    parser.add_argument("--output", type=Path, default=root / "dist/modal-input-20261203")
    parser.add_argument("--execution", type=Path, default=root / "runs/modal-execution-20261203")
    args = parser.parse_args()
    bundle = args.bundle.resolve()
    manifest = load_bundle(bundle)
    target = args.output.resolve()
    target.mkdir(parents=True, exist_ok=True)
    existing = target / "input_manifest.json"
    ledger = args.execution / "reservations.json"
    if existing.exists() and ledger.exists():
        prefix = sha256(existing) + "/"
        if any(key.startswith(prefix) for key in json.loads(ledger.read_text())["reservations"]):
            raise ValueError("This snapshot has been dispatched; preserve it without repackaging")
    files = []
    for directory, pattern in (("src", "*.py"), ("configs", "*.yaml"), ("prompts", "*.jinja")):
        files.extend((path, path.relative_to(root)) for path in (root / directory).rglob(pattern))
    files.append((root / "training/requirements.txt", Path("training/requirements.txt")))
    files.extend((path, Path("bundle") / path.name) for path in bundle.iterdir() if path.is_file())
    expected = {str(relative) for _, relative in files} | {"input_manifest.json"}
    if any(
        str(path.relative_to(target)) not in expected
        for path in target.rglob("*")
        if path.is_file()
    ):
        raise ValueError("Use a clean staging directory; never upload unexpected files")
    for source, relative in files:
        destination = target / relative
        destination.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(source, destination)
    record = {
        "kind": "credential_free_modal_study_input",
        "bundle_manifest_sha256": sha256(bundle / "manifest.json"),
        "files_sha256": {str(relative): sha256(target / relative) for _, relative in sorted(files)},
        "jobs": [job["run_id"] for job in manifest["jobs"]],
        "training_rows_per_job": [job["rows"] for job in manifest["jobs"]],
        "gpu": "L4",
        "dtype": "bfloat16",
        "modal_client": "1.7.0",
        "launcher_sha256": sha256(root / "scripts/modal_study.py"),
        "includes_credentials": False,
        "includes_private_review_mapping": False,
    }
    write_json(target / "input_manifest.json", record)
    print(
        json.dumps(
            {
                "staging": str(target),
                "input_manifest_sha256": sha256(target / "input_manifest.json"),
                "jobs": len(record["jobs"]),
            },
            indent=2,
        )
    )


if __name__ == "__main__":
    main()
