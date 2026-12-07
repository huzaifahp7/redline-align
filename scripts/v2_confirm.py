"""Confirmatory test of chosen policies against base on the 60 TEST contexts (direction measure).

Not to be run on test contexts until the final configuration is fixed.

    # 1. prompts for the test contexts, one per context and profile (policy prompt, base variant)
    .venv/bin/python scripts/v2_confirm.py prompts --output runs/v2-confirm
    # 2. generate with scripts/v2_redlinebench_modal.py (kind "plain" rows), one --policy per run,
    #    then download <policy>/<profile>.jsonl into runs/v2-confirm/texts/<policy>/
    # 3. clause outputs, Opus direction judgments (both orders), audit judge on a seeded 25%,
    #    paired one-sided comparison of each policy against base
    .venv/bin/python scripts/v2_confirm.py judge --output runs/v2-confirm \
        --policies base,P1,P2 --paid
    .venv/bin/python scripts/v2_confirm.py report --output runs/v2-confirm --policies base,P1,P2

Statistics per policy: per-context E1 difference from base (identical drafts 0.5, failed or
truncated drafts 0, as endpoints.score_e1), mean, 10,000-sample bootstrap 95% interval, and a
one-sided exact sign-flip p-value (Monte Carlo with 200,000 flips; H1: policy > base).
`dry-run` exercises prompts -> judge -> report with fake texts and a fake judge, offline.
"""

import argparse
import json
import os
import random
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
os.environ.setdefault("STAGE_CAP", "40")

from redline_align.artifacts import digest, read_jsonl, write_json, write_jsonl
from redline_align.config import load_yaml
from redline_align.schemas import Scenario
from redline_align.v2 import endpoints, judge, pipeline
from redline_align.v2.collect import stored
from redline_align.v2.config import load_v2_study
from redline_align.v2.dataset import _policy_prompt
from redline_align.v2.policy import parse_clause
from redline_align.v2.schemas import ClauseOutput, DirectionJudgment

ROOT = Path(__file__).resolve().parents[1]
SOURCE_RUN = ROOT / "runs/v2"
MAX_NEW_TOKENS = 768  # as policy.generate for validation


def test_scenarios(source: Path) -> list[Scenario]:
    splits = pipeline.load_splits(source)
    return [s for s in pipeline.load_scenarios(source) if splits.get(s.id) == "test"]


def write_prompts(output: Path, source: Path = SOURCE_RUN) -> dict:
    study = load_v2_study(ROOT / "configs/v2/study.yaml")
    scenarios = test_scenarios(source)
    rows = [
        {
            "id": f"{s.id}__{profile}",
            "kind": "plain",
            "scenario_id": s.id,
            "profile": profile,
            "max_new_tokens": MAX_NEW_TOKENS,
            "messages": _policy_prompt(
                s, ROOT / "prompts" / "v2", study.profile_description(profile, "base")
            ),
        }
        for s in sorted(scenarios, key=lambda s: s.id)
        for profile in ("protect", "close")
    ]
    output.mkdir(parents=True, exist_ok=True)
    write_jsonl(output / "prompts__test.jsonl", rows)
    write_jsonl(output / "scenarios__test.jsonl", scenarios)
    return {"contexts": len(scenarios), "rows": len(rows)}


def clause_outputs(output: Path, policy: str) -> list[ClauseOutput]:
    """ClauseOutputs from downloaded texts; a missing or truncated row becomes status truncated."""
    texts, cut = {}, set()
    for path in (output / "texts" / policy).glob("*.jsonl"):
        for line in path.read_text().splitlines():
            if line.strip():
                item = json.loads(line)
                if path.name.endswith(".truncated.jsonl"):
                    cut.add(item["id"])
                else:
                    texts[item["id"]] = item["text"]
    outs = []
    for row in read_jsonl_dicts(output / "prompts__test.jsonl"):
        raw = texts.get(row["id"], "")
        reason = "length" if row["id"] in cut or row["id"] not in texts else "eos"
        clause, status = parse_clause(raw, reason)
        outs.append(
            ClauseOutput(
                id=digest([policy, row["scenario_id"], row["profile"]])[:24],
                scenario_id=row["scenario_id"],
                profile=row["profile"],
                policy_id=policy,
                seed=None,
                clause=clause,
                raw_text=raw,
                status=status,
            )
        )
    write_jsonl(output / "generations" / f"{policy}__test.jsonl", outs)
    return outs


