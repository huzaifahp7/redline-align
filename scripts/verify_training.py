"""Verify the matched datasets and downloaded training artifacts offline."""

import argparse
import hashlib
import json
import zipfile
from pathlib import Path

from redline_align.training.bundle import load_bundle, sha256
from redline_align.training.runtime import file_hashes


def archived_adapter_hashes(archive_path: Path, run_id: str) -> dict:
    """Verify adapter bytes directly in the archive to avoid duplicate model copies."""
    prefix = f"{run_id}/adapter/"
    with zipfile.ZipFile(archive_path) as archive:
        names = archive.namelist()
        if len(names) != len(set(names)):
            raise ValueError("Adapter archive contains duplicate entries")
        hashes = {}
        for name in names:
            if name.startswith(prefix) and not name.endswith("/"):
                with archive.open(name) as handle:
                    hashes[name.removeprefix(prefix)] = hashlib.file_digest(
                        handle, "sha256"
                    ).hexdigest()
        return hashes


def verify(
    bundle_path: Path, artifacts: Path, receipt_path: Path, adapter_archive: Path | None = None
) -> dict:
    """Verify matched pair identities and every saved adapter file."""

    bundle = load_bundle(bundle_path)
    receipt = json.loads(receipt_path.read_text())
    recorded = {row["run_id"]: row for row in receipt["jobs"]}
    expected = {job["run_id"] for job in bundle["jobs"]}
    if set(recorded) != expected or len(recorded) != len(receipt["jobs"]):
        raise ValueError("Training receipt and bundle list different jobs")
    pair_ids = None
    for job in bundle["jobs"]:
        run_id = job["run_id"]
        rows = [
            json.loads(line) for line in (bundle_path / job["data_file"]).read_text().splitlines()
        ]
        ids = sorted(row["pair_id"] for row in rows)
        if len(rows) != job["rows"] or len(set(ids)) != len(ids):
            raise ValueError(f"Invalid training rows: {run_id}")
        if pair_ids is not None and ids != pair_ids:
            raise ValueError("The training arms contain different pairs")
        pair_ids = ids
        folder = artifacts / run_id
        for name in ("result", "manifest"):
            if sha256(folder / f"{name}.json") != recorded[run_id][f"{name}_sha256"]:
                raise ValueError(f"Changed {name}: {run_id}")
        manifest = json.loads((folder / "manifest.json").read_text())
        result = json.loads((folder / "result.json").read_text())
        if manifest["bundle_manifest"] != bundle or result["run_id"] != run_id:
            raise ValueError(f"Training inputs differ from the bundle: {run_id}")
        if result["status"] != "complete" or result["global_step"] != recorded[run_id]["steps"]:
            raise ValueError(f"Incomplete training result: {run_id}")
        # Compare every saved adapter file with both recorded hash lists.
        actual = (
            archived_adapter_hashes(adapter_archive, run_id)
            if adapter_archive is not None
            else file_hashes(folder / "adapter")
        )
        if actual != result["artifact_sha256"] or actual != recorded[run_id]["artifact_sha256"]:
            raise ValueError(f"Changed adapter files: {run_id}")
    return {"status": "verified", "jobs": len(expected), "pairs_per_job": len(pair_ids or [])}


def main():
    """Parse command-line arguments and run the selected task."""

    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("bundle", "artifacts", "receipt"):
        parser.add_argument(f"--{name}", type=Path, required=True)
    parser.add_argument("--adapter-archive", type=Path)
    args = parser.parse_args()
    print(
        json.dumps(
            verify(args.bundle, args.artifacts, args.receipt, args.adapter_archive), indent=2
        )
    )


if __name__ == "__main__":
    main()
