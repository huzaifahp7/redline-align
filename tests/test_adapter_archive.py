"""Adapter archives preserve file-level verification without extracting weights."""

import hashlib
import importlib.util
import zipfile

import pytest


def test_archive_hashes_use_bytes_and_reject_duplicate_entries(root, tmp_path):
    spec = importlib.util.spec_from_file_location(
        "verify_training", root / "scripts/verify_training.py"
    )
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    archive = tmp_path / "adapters.zip"
    with zipfile.ZipFile(archive, "w") as handle:
        handle.writestr("conditional-seed-17/adapter/weights.bin", b"original weights")
        handle.writestr("pooled-seed-17/adapter/weights.bin", b"other weights")
    assert module.archived_adapter_hashes(archive, "conditional-seed-17") == {
        "weights.bin": hashlib.sha256(b"original weights").hexdigest()
    }
    with zipfile.ZipFile(archive, "a") as handle, pytest.warns(UserWarning):
        handle.writestr("conditional-seed-17/adapter/weights.bin", b"changed weights")
    with pytest.raises(ValueError, match="duplicate entries"):
        module.archived_adapter_hashes(archive, "conditional-seed-17")
