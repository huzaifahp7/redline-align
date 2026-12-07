"""Validation-only E1 direction check for the Stage 2 gate (never the test split).

For each policy, a training judge (default `training_judge`, not the evaluation judge reserved
for the test set) is shown the policy's Protect and Close drafts for the same validation context in
both display orders and asked which is more protective. Scoring reuses `endpoints.score_e1` with
the study's order combination: identical drafts score `evaluation.e1_identical_score`, failed
generations 0.

    .venv/bin/python scripts/v2_validation_direction.py --output runs/v2 --policies base,RUN \
        --paid [--split validation] [--judge training_judge] [--workers 8]

Reads `generations/<policy>__<split>.jsonl`, restricted to `pipeline.slice_ids(split)`. Writes
`judgments/validation_e1/<policy>/` and `results/validation_e1.json`. Paid (OpenRouter).
"""

import argparse
import json
import os
import sys
from pathlib import Path

from redline_align.artifacts import write_json
from redline_align.config import load_yaml
from redline_align.v2 import cli, endpoints, judge, pipeline
from redline_align.v2.collect import stored
from redline_align.v2.config import load_v2_study
from redline_align.v2.endpoints import _e1_order_score
from redline_align.v2.evaluate import _generations, _mean
from redline_align.v2.schemas import DirectionJudgment

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(Path(__file__).parent))
os.environ.setdefault("STAGE_CAP", "120")  # cumulative OpenRouter ceiling for the study so far
import v2_stage1_driver  # noqa: E402,F401  (settles unbilled HTTP 429 replies at 0 USD)


def score_policy(output, study, policy, ids, judge_role) -> dict:
    """E1 on these contexts for one policy, with identical, failed and split-order counts."""
    outs = [o for o in _generations(output, policy, "validation") if o.scenario_id in set(ids)]
    path = output / "judgments" / "validation_e1" / policy / "direction_judgments.jsonl"
    judgments = stored(path, DirectionJudgment)
    identical = endpoints.e1_identical(outs, policy, ids)
    failed = endpoints.e1_failed(outs, policy, ids)
    scores = endpoints.score_e1(
        judgments,
        outs,
        identical,
        policy,
        judge_role,
        study.order_combination(),
        identical_score=study.evaluation.e1_identical_score,
        failed=failed,
    )
    by_id = endpoints.index_outputs(outs, key=lambda o: o.id)
    table: dict[str, dict] = {}
    for j in judgments:
        if j.judge == judge_role and j.left_output_id in by_id and j.right_output_id in by_id:
            table.setdefault(j.scenario_id, {})[j.order] = _e1_order_score(j, by_id)
    excluded = identical | failed
    orders = [
        (table.get(s, {}).get("forward"), table.get(s, {}).get("reversed"))
        for s in ids
        if s not in excluded
    ]
    differing = endpoints.e1_differing_only(scores, ids, excluded)
    return {
        "n_contexts": len(ids),
        "n_identical": len(identical),
        "n_failed_generation": len(failed),
        "n_missing": sum(scores.get(s) is None for s in ids),
        "e1": _mean([scores.get(s) for s in ids]),
        "e1_differing_only": {"n": len(differing), "e1": _mean(list(differing.values()))},
        "split_rate": endpoints.split_counts(orders),
        "per_context": {s: scores.get(s) for s in ids},
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--output", type=Path, default=Path("runs/v2"))
    parser.add_argument("--policies", required=True, help="comma-separated, e.g. base,RUN_ID")
    parser.add_argument("--split", default="validation", choices=["validation"])
    parser.add_argument("--judge", default="training_judge")
    parser.add_argument("--workers", type=int, default=8)
    parser.add_argument("--paid", action="store_true")
    args = parser.parse_args()
    if args.judge == "evaluation_judge":
        raise SystemExit("the evaluation judge is reserved for the test set")
    output = args.output if args.output.is_absolute() else ROOT / args.output
    study = load_v2_study(ROOT / "configs/v2/study.yaml")
    collection = load_yaml(ROOT / "configs/v2/collection.yaml")
    ids = pipeline.slice_ids(output, study, args.split)
    scenarios = {s.id: s for s in pipeline.load_scenarios(output) if s.id in set(ids)}
    policies = args.policies.split(",")
    if not args.paid:
        print(json.dumps({"would_judge": policies, "contexts": len(ids), "judge": args.judge}))
        raise SystemExit(2)
    store = cli._store(ROOT, output, collection, "validation_direction")
    report = {"judge": args.judge, "split": args.split, "context_ids": ids, "policies": {}}
    for policy in policies:
        outs = [o for o in _generations(output, policy, "validation") if o.scenario_id in scenarios]
        judge.judge_directions(
            ROOT,
            output / "judgments" / "validation_e1" / policy,
            store,
            collection,
            scenarios,
            outs,
            policy,
            args.judge,
            skip=endpoints.e1_identical(outs, policy, ids) | endpoints.e1_failed(outs, policy, ids),
            workers=args.workers,
        )
        report["policies"][policy] = score_policy(output, study, policy, ids, args.judge)
    path = output / "results" / "validation_e1.json"
    if path.exists():  # merge: earlier policies stay in the file
        previous = json.loads(path.read_text())
        if previous.get("context_ids") == report["context_ids"]:
            report["policies"] = {**previous["policies"], **report["policies"]}
    write_json(path, report)
    print(
        json.dumps(
            {
                p: {k: v for k, v in r.items() if k != "per_context"}
                for p, r in report["policies"].items()
            },
            indent=2,
        )
    )


if __name__ == "__main__":
    main()
