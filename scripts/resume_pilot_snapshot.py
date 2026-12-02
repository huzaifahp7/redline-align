"""Resume/replay a pilot using its verified saved source instead of the working tree.

The working-tree .env supplies credentials only to this process. It is never
copied into the snapshot or command arguments. Extra flags go to the frozen CLI.
"""

import argparse
import hashlib
import json
import os
import sys
from pathlib import Path

from dotenv import load_dotenv


def main() -> None:
    """Verify every saved input before executing the original module in a fresh process."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--run", type=Path, required=True)
    parser.add_argument("--env-file", type=Path, default=Path(".env"))
    args, flags = parser.parse_known_args()
    run = args.run.resolve()
    snapshot = run / "snapshot"
    manifest = json.loads((run / "manifest.json").read_text())
    if manifest.get("kind") != "pilot":
        raise ValueError("Only pilot snapshots can be resumed by this script")
    for relative, expected in manifest["inputs"].items():
        path = (snapshot / relative).resolve()
        if not path.is_relative_to(snapshot.resolve()):
            raise ValueError("Snapshot path escapes its root")
        if hashlib.sha256(path.read_bytes()).hexdigest() != expected:
            raise ValueError(f"Snapshot input changed: {relative}")
    configs = [
        relative
        for relative in manifest["inputs"]
        if relative.startswith("configs/pilot") and relative.endswith(".yaml")
    ]
    if len(configs) != 1:
        raise ValueError("Pilot configuration is not uniquely identified by its manifest")
    if any(flag.split("=", 1)[0] in {"--root", "--output", "--config"} for flag in flags):
        raise ValueError("Frozen root, output, and configuration cannot be overridden")
    load_dotenv(args.env_file, override=False)
    env = dict(os.environ)
    env["PYTHONPATH"] = str(snapshot / "src")
    command = [
        sys.executable,
        "-m",
        "redline_align.cli",
        "--root",
        str(snapshot),
        "pilot",
        "--config",
        configs[0],
        "--output",
        str(run),
        *flags,
    ]
    os.execve(sys.executable, command, env)


if __name__ == "__main__":
    main()
