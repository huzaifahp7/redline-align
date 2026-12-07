"""Stage 6: four more Protect/Close contrast pairs per train context, verified cheaply.

    STAGE_CAP=25 WORKERS=2 .venv/bin/python scripts/v2_stage6.py collect --output runs/v2-stage6
    .venv/bin/python scripts/v2_stage6.py rows --output runs/v2-stage6

collect: one candidate_generator_a call per train context (prompts/v2/contrast_pairs_multi.jinja)
returning four pairs, each on a different named lever, excluding the Stage 5 pair. Each pair is
kept when (a) gpt-6.1-sol, with the validation direction prompt, judges the PROTECT clause more
protective in both display orders and (b) Kimi (training_judge_b, reasoning off, score prompt)
marks neither clause invalid. No GPT grading pass. Own request store and ledger (STAGE_CAP).
rows: row set C = Stage 5 kept pairs + Stage 6 kept pairs, two rows per pair.
"""

import argparse
import json
import os
import shutil
import statistics
import sys
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
os.environ.setdefault("STAGE_CAP", "25")
import v2_stage1_driver as driver

from redline_align.artifacts import digest, write_json, write_jsonl
from redline_align.prompts import context_payload, render_prompt
from redline_align.schemas import Record, Revision, Text
from redline_align.v2 import collect, judge, pipeline
from redline_align.v2.collect import stored
from redline_align.v2.config import load_v2_study
from redline_align.v2.schemas import (
    ClauseOutput,
    DirectionJudgment,
    JudgeAssessment,
    MenuCandidate,
    TrainingRow,
)

ROOT = driver.ROOT
SOURCE = "regime3_domain"
ROLE = "candidate_generator_a"
STAGE5 = ROOT / "runs/v2-stage5"


class Pair(Record):
    lever: Text
    protect_clause: Text
    close_clause: Text


class Pairs(Record):
    pairs: list[Pair]


def collect_pairs(output: Path, workers: int) -> dict:
    output.mkdir(parents=True, exist_ok=True)
    for name in ("scenarios.jsonl", "splits.json", "menu.jsonl"):
        if not (output / name).exists():
            shutil.copy(STAGE5 / name, output / name)
    study = load_v2_study(ROOT / "configs/v2/study.yaml")
    collection = driver.load_yaml(ROOT / "configs/v2/collection.yaml")
    # Four pairs of clauses need more room than one menu candidate (2,048 tokens).
    collection["parameters"][ROLE] = {**collection["parameters"][ROLE], "max_tokens": 6144}
    store = driver.cli._store(ROOT, output, collection, "stage6")
    ids = pipeline.slice_ids(output, study, "train")
    scenarios = {s.id: s for s in pipeline.load_scenarios(output) if s.id in set(ids)}
    clause = pipeline._clause_of(output)
    failed, new = [], []

    def ask(sid):
        rid = f"{sid}-contrast4"
        result = collect.request_ok(
            store,
            rid,
            ROLE,
            Pairs,
            render_prompt(
                ROOT / "prompts" / "v2",
                "contrast_pairs_multi.jinja",
                context=context_payload(scenarios[sid]),
                existing_protect=clause.get(f"{sid}-sp", ""),
                existing_close=clause.get(f"{sid}-sc", ""),
            ),
            {},
            collect.request_seed(collection, rid),
            max_attempts=8,
            accept=lambda rec: len(rec["pairs"]) == 4,
        )
        if result is None:
            failed.append(sid)
            return []
        out = []
        for k, pair in enumerate(Pairs.model_validate(result["record"]).pairs):
            for suffix, text, strategy in (
                ("p", pair.protect_clause, "protective"),
                ("c", pair.close_clause, "speed_to_signature"),
            ):
                out.append(
                    MenuCandidate(
                        id=f"{sid}-s6-{k}{suffix}",
                        scenario_id=sid,
                        revision=Revision(replacement_clause=text, rationale=pair.lever),
                        strategy=strategy,
                        generator=ROLE,
                        provenance=result["provenance"],
                    )
                )
        return out

    with ThreadPoolExecutor(max_workers=workers) as pool:
        for rows in pool.map(ask, sorted(scenarios)):
            new.extend(rows)
    collect.merge_records(output / "menu.jsonl", MenuCandidate, new, key=lambda c: c.id)
    clause = pipeline._clause_of(output)
    lever = {c.id: c.revision.rationale for c in new}
    # (a) direction by gpt-6.1-sol, both orders, one pseudo-policy per pair index
    for k in range(4):
        outs = [
            ClauseOutput(
                id=f"{sid}-s6-{k}{s}",
                scenario_id=sid,
                profile=prof,
                policy_id=f"s6pair{k}",
                seed=None,
                clause=clause[f"{sid}-s6-{k}{s}"],
                raw_text=clause[f"{sid}-s6-{k}{s}"],
                status="ok",
            )
            for sid in ids
            if f"{sid}-s6-{k}p" in clause
            for s, prof in (("p", "protect"), ("c", "close"))
        ]
        have = {
            o.scenario_id
            for o in outs
            if clause[f"{o.scenario_id}-s6-{k}p"] != clause[f"{o.scenario_id}-s6-{k}c"]
        }
        judge.judge_directions(
            ROOT,
            output / "judgments" / f"pair{k}",
            store,
            collection,
            {sid: scenarios[sid] for sid in have},
            outs,
            f"s6pair{k}",
            "training_judge",
            skip=set(),
            workers=workers,
        )
    # (b) validity by Kimi only, score prompt, one pass
    kimi = study.model_copy(
        update={"judges": study.judges.model_copy(update={"training": ["training_judge_b"]})}
    )
    collect.collect_assessments(
        ROOT,
        output,
        store,
        collection,
        kimi,
        collection,
        list(scenarios.values()),
        new,
        passes=[0],
        workers=workers,
    )
    return evaluate(output, ids, failed, lever)