def read_jsonl_dicts(path: Path) -> list[dict]:
    return [json.loads(line) for line in path.read_text().splitlines() if line.strip()]


def run_judging(output: Path, policies: list[str], store, collection, workers: int) -> dict:
    study = load_v2_study(ROOT / "configs/v2/study.yaml")
    scenarios = {s.id: s for s in read_jsonl(output / "scenarios__test.jsonl", Scenario)}
    ids = sorted(scenarios)
    rng = random.Random(study.evaluation.bootstrap_seed)
    audit_ids = set(rng.sample(ids, round(study.evaluation.audit_fraction * len(ids))))
    report = {}
    for policy in policies:
        outs = clause_outputs(output, policy)
        skip = endpoints.e1_identical(outs, policy, ids) | endpoints.e1_failed(outs, policy, ids)
        for role, use in (("evaluation_judge", ids), ("audit_judge", sorted(audit_ids))):
            judge.judge_directions(
                ROOT,
                output / "judgments" / role / policy,
                store,
                collection,
                {sid: scenarios[sid] for sid in use},
                outs,
                policy,
                role,
                skip=skip,
                workers=workers,
            )
        report[policy] = {"audit_contexts": len(audit_ids)}
    return report


def per_context(output: Path, policy: str, role: str, ids: list[str]) -> dict:
    study = load_v2_study(ROOT / "configs/v2/study.yaml")
    outs = read_jsonl(output / "generations" / f"{policy}__test.jsonl", ClauseOutput)
    js = stored(
        output / "judgments" / role / policy / "direction_judgments.jsonl", DirectionJudgment
    )
    return endpoints.score_e1(
        js,
        outs,
        endpoints.e1_identical(outs, policy, ids),
        policy,
        role,
        study.order_combination(),
        identical_score=study.evaluation.e1_identical_score,
        failed=endpoints.e1_failed(outs, policy, ids),
    )


def paired(diffs: list[float], reps: int = 10_000, flips: int = 200_000, seed: int = 20261208):
    rng = random.Random(seed)
    n = len(diffs)
    mean = sum(diffs) / n
    boots = sorted(sum(rng.choice(diffs) for _ in range(n)) / n for _ in range(reps))
    observed = sum(diffs)
    hits = sum(
        sum(d if rng.random() < 0.5 else -d for d in diffs) >= observed - 1e-12
        for _ in range(flips)
    )
    return {
        "n": n,
        "mean_difference": mean,
        "ci95": [boots[int(0.025 * reps)], boots[int(0.975 * reps)]],
        "p_one_sided_sign_flip": (hits + 1) / (flips + 1),
    }


def details(output: Path, policy: str, role: str, ids: list[str]) -> dict:
    """Identical and failed drafts, missing outcomes, split rate and the single-order score."""
    from redline_align.artifacts import digest as _digest
    from redline_align.v2.endpoints import _e1_order_score

    study = load_v2_study(ROOT / "configs/v2/study.yaml")
    outs = read_jsonl(output / "generations" / f"{policy}__test.jsonl", ClauseOutput)
    js = stored(
        output / "judgments" / role / policy / "direction_judgments.jsonl", DirectionJudgment
    )
    by_id = endpoints.index_outputs(outs, key=lambda o: o.id)
    table = {}
    for j in js:
        if j.judge == role and j.left_output_id in by_id and j.right_output_id in by_id:
            table.setdefault(j.scenario_id, {})[j.order] = _e1_order_score(j, by_id)
    identical = endpoints.e1_identical(outs, policy, ids)
    failed = endpoints.e1_failed(outs, policy, ids)
    scores = per_context(output, policy, role, ids)
    excluded = identical | failed
    orders = [
        (table.get(s, {}).get("forward"), table.get(s, {}).get("reversed"))
        for s in ids
        if s not in excluded
    ]
    seed = study.evaluation.bootstrap_seed
    single = [
        0.0
        if s in excluded
        else table.get(s, {}).get(
            "forward" if int(_digest(f"{seed}:{s}")[:8], 16) % 2 == 0 else "reversed"
        )
        for s in ids
    ]
    single_ok = [v for v in single if v is not None]
    return {
        "n_contexts": len(ids),
        "n_identical": len(identical),
        "n_failed_generation": len(failed),
        "n_missing": sum(scores.get(s) is None for s in ids),
        "split_rate": endpoints.split_counts(orders),
        "single_order_v1_rule": sum(single_ok) / len(single_ok) if single_ok else None,
    }


