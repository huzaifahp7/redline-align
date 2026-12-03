import runpy
import sqlite3
from pathlib import Path

import pytest

from redline_align.artifacts import write_json
from redline_align.training.bundle import sha256

inspect_interruptions = runpy.run_path(
    str(Path(__file__).resolve().parents[1] / "scripts/resume_policy_judging.py")
)["inspect_interruptions"]


def interrupted_run(tmp_path, error_types):
    write_json(tmp_path / "input_manifest.json", {"code_sha256": {}})
    write_json(tmp_path / "execution_summary.json", {"recorded": 0})
    with sqlite3.connect(tmp_path / "budget.sqlite") as db:
        db.execute("CREATE TABLE attempts (id TEXT, reserved REAL, actual REAL, status TEXT)")
        for index, error_type in enumerate(error_types):
            task = f"task-{index}"
            cache = tmp_path / "cache" / task
            write_json(cache / "request.json", {"request_id": f"judgment-{task}-attempt-1"})
            write_json(
                cache / "attempt-1.json",
                {"status": "transport_failure", "error_type": error_type},
            )
            write_json(
                tmp_path / "tasks" / task / "attempt-1.json",
                {"status": "infrastructure_interruption", "attempt": 1},
            )
            db.execute(
                "INSERT INTO attempts VALUES (?, 0.1, NULL, 'transport_failure')", (task + "/1",)
            )
    return tmp_path


def test_wake_recovery_preserves_attempts_and_unknown_charges(tmp_path):
    output = interrupted_run(tmp_path, ["RemoteProtocolError", "ReadTimeout"])
    before = {p: sha256(p) for p in output.rglob("attempt-*.json")}
    budget_before = (output / "budget.sqlite").read_bytes()
    assert inspect_interruptions(output) == 1
    assert {p: sha256(p) for p in before} == before
    assert (output / "budget.sqlite").read_bytes() == budget_before
    assert len(list(output.glob("tasks/*/recovery.json"))) == 2
    with pytest.raises(ValueError, match="No new eligible interruption"):
        inspect_interruptions(output)


@pytest.mark.parametrize("obstacle", ["response", "charge", "unsupported_error"])
def test_recovery_checks_all_requests_before_writing_markers(tmp_path, obstacle):
    output = interrupted_run(tmp_path, ["ReadTimeout", "RemoteProtocolError"])
    if obstacle == "response":
        write_json(output / "cache/task-1/response.json", {"saved": True})
    elif obstacle == "charge":
        with sqlite3.connect(output / "budget.sqlite") as db:
            db.execute("UPDATE attempts SET actual=0.03 WHERE id='task-1/1'")
    else:
        write_json(
            output / "cache/task-1/attempt-1.json",
            {"status": "transport_failure", "error_type": "ConnectError"},
        )
    with pytest.raises(ValueError):
        inspect_interruptions(output)
    assert list(output.glob("tasks/*/recovery.json")) == []
