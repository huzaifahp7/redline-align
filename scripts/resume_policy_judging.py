"""Resume inspected transport interruptions within the original request and cost limits."""

import argparse
import json
import sqlite3
import subprocess
import sys
from datetime import UTC, datetime
from pathlib import Path

from redline_align.artifacts import write_json
from redline_align.training.bundle import sha256


def inspect_interruptions(output):
    root = Path.cwd()
    manifest = json.loads((output / "input_manifest.json").read_text())
    for name, expected in manifest["code_sha256"].items():
        if sha256(root / name) != expected:
            raise ValueError(f"Judging source changed: {name}")
    requests = {
        json.loads(path.read_text())["request_id"]: path
        for path in (output / "cache").glob("*/request.json")
    }
    pending = []
    for path in sorted(output.glob("tasks/*/attempt-*.json")):
        if (path.parent / "result.json").exists():
            continue
        attempt = json.loads(path.read_text())
        if attempt["status"] != "infrastructure_interruption":
            continue
        record_path = path.parent / "recovery.json"
        recovery = (
            json.loads(record_path.read_text())
            if record_path.exists()
            else {
                "kind": "infrastructure_retry_disposition",
                "preserve_unknown_cost": True,
                "attempt_sha256": {},
            }
        )
        if recovery["attempt_sha256"].get(path.name) == sha256(path):
            continue
        request_id = f"judgment-{path.parent.name}-attempt-{attempt['attempt']}"
        request = requests[request_id]
        transport = json.loads((request.parent / "attempt-1.json").read_text())
        if (request.parent / "response.json").exists() or (
            transport.get("status") != "transport_failure"
            or transport.get("error_type") not in {"ReadTimeout", "RemoteProtocolError"}
        ):
            raise ValueError("Recovery requires a read timeout or remote protocol interruption")
        with sqlite3.connect(output / "budget.sqlite") as db:
            cost = db.execute(
                "SELECT reserved,actual,status FROM attempts WHERE id=?",
                (request.parent.name + "/1",),
            ).fetchone()
        if cost is None or cost[1] is not None or cost[2] != "transport_failure":
            raise ValueError("The unknown-cost reservation must remain unchanged")
        pending.append((path, record_path, recovery, request, transport, cost))
    if not pending:
        raise ValueError("No new eligible interruption was found. Inspect the run.")
    inspected = []
    # Check every interrupted request before writing any recovery markers.
    for path, record_path, recovery, request, transport, cost in pending:
        if record_path.exists():
            history = path.parent / "recovery-history"
            history.mkdir(exist_ok=True)
            (history / f"{sha256(record_path)}.json").write_bytes(record_path.read_bytes())
        recovery["attempt_sha256"][path.name] = sha256(path)
        recovery["recorded_utc"] = datetime.now(UTC).isoformat()
        recovery["reason"] = (
            f"{transport['error_type']} with no returned response. Preserve the attempt and "
            "unknown charge reservation. Use the remaining attempts with identical request inputs."
        )
        write_json(record_path, recovery)
        inspected.append(
            {
                "attempt_path": str(path.relative_to(output)),
                "attempt_sha256": sha256(path),
                "request_sha256": sha256(request),
                "reserved_usd_retained": cost[0],
                "attempt": json.loads(path.read_text())["attempt"],
                "error_type": transport["error_type"],
            }
        )
    number = 1
    while (output / f"recovery-{number:02d}").exists():
        number += 1
    folder = output / f"recovery-{number:02d}"
    folder.mkdir()
    (folder / "execution_summary.before.json").write_bytes(
        (output / "execution_summary.json").read_bytes()
    )
    write_json(
        folder / "receipt.json",
        {
            "kind": "inspected_transport_recovery",
            "recorded_utc": datetime.now(UTC).isoformat(),
            "input_manifest_sha256": sha256(output / "input_manifest.json"),
            "supervisor_sha256": sha256(Path(__file__)),
            "attempts": inspected,
            "request_parameters_changed": False,
            "messages_changed": False,
            "attempt_limit": 3,
            "budget_usd": 30,
            "individual_verdicts_inspected": False,
        },
    )
    return number


def resume(output, collection, design, generations, max_recoveries):
    for _ in range(max_recoveries):
        number = inspect_interruptions(output)
        print(json.dumps({"recovery": number, "status": "inspected"}), flush=True)
        command = [
            sys.executable,
            "-u",
            "-m",
            "redline_align.evaluation.runner",
            "--collection",
            str(collection),
            "--design",
            str(design),
            "--generations",
            str(generations),
            "--output",
            str(output),
            "--execute",
        ]
        with (output / f"execution.resume-{number:02d}.log").open("w") as log:
            result = subprocess.run(command, stdout=log, stderr=subprocess.STDOUT)
        if result.returncode == 0:
            print(
                json.dumps(
                    {"status": "complete", "summary": str(output / "execution_summary.json")}
                )
            )
            return
    raise RuntimeError("Supervised recovery limit reached. Preserve the partial results.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("output", "collection", "design", "generations"):
        parser.add_argument(f"--{name}", type=Path, required=True)
    parser.add_argument("--max-recoveries", type=int, default=20)
    args = parser.parse_args()
    if not 1 <= args.max_recoveries <= 20:
        raise ValueError("Use one to twenty supervised recoveries")
    resume(**vars(args))
