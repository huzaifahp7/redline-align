import hashlib
import json
import runpy

import pytest

from redline_align.artifacts import digest, write_json
from redline_align.budget import RequestBudget


@pytest.fixture
def recovery_fixture(root, tmp_path):
    module = runpy.run_path(str(root / "scripts/recover_pilot_402.py"))
    models = tmp_path / "configs/models.yaml"
    models.parent.mkdir()
    models.write_text("transport:\n  max_attempts: 3\n")
    run = tmp_path / "runs/pilot-fixture"
    run.mkdir(parents=True)
    write_json(
        run / "manifest.json",
        {
            "kind": "pilot",
            "excluded_from_study": True,
            "configuration": {"pilot_id": "pilot-fixture"},
            "inputs": {"configs/models.yaml": hashlib.sha256(models.read_bytes()).hexdigest()},
        },
    )
    payload = {
        "model": "fixture/model",
        "messages": [{"role": "user", "content": "Fixture"}],
        "max_tokens": 100,
    }
    request = {"endpoint": "fixture", "request_id": "audit", "payload": payload}
    cache = run / "api_cache" / digest(request)
    write_json(cache / "request.json", request)
    write_json(
        cache / "attempt-1.json",
        {"attempt": 1, "status": "received", "http_status": 402, "response": {"error": {}}},
    )
    write_json(
        run / "tasks.json",
        {
            "audit": {
                "stage": "scenario_audits",
                "status": "request_error",
                "error": "OpenRouter returned HTTP 402",
            }
        },
    )
    budget = RequestBudget(
        run / "budget.sqlite3",
        limit_usd=1,
        max_attempts=10,
        prices={"fixture/model": {"prompt": 1, "completion": 1}},
    )
    budget.reserve("original-attempt", payload)
    return module, tmp_path, run, cache


@pytest.mark.parametrize("status", [200, 429, 500])
def test_recovery_refuses_other_raw_http_outcomes(recovery_fixture, status):
    module, root, run, cache = recovery_fixture
    attempt = json.loads((cache / "attempt-1.json").read_text())
    attempt["http_status"] = status
    write_json(cache / "attempt-1.json", attempt)
    before = (run / "tasks.json").read_bytes()
    with pytest.raises(ValueError, match="exclusively verified HTTP 402"):
        module["apply_recovery"](root, run, reason="No content-based retries")
    assert (run / "tasks.json").read_bytes() == before
    assert not (run / "recoveries").exists()


def test_recovery_refuses_changed_frozen_inputs(recovery_fixture):
    module, root, run, _ = recovery_fixture
    (root / "configs/models.yaml").write_text("transport:\n  max_attempts: 2\n")
    with pytest.raises(ValueError, match="Frozen pilot input changed"):
        module["apply_recovery"](root, run, reason="Test")


def test_recovery_refuses_completed_or_active_requests(recovery_fixture):
    module, root, run, cache = recovery_fixture
    (cache / "response.json").write_text("{}")
    with pytest.raises(ValueError, match="Completed or active"):
        module["apply_recovery"](root, run, reason="Test")


def test_recovery_respects_run_lock(recovery_fixture):
    module, root, run, _ = recovery_fixture
    (run / "pilot.lock").write_text("active")
    with pytest.raises(ValueError, match="active or interrupted"):
        module["apply_recovery"](root, run, reason="Test")
    assert (run / "pilot.lock").read_text() == "active"
