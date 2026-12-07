"""Package the submission and preserved observations from explicit file lists."""

import argparse
import hashlib
import json
import re
import zipfile
from pathlib import Path

EVIDENCE = (
    "runs/development-history",
    "runs/study-v4-recovery",
    "runs/study-frozen-20261203",
    "runs/frozen-training-20261203",
    "runs/policy-outputs-20261203",
    "runs/policy-generation-20261203",
    "runs/policy-evaluation-20261203",
    "runs/policy-human-review-20261203",
    "runs/policy-profile-review-20261203",
    "runs/external-check-20261203",
    "runs/external-expansion-20261203",
    "runs/redlinebench-source-20261203",
    "runs/measurement-v1",
    "dist/modal-input-20261203",
    "dist/modal-executed-source-20261203",
)
SOURCE_DIRS = (
    "src",
    "scripts",
    "tests",
    "configs",
    "prompts",
    "training",
    "data",
    "docs",
    "licenses",
)
SOURCE_FILES = (
    "README.md",
    "LICENSE",
    "Makefile",
    "pyproject.toml",
    "uv.lock",
    "requirements.txt",
    ".gitignore",
    ".env.example",
)
SKIP_PARTS = {"__pycache__", ".pytest_cache", ".ruff_cache", ".git", ".venv"}
SKIP_SUFFIXES = {".pyc", ".aux", ".bbl", ".blg", ".fdb_latexmk", ".fls", ".out", ".log", ".bin"}
SECRET = re.compile(rb"(?:sk-or-v1-[A-Za-z0-9]{20,}|Bearer\s+[A-Za-z0-9_-]{25,})")


def followup_evidence(root):
    """Keep final follow-up inputs, observations and training metadata."""
    base = root / "runs/training-expansion-20261205"
    paths = [
        base / "training-receipt.json",
        base / "evaluation/input_manifest.json",
        base / "evaluation/judgments.private.jsonl",
        base / "format-recovery/protocol.json",
        base / "format-recovery/selection.json",
    ]
    paths.extend((base / "bundle").glob("*.json*"))
    for folder in ("outputs", "training"):
        for name in ("manifest.json", "result.json"):
            paths.extend((base / folder).glob(f"*/{name}"))
    paths.extend((base / "evaluation/tasks").glob("*/result.json"))
    paths.extend((base / "format-recovery/tasks").glob("*/result.json"))
    design = json.loads(
        (root / "runs/study-v4-recovery/evaluation-design/plan.private.json").read_text()
    )
    paths.extend(
        base / "outputs" / row["run_id"] / f"{row['id']}.json" for row in design["outputs"]
    )
    selection = json.loads((base / "format-recovery/selection.json").read_text())
    for source in selection["sources"].values():
        paths.extend(base / "evaluation" / source[key] for key in ("path", "request_path"))
    return paths


def heldout_evidence(root):
    """Include final inputs, outputs and judgments for the fresh held-out test."""
    base = root / "runs/heldout-extension-20261206"
    if not (root / "data/study/heldout_extension.json").exists():
        return []
    names = (
        "protocol.json",
        "plan.json",
        "scenarios.jsonl",
        "selection.json",
        "construction_complete.json",
        "construction_budget.json",
        "judging_budget.json",
        "construction_catalog.json",
        "judging_catalog.json",
        "report.json",
        "controller.json",
        "gpu_reservation.json",
        "collect.py",
        "prepare.py",
        "modal_run.py",
        "evaluate.py",
        "download.py",
    )
    paths = [base / name for name in names]
    paths.extend((base / "outputs").glob("*.json"))
    paths.extend((base / "tasks").glob("*.json"))
    paths.extend((base / "judging/tasks").glob("*/*.json"))
    paths.extend((base / "generation").glob("*/*.json"))
    return paths


def files_under(root, folders):
    """Select ordinary files while excluding caches and local credentials."""
    selected = []
    for folder in folders:
        base = root / folder
        if not base.is_dir():
            raise FileNotFoundError(f"Required artifact directory is missing: {folder}")
        for path in base.rglob("*"):
            relative = path.relative_to(root)
            if path.is_symlink():
                raise ValueError(f"Symlinks are excluded: {relative}")
            if not path.is_file() or SKIP_PARTS.intersection(relative.parts):
                continue
            if path.suffix in SKIP_SUFFIXES or path.name == ".DS_Store":
                continue
            if path.name.startswith(".env") and path.name != ".env.example":
                raise ValueError(f"Credential file inside artifact folder: {relative}")
            selected.append(path)
    return selected


def write_archive(root, paths, destination):
    """Write a deterministic archive with a digest for every included file."""
    destination.parent.mkdir(parents=True, exist_ok=True)
    manifest = {}
    with zipfile.ZipFile(
        destination, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=6
    ) as archive:
        for path in sorted(set(paths)):
            relative = path.relative_to(root).as_posix()
            payload = path.read_bytes()
            if path.suffix != ".safetensors" and SECRET.search(payload):
                raise ValueError(f"Possible credential in {relative}; archive requires review")
            manifest[relative] = hashlib.sha256(payload).hexdigest()
            info = zipfile.ZipInfo(relative, date_time=(1980, 1, 1, 0, 0, 0))
            info.compress_type = zipfile.ZIP_DEFLATED
            info.external_attr = 0o100644 << 16
            archive.writestr(info, payload)
        archive.writestr(
            zipfile.ZipInfo("MANIFEST.json", date_time=(1980, 1, 1, 0, 0, 0)),
            json.dumps({"sha256": manifest}, indent=2, sort_keys=True) + "\n",
        )
    return {
        "file": destination.name,
        "files": len(manifest),
        "bytes": destination.stat().st_size,
        "sha256": hashlib.sha256(destination.read_bytes()).hexdigest(),
    }


def package(root, kind):
    """Build one local package without changing or publishing the source records."""
    if kind == "evidence":
        paths = files_under(root, EVIDENCE)
        paths += followup_evidence(root)
        paths += heldout_evidence(root)
        paths += [
            p
            for p in files_under(root, ("runs/modal-training-20261203",))
            if "adapter" not in p.parts and p.suffix != ".safetensors"
        ]
        destination = root / "data/study/artifacts.zip"
    elif kind == "weights":
        paths = files_under(root, ("runs/modal-training-20261203",))
        paths += [
            root / name
            for name in (
                "data/study/training.json",
                "licenses/QWEN-APACHE-2.0.txt",
                "licenses/NOTICE.md",
                "docs/data.md",
                "LICENSE",
            )
        ]
        destination = root / "dist/redline-align-adapters.zip"
    else:
        paths = files_under(root, SOURCE_DIRS) + [root / name for name in SOURCE_FILES]
        destination = root / "dist/redline-align-submission.zip"
    receipt = write_archive(root, paths, destination)
    destination.with_suffix(".sha256").write_text(f"{receipt['sha256']}  {destination.name}\n")
    return receipt


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("kind", choices=("evidence", "submission", "weights"))
    parser.add_argument("--root", type=Path, default=Path.cwd())
    args = parser.parse_args()
    print(json.dumps(package(args.root.resolve(), args.kind), indent=2))
