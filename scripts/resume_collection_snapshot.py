"""Execute main collection from verified original inputs while development continues."""

import argparse
import hashlib
import json
import os
import sys
from pathlib import Path

from dotenv import load_dotenv


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--run", type=Path, required=True)
    parser.add_argument("--env-file", type=Path, default=Path(".env"))
    args, flags = parser.parse_known_args()
    run = args.run.resolve()
    if (run / "retired.json").exists():
        raise ValueError(
            "This collection was retired; preserve it and use the documented successor"
        )
    snapshot = run / "snapshot"
    manifest = json.loads((run / "manifest.json").read_text())
    if manifest.get("kind") != "study_collection":
        raise ValueError("Expected a study-collection snapshot")
    if (
        manifest.get("recovery")
        and hashlib.sha256((run / "recovery.json").read_bytes()).hexdigest()
        != manifest["recovery"]["record_sha256"]
    ):
        raise ValueError("Recovery provenance changed")
    for relative, expected in manifest["inputs"].items():
        path = (snapshot / relative).resolve()
        if not path.is_relative_to(snapshot.resolve()):
            raise ValueError("Snapshot path escapes its root")
        if hashlib.sha256(path.read_bytes()).hexdigest() != expected:
            raise ValueError(f"Snapshot input changed: {relative}")
    if any(flag.split("=", 1)[0] in {"--root", "--output", "--config"} for flag in flags):
        raise ValueError("Frozen root, output, and configuration cannot be overridden")
    load_dotenv(args.env_file, override=False)
    environment = {**os.environ, "PYTHONPATH": str(snapshot / "src")}
    command = [
        sys.executable,
        "-m",
        "redline_align.collection",
        "--root",
        str(snapshot),
        "--output",
        str(run),
        "--config",
        manifest["config_path"],
        *flags,
    ]
    os.execve(sys.executable, command, environment)


if __name__ == "__main__":
    main()
