"""Judge RedlineBench requests with the three training-judge roles (separate request store).

    STAGE_CAP=45 WORKERS=2 .venv/bin/python scripts/v2_redlinebench_judge.py \
        --requests runs/v2-redlinebench/requests/judge_requests.jsonl \
        --output runs/v2-redlinebench [--policies base,...] [--judges training_judge,...]

One call per request per judge through the request store and budget ledger of --output (capped by
STAGE_CAP; HTTP 429 replies settle at 0 USD), max 8 logical attempts, reply checked to contain
exactly one verdict per criterion id. Writes <output>/judgments.jsonl with {"id", "judge",
"verdicts"} and judge_failures.json. Judge output budget: 8,192 tokens (about 25 verdicts with a
one-sentence reason each). Prompts are never truncated.
"""

import argparse
import json
import os
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
os.environ.setdefault("STAGE_CAP", "45")
import v2_stage1_driver as driver

from redline_align.artifacts import write_json
from redline_align.schemas import Record, Text
from redline_align.v2 import cli, collect

ROOT = driver.ROOT
JUDGES = ["training_judge", "training_judge_b", "training_judge_c"]


class Verdict(Record):
    id: Text
    verdict: Text  # PASS or FAIL; score() parses tolerantly
    reason: Text


class Verdicts(Record):
    verdicts: list[Verdict]


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--requests", type=Path, required=True)
    parser.add_argument("--output", type=Path, default=Path("runs/v2-redlinebench"))
    parser.add_argument("--policies", default="")
    parser.add_argument("--judges", default=",".join(JUDGES))
    args = parser.parse_args()
    output = ROOT / args.output
    collection = driver.load_yaml(ROOT / "configs/v2/collection.yaml")
    for role in JUDGES:  # long redlines: room for about 25 verdicts with reasons
        collection["parameters"][role] = {**collection["parameters"][role], "max_tokens": 8192}
    store = cli._store(ROOT, output, collection, "redlinebench_judge")
    wanted = set(filter(None, args.policies.split(",")))
    requests = [
        json.loads(line) for line in (ROOT / args.requests).read_text().splitlines() if line.strip()
    ]
    requests = [r for r in requests if not wanted or r["policy"] in wanted]
    jobs = [(r, j) for r in requests for j in args.judges.split(",")]
    failed = []

    def one(job):
        req, judge = job
        expected = set(req["criteria_ids"])
        rid = f"rb/{req['id']}/{judge}"
        result = collect.request_ok(
            store,
            rid,
            judge,
            Verdicts,
            req["prompt"],
            {},
            collect.request_seed(collection, rid),
            max_attempts=8,
            accept=lambda rec, e=expected: (
                {v["id"] for v in rec["verdicts"]} == e and len(rec["verdicts"]) == len(e)
            ),
        )
        if result is None:
            failed.append({"id": req["id"], "judge": judge})
            return None
        return {"id": req["id"], "judge": judge, "verdicts": result["record"]["verdicts"]}

    with ThreadPoolExecutor(max_workers=int(os.environ.get("WORKERS", "2"))) as pool:
        rows = [r for r in pool.map(one, jobs) if r is not None]
    path = output / "judgments.jsonl"
    old = {}
    if path.exists():
        for line in path.read_text().splitlines():
            if line.strip():
                item = json.loads(line)
                old[(item["id"], item["judge"])] = item
    for row in rows:
        old[(row["id"], row["judge"])] = row
    path.write_text("".join(json.dumps(v) + "\n" for v in old.values()))
    write_json(output / "judge_failures.json", failed)
    summary = driver.summary(output)
    print(json.dumps({"judged": len(rows), "failed": len(failed), "budget": summary}, indent=2))


if __name__ == "__main__":
    main()