def report(output: Path, policies: list[str]) -> dict:
    ids = sorted(s.id for s in read_jsonl(output / "scenarios__test.jsonl", Scenario))
    out = {}
    for role in ("evaluation_judge", "audit_judge"):
        base = per_context(output, "base", role, ids)
        use = [s for s in ids if base.get(s) is not None]
        out[role] = {
            "base": {
                "score": sum(base[s] for s in use) / len(use),
                "n": len(use),
                **details(output, "base", role, ids),
            }
        }
        for policy in policies:
            if policy == "base":
                continue
            sc = per_context(output, policy, role, ids)
            both = [s for s in use if sc.get(s) is not None]
            out[role][policy] = {
                "score": sum(sc[s] for s in both) / len(both),
                **paired([sc[s] - base[s] for s in both]),
                **details(output, policy, role, ids),
            }
    write_json(output / "confirm_report.json", out)
    return out


def dry_run(output: Path) -> dict:
    """Offline: fake texts for base and two policies, a fake judge, then the report."""
    write_prompts(output)
    rows = read_jsonl_dicts(output / "prompts__test.jsonl")
    for k, policy in enumerate(("base", "fakeA", "fakeB")):
        folder = output / "texts" / policy
        folder.mkdir(parents=True, exist_ok=True)
        for profile in ("protect", "close"):
            write_jsonl(
                folder / f"{profile}.jsonl",
                [
                    {"id": r["id"], "text": f"{policy} {profile} clause {r['scenario_id']} {k}"}
                    for r in rows
                    if r["profile"] == profile
                ],
            )

    class FakeStore:
        def request(self, request_id, role, schema, prompt, local, seed):
            # Fake judge: prefers the clause that mentions "protect", except for fakeB, randomly.
            a_protect = '"' in prompt and prompt.find("protect clause") < prompt.find(
                "close clause"
            )
            rnd = int(digest(request_id)[:2], 16) % 3
            verdict = "A" if a_protect else "B"
            if "fakeB" in request_id and rnd == 0:
                verdict = "B" if verdict == "A" else "A"
            return {
                "status": "ok",
                "record": {"verdict": verdict, "evidence": "fake"},
                "provenance": {"model": "fake", "request_id": request_id},
            }

    collection = load_yaml(ROOT / "configs/v2/collection.yaml")
    run_judging(output, ["base", "fakeA", "fakeB"], FakeStore(), collection, workers=2)
    return report(output, ["base", "fakeA", "fakeB"])


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("step", choices=["prompts", "judge", "report", "dry-run"])
    parser.add_argument("--output", type=Path, default=Path("runs/v2-confirm"))
    parser.add_argument("--policies", default="base")
    parser.add_argument("--paid", action="store_true")
    args = parser.parse_args()
    output = ROOT / args.output
    policies = args.policies.split(",")
    if args.step == "prompts":
        print(json.dumps(write_prompts(output), indent=2))
    elif args.step == "dry-run":
        print(json.dumps(dry_run(output), indent=2))
    elif args.step == "judge":
        if not args.paid:
            raise SystemExit("judge makes paid calls: add --paid")
        import v2_stage1_driver as driver

        collection = load_yaml(ROOT / "configs/v2/collection.yaml")
        store = driver.cli._store(ROOT, output, collection, "judge_test")
        print(json.dumps(run_judging(output, policies, store, collection, workers=2), indent=2))
    else:
        print(json.dumps(report(output, policies), indent=2))


if __name__ == "__main__":
    main()
