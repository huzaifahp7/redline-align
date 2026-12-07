import json

import pytest

from redline_align.v2 import train as train_module
from redline_align.v2.train import smoke_matches

SETTINGS = {
    "base_model": "Qwen/Qwen3-4B-Instruct-2507",
    "base_revision": "c" * 40,
    "beta": 0.1,
    "learning_rate": 5e-6,
    "seed_values": [17, 29],
}
ENVIRONMENT = {"python": "3.12.3", "packages": {"trl": "0.24.0"}}
CODE = {"training/runtime.py": "a" * 64}


def smoke_report(**changes) -> dict:
    report = {
        "status": "passed",
        "mode": "qwen4b_qlora_cuda",
        "base_revision": SETTINGS["base_revision"],
        "settings": SETTINGS,
        "code_sha256": CODE,
        "environment": ENVIRONMENT,
    }
    return {**report, **changes}


def test_smoke_matches_when_only_the_grid_differs() -> None:
    grid = {**SETTINGS, "learning_rate": 2e-5, "seed_values": [29]}
    assert smoke_matches(smoke_report(), grid, ENVIRONMENT, CODE)


def test_smoke_matches_when_only_the_beta_differs() -> None:
    other_beta = {**SETTINGS, "beta": 0.01}
    assert smoke_matches(smoke_report(), other_beta, ENVIRONMENT, CODE)


def test_smoke_rejects_a_changed_learning_rate_free_setting() -> None:
    changed = {**SETTINGS, "max_sequence_length": 1024}
    assert not smoke_matches(smoke_report(), changed, ENVIRONMENT, CODE)


def test_smoke_covers_stage3_variant_settings() -> None:
    variant = {**SETTINGS, "num_train_epochs": 1, "loss_type": "robust", "label_smoothing": 0.2}
    assert smoke_matches(smoke_report(), {**variant, "rpo_alpha": 1.0}, ENVIRONMENT, CODE)


def test_train_run_refuses_bundle_settings_for_another_rate(tmp_path, monkeypatch) -> None:
    pytest.importorskip("torch")
    pytest.importorskip("transformers")
    job = {"run_id": "run-a", "learning_rate": 5e-6, "beta": 0.1, "seed": 17}
    monkeypatch.setattr(train_module, "load_bundle", lambda bundle: {"jobs": [job]})
    settings = {**SETTINGS, "learning_rate": 2e-5, "seed_values": [17]}
    (tmp_path / "training.json").write_text(json.dumps(settings))
    with pytest.raises(ValueError, match="learning rate, beta and seed"):
        train_module.train_run(tmp_path, tmp_path, "run-a", tmp_path / "out", tmp_path / "s.json")


def test_train_run_refuses_bundle_settings_for_another_beta(tmp_path, monkeypatch) -> None:
    pytest.importorskip("torch")
    pytest.importorskip("transformers")
    job = {"run_id": "run-a", "learning_rate": 5e-6, "beta": 0.03, "seed": 17}
    monkeypatch.setattr(train_module, "load_bundle", lambda bundle: {"jobs": [job]})
    settings = {**SETTINGS, "learning_rate": 5e-6, "seed_values": [17]}
    (tmp_path / "training.json").write_text(json.dumps(settings))
    with pytest.raises(ValueError, match="learning rate, beta and seed"):
        train_module.train_run(tmp_path, tmp_path, "run-a", tmp_path / "out", tmp_path / "s.json")
