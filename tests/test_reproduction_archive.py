"""Protect preserved records when a reviewer extracts the evidence package."""

import hashlib
import importlib.util
import json
import sys
import zipfile
from pathlib import Path

import pytest

SCRIPTS = Path(__file__).resolve().parents[1] / "scripts"
sys.path.insert(0, str(SCRIPTS))
spec = importlib.util.spec_from_file_location("reproduce_submission", SCRIPTS / "reproduce.py")
reproduction = importlib.util.module_from_spec(spec)
spec.loader.exec_module(reproduction)
sys.path.pop(0)


def archive_at(folder, members):
    archive = folder / "evidence.zip"
    with zipfile.ZipFile(archive, "w") as zipped:
        hashes = {}
        for name, content in members.items():
            zipped.writestr(name, content)
            hashes[name] = hashlib.sha256(content).hexdigest()
        zipped.writestr("MANIFEST.json", json.dumps({"sha256": hashes}))
    archive.with_suffix(".sha256").write_text(hashlib.sha256(archive.read_bytes()).hexdigest())
    return archive


def test_archive_rejects_escape_before_extracting_any_member(tmp_path):
    archive = archive_at(tmp_path, {"runs/safe.txt": b"safe", "../escaped.txt": b"bad"})
    destination = tmp_path / "checkout"
    with pytest.raises(ValueError, match="escapes"):
        reproduction.unpack(archive, destination)
    assert not (destination / "runs/safe.txt").exists()
    assert not (tmp_path / "escaped.txt").exists()


def test_archive_preserves_existing_originals(tmp_path):
    archive = archive_at(tmp_path, {"record.txt": b"packaged"})
    destination = tmp_path / "checkout"
    destination.mkdir()
    original = destination / "record.txt"
    original.write_bytes(b"original")
    with pytest.raises(ValueError, match="Existing artifact differs"):
        reproduction.unpack(archive, destination)
    assert original.read_bytes() == b"original"


def test_archive_checksum_detects_corruption_and_allows_identical_repeat(tmp_path):
    archive = archive_at(tmp_path, {"record.txt": b"preserved"})
    destination = tmp_path / "checkout"
    assert reproduction.unpack(archive, destination) == 1
    assert reproduction.unpack(archive, destination) == 1
    archive.write_bytes(archive.read_bytes() + b"changed")
    with pytest.raises(ValueError, match="checksum"):
        reproduction.unpack(archive, destination)
