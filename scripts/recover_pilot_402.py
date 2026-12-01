"""Explicitly requeue verified HTTP 402 failures without changing frozen pilot inputs.

Run a read-only plan first. --apply archives the active task state and budget, then
requeues only verified credit-rejected requests. Raw attempts and reservations are
never reset. This operational script lives outside the frozen inference source.
"""

import argparse
import hashlib
import json
import os
import sqlite3
from datetime import UTC, datetime
from pathlib import Path

from redline_align.artifacts import atomic_write, digest, write_json
from redline_align.config import load_yaml


def file_sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def recovery_plan(root: Path, run: Path) -> dict:
    """Verify immutable inputs, raw rejection evidence, and remaining attempt limits."""
    manifest = json.loads((run / "manifest.json").read_text())
    if manifest.get("kind") != "pilot" or not manifest.get("excluded_from_study"):
        raise ValueError("Recovery is restricted to isolated pilot runs")
    for relative, expected in manifest["inputs"].items():
        path = (root / relative).resolve()
        if not path.is_relative_to(root.resolve()) or file_sha(path) != expected:
            raise ValueError(f"Frozen pilot input changed: {relative}")
    state = json.loads((run / "tasks.json").read_text())
    failures = {
        task: item
        for task, item in state.items()
        if item.get("status") == "request_error"
        and item.get("error") == "OpenRouter returned HTTP 402"
    }
    requests = {}
    for path in sorted((run / "api_cache").glob("*/request.json")):
        request = json.loads(path.read_text())
        task = request.get("request_id")
        if task in failures:
            if task in requests or digest(request) != path.parent.name:
                raise ValueError("Ambiguous or modified request cache")
            requests[task] = (path, request)
    max_attempts = load_yaml(root / "configs/models.yaml")["transport"]["max_attempts"]
    verified = []
    for task in sorted(failures):
        if task not in requests:
            raise ValueError("HTTP 402 failure has no matching raw request")
        path, _ = requests[task]
        if (path.parent / "response.json").exists() or (path.parent / "request.lock").exists():
            raise ValueError("Completed or active response cannot be requeued")
        attempts = sorted(path.parent.glob("attempt-*.json"))
        if not attempts or len(attempts) >= max_attempts:
            raise ValueError("Raw attempt evidence missing or request attempts exhausted")
        evidence = []
        for index, attempt_path in enumerate(attempts, start=1):
            attempt = json.loads(attempt_path.read_text())
            if (
                attempt.get("attempt") != index
                or attempt.get("status") != "received"
                or attempt.get("http_status") != 402
                or not isinstance(attempt.get("response"), dict)
                or attempt["response"].get("choices")
            ):
                raise ValueError("Only requests with exclusively verified HTTP 402s qualify")
            evidence.append(
                {"path": str(attempt_path.relative_to(run)), "sha256": file_sha(attempt_path)}
            )
        verified.append(
            {
                "task_id": task,
                "old_task": failures[task],
                "next_attempt": len(attempts) + 1,
                "request_path": str(path.relative_to(run)),
                "request_sha256": file_sha(path),
                "rejection_evidence": evidence,
            }
        )
    with sqlite3.connect(f"file:{run / 'budget.sqlite3'}?mode=ro", uri=True) as db:
        settings = json.loads(db.execute("SELECT value FROM settings WHERE id=1").fetchone()[0])
        count, accounted = db.execute(
            "SELECT COUNT(*), COALESCE(SUM(COALESCE(actual, reserved)), 0) FROM attempts"
        ).fetchone()
    return {
        "kind": "pilot_http_402_recovery",
        "run_id": manifest["configuration"]["pilot_id"],
        "tasks_before_sha256": file_sha(run / "tasks.json"),
        "frozen_manifest_sha256": file_sha(run / "manifest.json"),
        "verified_requests": verified,
        "eligible_requests": len(verified),
        "recorded_http_attempts": count,
        "remaining_http_attempts": settings["attempts"] - count,
        "accounted_cost_usd": accounted,
        "remaining_allowance_usd": settings["limit"] - accounted,
        "reservations_released": False,
        "model_calls": 0,
    }


def apply_recovery(root: Path, run: Path, *, reason: str) -> dict:
    """Archive original records before transitioning eligible requests back to pending."""
    if not reason.strip():
        raise ValueError("An explicit reason for recovery is required")
    lock = run / "pilot.lock"
    try:
        fd = os.open(lock, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
    except FileExistsError as exc:
        raise ValueError("Pilot is active or interrupted; inspect pilot.lock first") from exc
    os.close(fd)
    try:
        plan = recovery_plan(root, run)
        if not plan["eligible_requests"]:
            return {**plan, "applied": False}
        if plan["remaining_http_attempts"] <= 0 or plan["remaining_allowance_usd"] <= 0:
            raise ValueError("The original run allowance is exhausted")
        stamp = datetime.now(UTC).strftime("%Y%m%dT%H%M%S%fZ")
        archive = run / "recoveries" / stamp
        archive.mkdir(parents=True, exist_ok=False)
        before = (run / "tasks.json").read_text()
        if hashlib.sha256(before.encode()).hexdigest() != plan["tasks_before_sha256"]:
            raise ValueError("Task state changed during recovery")
        state = json.loads(before)
        for item in plan["verified_requests"]:
            del state[item["task_id"]]
        after = json.dumps(state, indent=2, sort_keys=True, ensure_ascii=False) + "\n"
        # The immutable archive retains every original failure; absence in the active
        # task map represents pending work in the existing frozen runner.
        atomic_write(archive / "tasks.before.json", before)
        if (run / "report.json").exists():
            atomic_write(archive / "report.before.json", (run / "report.json").read_text())
        with (
            sqlite3.connect(f"file:{run / 'budget.sqlite3'}?mode=ro", uri=True) as source,
            sqlite3.connect(archive / "budget.before.sqlite3") as target,
        ):
            source.backup(target)
        record = {
            **plan,
            "reason": reason,
            "created_at": datetime.now(UTC).isoformat(),
            "recovery_script_sha256": file_sha(Path(__file__)),
            "tasks_after_sha256": hashlib.sha256(after.encode()).hexdigest(),
            "transition": "archived HTTP 402 failures -> pending using original request IDs",
        }
        atomic_write(archive / "recover_pilot_402.py", Path(__file__).read_text())
        write_json(archive / "recovery.json", record)
        atomic_write(run / "tasks.json", after)
        write_json(archive / "applied.json", {"tasks_after_sha256": record["tasks_after_sha256"]})
        return {**plan, "applied": True, "archive": str(archive)}
    finally:
        lock.unlink(missing_ok=True)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=Path.cwd())
    parser.add_argument("--run", type=Path, required=True)
    parser.add_argument("--apply", action="store_true")
    parser.add_argument("--reason", default="")
    args = parser.parse_args()
    root = args.root.resolve()
    run = args.run.resolve() if args.run.is_absolute() else root / args.run
    try:
        result = (
            apply_recovery(root, run, reason=args.reason)
            if args.apply
            else recovery_plan(root, run)
        )
        # Full task/evidence details are saved in the archive, not the terminal.
        print(json.dumps({k: v for k, v in result.items() if k != "verified_requests"}, indent=2))
        return 0
    except (OSError, ValueError, KeyError, sqlite3.Error) as exc:
        print(f"Recovery refused: {exc}")
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
