"""Stable serialization and provenance for reproducible, resumable stages."""

import hashlib
import json
import os
import platform
import subprocess
import tempfile
from collections.abc import Iterable
from datetime import UTC, datetime
from importlib.metadata import distributions
from pathlib import Path
from typing import Any

from pydantic import BaseModel


def canonical_json(value: Any) -> str:
    """Serialize records consistently for hashes and JSONL."""
    if isinstance(value, BaseModel):
        value = value.model_dump(mode="json")
    return json.dumps(
        value, sort_keys=True, separators=(",", ":"), ensure_ascii=False, allow_nan=False
    )


def digest(value: Any) -> str:
    """Return a full SHA-256 of canonical JSON."""
    return hashlib.sha256(canonical_json(value).encode()).hexdigest()


def atomic_write(path: Path, text: str) -> None:
    """Write a derived artifact atomically."""
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(
        mode="w", encoding="utf-8", dir=path.parent, delete=False
    ) as f:
        temp = Path(f.name)
        try:
            f.write(text)
            f.flush()
            os.fsync(f.fileno())
        except BaseException:
            temp.unlink(missing_ok=True)
            raise
    try:
        temp.replace(path)
    finally:
        temp.unlink(missing_ok=True)


def write_json(path: Path, value: Any) -> None:
    """Write a deterministic, human-readable JSON artifact."""
    atomic_write(path, json.dumps(value, indent=2, sort_keys=True, ensure_ascii=False) + "\n")


def write_jsonl(path: Path, rows: Iterable[BaseModel | dict]) -> None:
    """Write records one per line, preserving the caller's explicit ordering."""
    atomic_write(path, "".join(canonical_json(row) + "\n" for row in rows))


def read_jsonl[T: BaseModel](path: Path, schema: type[T]) -> list[T]:
    """Read validated records and identify the exact failing line on error."""
    rows = []
    for line_number, line in enumerate(path.read_text().splitlines(), start=1):
        if not line.strip():
            continue
        try:
            rows.append(schema.model_validate_json(line))
        except ValueError as exc:
            raise ValueError(f"Invalid {schema.__name__} in {path}:{line_number}") from exc
    ids = [row.id for row in rows if hasattr(row, "id")]
    if len(ids) != len(set(ids)):
        raise ValueError(f"Duplicate record IDs in {path}")
    return rows


def build_manifest(root: Path, inputs: list[Path], *, kind: str) -> dict:
    """Record file hashes and environment metadata, never environment variable values."""

    def git(*args: str) -> str | None:
        result = subprocess.run(
            ["git", *args], cwd=root, capture_output=True, text=True, check=False
        )
        return result.stdout.strip() if result.returncode == 0 else None

    return {
        "kind": kind,
        "created_at": datetime.now(UTC).isoformat(),
        "git_commit": git("rev-parse", "HEAD"),
        "git_dirty": bool(git("status", "--porcelain")),
        "python": platform.python_version(),
        "platform": platform.platform(),
        "inputs": {
            str(path.relative_to(root)): hashlib.sha256(path.read_bytes()).hexdigest()
            for path in sorted(inputs)
        },
        "packages": {dist.metadata["Name"]: dist.version for dist in distributions()},
    }


def freeze_inputs(
    root: Path,
    output: Path,
    inputs: list[Path],
    *,
    kind: str,
    metadata: dict,
    lock: Path,
) -> None:
    """Save run inputs once and reject changed inputs when resuming."""
    hashes = {str(path.relative_to(root)): digest(path.read_text()) for path in inputs}
    fingerprint = digest(hashes)
    path = output / "manifest.json"
    if path.exists():
        if json.loads(path.read_text())["input_fingerprint"] != fingerprint:
            raise ValueError("Run inputs changed; use the original snapshot")
        return
    if any(path.name != lock.name for path in output.iterdir()):
        raise ValueError("New run directory must be empty")
    manifest = build_manifest(root, inputs, kind=kind)
    manifest.update(metadata, input_fingerprint=fingerprint)
    write_json(path, manifest)
    for source in inputs:
        atomic_write(output / "snapshot" / source.relative_to(root), source.read_text())