def cached_kimi_validity(output: Path) -> dict:
    """Kimi validity verdicts from the request store's finished tasks (before assessments.jsonl)."""
    from redline_align.schemas import Assessment

    valid = {}
    for path in (output / "tasks").glob("*.json"):
        task = json.loads(path.read_text())
        rid = task.get("request_id", "")
        if rid.startswith("assess/") and "-training_judge_b-" in rid and task.get("status") == "ok":
            a = Assessment.model_validate(task["record"])
            valid[a.candidate_id] = a.valid
    return valid


def evaluate(output, ids, failed, lever, provisional=False) -> dict:
    clause = pipeline._clause_of(output)
    valid = {
        a.assessment.candidate_id: a.assessment.valid
        for a in stored(output / "assessments.jsonl", JudgeAssessment)
        if a.judge == "training_judge_b"
    }
    if provisional:
        valid = {**cached_kimi_validity(output), **valid}
    ungraded = 0
    kept, reasons = [], Counter()
    for k in range(4):
        js = stored(
            output / "judgments" / f"pair{k}" / "direction_judgments.jsonl", DirectionJudgment
        )
        verdict = {}
        for j in js:
            if j.status != "ok":
                continue
            if j.verdict == "tie":
                winner = "tie"
            else:
                chosen = j.left_output_id if j.verdict == "left" else j.right_output_id
                winner = "protect" if chosen.endswith("p") else "close"
            verdict.setdefault(j.scenario_id, {})[j.order] = winner
        for sid in ids:
            p, c = f"{sid}-s6-{k}p", f"{sid}-s6-{k}c"
            if sid in failed or p not in clause:
                reasons["generation_failed"] += 1
            elif clause[p] == clause[c]:
                reasons["identical"] += 1
            elif not provisional and (p not in valid or c not in valid):
                reasons["kimi_grade_missing"] += 1
            elif not (valid.get(p, True) and valid.get(c, True)):
                reasons["kimi_invalid"] += 1
            elif len(verdict.get(sid, {})) != 2 or set(verdict[sid].values()) != {"protect"}:
                reasons["protect_not_more_protective_in_both_orders"] += 1
            else:
                ungraded += p not in valid or c not in valid
                kept.append({"scenario_id": sid, "protect": p, "close": c, "lever": lever.get(p)})
    per_ctx = Counter(Counter(k["scenario_id"] for k in kept).values())
    budget = driver.summary(output)
    report = {
        "generator": {"role": ROLE},
        "pairs_requested": 4 * len(ids),
        "kept": len(kept),
        "drop_reasons": dict(reasons),
        "contexts_covered": len({k["scenario_id"] for k in kept}),
        "pairs_per_context": {
            n: per_ctx.get(n, 0) if n else len(ids) - len({k["scenario_id"] for k in kept})
            for n in range(5)
        },
        "mean_chars": {
            "protect": round(statistics.mean(len(clause[k["protect"]]) for k in kept))
            if kept
            else None,
            "close": round(statistics.mean(len(clause[k["close"]]) for k in kept))
            if kept
            else None,
        },
        "openrouter_cost_usd": round(budget["reported_cost_usd"], 4),
        "http_attempts": budget["http_attempts"],
        "provisional_kimi_ungraded_kept_pairs": ungraded if provisional else None,
        "pairs": kept,
    }
    name = "stage6_pairs_provisional.json" if provisional else "stage6_pairs.json"
    write_json(output / name, report)
    if provisional and not (output / "stage6_pairs.json").exists():
        write_json(output / "stage6_pairs.json", report)
    return report


