"""Resume the measurement diagnostic from its verified source snapshot."""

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
    parser.add_argument("--workers", type=int, default=3)
    args = parser.parse_args()
    run = args.run.resolve()
    snapshot = run / "snapshot"
    manifest = json.loads((run / "manifest.json").read_text())
    if manifest["kind"] != "measurement_diagnostic" or not manifest["excluded_from_study"]:
        raise ValueError("Expected an excluded development diagnostic")
    for relative, expected in manifest["inputs"].items():
        path = (snapshot / relative).resolve()
        if not path.is_relative_to(snapshot.resolve()):
            raise ValueError("Snapshot path escapes its root")
        if hashlib.sha256(path.read_bytes()).hexdigest() != expected:
            raise ValueError(f"Snapshot input changed: {relative}")
    load_dotenv(args.env_file, override=False)
    environment = {**os.environ, "PYTHONPATH": str(snapshot / "src")}
    command = [
        sys.executable,
        "-m",
        "redline_align.measurement",
        "--root",
        str(snapshot),
        "--output",
        str(run),
        "--config",
        manifest["config_path"],
        "--workers",
        str(args.workers),
    ]
    os.execve(sys.executable, command, environment)


if __name__ == "__main__":
    main()