def build_rows(output: Path) -> dict:
    s5 = json.loads((STAGE5 / "stage5_verified.json").read_text())["pairs"]
    s6 = json.loads((output / "stage6_pairs.json").read_text())["pairs"]
    rows = []
    for tag, pairs in (("synth", s5), ("s6", s6)):
        for p in pairs:
            pid = digest([tag, p["scenario_id"], p["protect"], p["close"]])[:24]
            for profile, chosen, rejected in (
                ("protect", p["protect"], p["close"]),
                ("close", p["close"], p["protect"]),
            ):
                rows.append(
                    TrainingRow(
                        id=f"{tag}-{pid}-{profile}",
                        pair_id=f"{tag}-{pid}",
                        scenario_id=p["scenario_id"],
                        profile=profile,
                        source=SOURCE,
                        variant="base",
                        chosen_id=chosen,
                        rejected_id=rejected,
                        is_reversal=True,
                    )
                )
    (output / "rows").mkdir(exist_ok=True)
    write_jsonl(output / "rows" / "set_C.jsonl", rows)
    return {
        "rows": len(rows),
        "pairs": len(rows) // 2,
        "contexts": len({r.scenario_id for r in rows}),
    }


RUNS6 = {
    "s6_sft_lo": ("set_C", 2e-5, 0.03, {"objective": "sft", "num_train_epochs": 3}),
    "s6_sft_mid": ("set_C", 5e-5, 0.03, {"objective": "sft", "num_train_epochs": 3}),
    "s6_rpo_lo": ("set_C", 2e-5, 0.1, {"num_train_epochs": 3, "rpo_alpha": 1.0}),
    "s6_dpo_lo": ("set_C", 2e-5, 0.1, {"num_train_epochs": 3}),
}


def export(output: Path, tokenizer: str) -> dict:
    """Stage 6 bundles through scripts/v2_stage5.export_bundles (same validation rows)."""
    import v2_stage5

    v2_stage5.RUNS = RUNS6
    return v2_stage5.export_bundles(output, tokenizer, output / "bundles")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("step", choices=["collect", "provisional", "rows", "bundles"])
    parser.add_argument("--tokenizer", default="")
    parser.add_argument("--output", type=Path, default=Path("runs/v2-stage6"))
    args = parser.parse_args()
    output = ROOT / args.output
    if args.step == "collect":
        report = collect_pairs(output, int(os.environ.get("WORKERS", "2")))
        print(json.dumps({k: v for k, v in report.items() if k != "pairs"}, indent=2))
    elif args.step == "provisional":
        # Deviation 2026-12-06: OpenRouter credits ran out (HTTP 402) during the Kimi pass;
        # keep direction-verified pairs, drop only pairs Kimi already marked invalid.
        clause = pipeline._clause_of(output)
        study = load_v2_study(ROOT / "configs/v2/study.yaml")
        ids = pipeline.slice_ids(output, study, "train")
        lever = {
            c.id: c.revision.rationale
            for c in stored(output / "menu.jsonl", MenuCandidate)
            if "-s6-" in c.id
        }
        failed = [sid for sid in ids if f"{sid}-s6-0p" not in clause]
        report = evaluate(output, ids, failed, lever, provisional=True)
        print(json.dumps({k: v for k, v in report.items() if k != "pairs"}, indent=2))
    elif args.step == "rows":
        print(json.dumps(build_rows(output), indent=2))
    else:
        print(json.dumps(export(output, args.tokenizer), indent=2))


if __name__ == "__main__":
    main()
