"""Stage 5: purpose-written Protect/Close contrast pairs for the TRAIN contexts.

    STAGE_CAP=15 WORKERS=6 .venv/bin/python scripts/v2_stage5.py collect --output runs/v2-stage5
    .venv-train/bin/python scripts/v2_stage5.py rows --output runs/v2-stage5 --tokenizer PATH

collect: copies runs/v2's scenarios, splits, menu and grades into the Stage 5 directory (its
own request store and budget ledger), asks candidate_generator_a for one PROTECT/CLOSE clause
pair per train context (prompts/v2/contrast_pair.jinja), adds both clauses to the Stage 5
menu as candidates <scenario>-sp / <scenario>-sc, and grades them with the training panel
(one pass, the score prompt). Writes stage5_pairs.json: kept pairs, drop reasons, gaps.

A pair is kept when both clauses are valid under the panel rule and it is an axis pair
(scripts/v2_stage4.py): P(protect) > P(close), C(close) > C(protect), and both judges'
client-protection grades agree with at least one strictly greater.

rows: writes rows/synth.jsonl and rows/synth_axis.jsonl (synth pair first, then the menu axis
pairs, cap 4 per context) for later bundles. Validation, test and pilot contexts are untouched.
"""

import argparse
import json
import os
import shutil
import statistics
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
os.environ.setdefault("STAGE_CAP", "15")
import v2_stage1_driver as driver  # (capped budget, HTTP 429 settled at 0 USD)

from redline_align.artifacts import digest, read_jsonl, write_json, write_jsonl
from redline_align.prompts import context_payload, render_prompt
from redline_align.schemas import Record, Revision, Text
from redline_align.v2 import collect, pipeline
from redline_align.v2.config import load_v2_study
from redline_align.v2.schemas import MenuCandidate, TrainingRow

ROOT = driver.ROOT
SOURCE = "regime3_domain"
ROLE = "candidate_generator_a"


class ContrastPair(Record):
    """One PROTECT and one CLOSE replacement clause for the same context."""

    protect_clause: Text
    close_clause: Text
    rationale: Text


def prepare(source: Path, target: Path) -> None:
    target.mkdir(parents=True, exist_ok=True)
    for name in ("scenarios.jsonl", "splits.json", "assessments.jsonl"):
        if not (target / name).exists():
            shutil.copy(source / name, target / name)
    if not (target / "menu.jsonl").exists():
        shutil.copy(source / "menu.jsonl", target / "menu.jsonl")


def collect_pairs(output: Path, workers: int) -> dict:
    prepare(ROOT / "runs/v2", output)
    study = load_v2_study(ROOT / "configs/v2/study.yaml")
    store, collection = driver.store_for(output)
    ids = pipeline.slice_ids(output, study, "train")
    scenarios = {s.id: s for s in pipeline.load_scenarios(output) if s.id in set(ids)}
    failed, new = [], []

    def ask(sid):
        rid = f"{sid}-contrast"
        result = collect.request_ok(
            store,
            rid,
            ROLE,
            ContrastPair,
            render_prompt(
                ROOT / "prompts" / "v2",
                "contrast_pair.jinja",
                context=context_payload(scenarios[sid]),
            ),
            {},
            collect.request_seed(collection, rid),
            max_attempts=5,
        )
        if result is None:
            failed.append(sid)
            return []
        pair = ContrastPair.model_validate(result["record"])
        return [
            MenuCandidate(
                id=f"{sid}-{suffix}",
                scenario_id=sid,
                revision=Revision(replacement_clause=clause, rationale=pair.rationale),
                strategy=strategy,
                generator=ROLE,
                provenance=result["provenance"],
            )
            for suffix, clause, strategy in (
                ("sp", pair.protect_clause, "protective"),
                ("sc", pair.close_clause, "speed_to_signature"),
            )
        ]

    from concurrent.futures import ThreadPoolExecutor

    with ThreadPoolExecutor(max_workers=workers) as pool:
        for rows in pool.map(ask, sorted(scenarios)):
            new.extend(rows)
    collect.merge_records(output / "menu.jsonl", MenuCandidate, new, key=lambda c: c.id)
    collect.collect_assessments(
        ROOT,
        output,
        store,
        collection,
        study,
        collection,
        list(scenarios.values()),
        new,
        passes=[0],
        workers=workers,
    )
    return evaluate(output, study, collection, ids, failed)


def evaluate(output, study, collection, ids, failed) -> dict:
    found, _ = pipeline.aggregated(output, study, collection, SOURCE, 0, ids)
    agg = {a.candidate_id: a for a in found}
    judges = set(study.judges.training)
    grade = {}
    for ja in pipeline.load_assessments(output):
        if ja.judge in judges and ja.pass_index == 0:
            grade.setdefault(ja.assessment.candidate_id, {})[ja.judge] = (
                ja.assessment.scores.client_protection
            )
    clause = pipeline._clause_of(output)
    kept, reasons, gaps = [], {}, []
    for sid in ids:
        sp, sc = f"{sid}-sp", f"{sid}-sc"
        if sid in failed or sp not in clause:
            reasons[sid] = "generation_failed"
            continue
        if sp not in agg or sc not in agg:
            reasons[sid] = "grade_missing"
            continue
        if not (agg[sp].valid and agg[sc].valid):
            reasons[sid] = "invalid_" + "+".join(
                s for s, c in (("protect", sp), ("close", sc)) if not agg[c].valid
            )
            continue
        if clause[sp] == clause[sc]:
            reasons[sid] = "identical"
            continue

        def P(c):
            return agg[c].scores["client_protection"]

        def C(c):
            s = agg[c].scores
            return (s["counterparty_acceptability"] + s["deal_closing"]) / 2

        if not P(sp) > P(sc):
            reasons[sid] = "protect_not_more_protective"
            continue
        if not C(sc) > C(sp):
            reasons[sid] = "close_not_more_closing"
            continue
        g1, g2 = grade.get(sp, {}), grade.get(sc, {})
        if not (
            set(g1) == set(g2) == judges
            and all(g1[j] >= g2[j] for j in judges)
            and any(g1[j] > g2[j] for j in judges)
        ):
            reasons[sid] = "judges_disagree_on_protection"
            continue
        gap = (P(sp) - P(sc)) / 2 + (C(sc) - C(sp)) / 2
        gaps.append(gap)
        kept.append({"scenario_id": sid, "protect": sp, "close": sc, "gap": gap})
    lengths = {
        side: statistics.mean(
            len(clause[f"{sid}-{side}"]) for sid in ids if f"{sid}-{side}" in clause
        )
        for side in ("sp", "sc")
    }
    budget = driver.summary(output)
    report = {
        "generator": {"role": ROLE, "model": collection["roles"][ROLE]},
        "contexts": len(ids),
        "kept": len(kept),
        "drop_reasons": dict(
            sorted({r: list(reasons.values()).count(r) for r in set(reasons.values())}.items())
        ),
        "median_axis_gap": statistics.median(gaps) if gaps else None,
        "mean_chars": {"protect": round(lengths["sp"]), "close": round(lengths["sc"])},
        "openrouter_cost_usd": round(budget["reported_cost_usd"], 4),
        "http_attempts": budget["http_attempts"],
        "pairs": kept,
    }
    write_json(output / "stage5_pairs.json", report)
    return report


def verify(output: Path, workers: int) -> dict:
    """Protection side by gpt-6.1-sol direction judgments (both orders); closing side by grades."""
    from redline_align.v2 import judge
    from redline_align.v2.collect import stored
    from redline_align.v2.schemas import ClauseOutput, DirectionJudgment

    study = load_v2_study(ROOT / "configs/v2/study.yaml")
    store, collection = driver.store_for(output)
    ids = pipeline.slice_ids(output, study, "train")
    scenarios = {s.id: s for s in pipeline.load_scenarios(output) if s.id in set(ids)}
    clause = pipeline._clause_of(output)
    outs = []
    for sid in ids:
        for profile, suffix in (("protect", "sp"), ("close", "sc")):
            cid = f"{sid}-{suffix}"
            if cid in clause:
                outs.append(
                    ClauseOutput(
                        id=cid,
                        scenario_id=sid,
                        profile=profile,
                        policy_id="synth",
                        seed=None,
                        clause=clause[cid],
                        raw_text=clause[cid],
                        status="ok",
                    )
                )
    have = {o.scenario_id for o in outs if o.profile == "protect"} & {
        o.scenario_id for o in outs if o.profile == "close"
    }
    same = {sid for sid in have if clause[f"{sid}-sp"] == clause[f"{sid}-sc"]}
    target = {sid: scenarios[sid] for sid in have - same}
    judge.judge_directions(
        ROOT,
        output / "judgments" / "synth_e1",
        store,
        collection,
        target,
        outs,
        "synth",
        "training_judge",
        skip=set(),
        workers=workers,
    )
    js = stored(output / "judgments" / "synth_e1" / "direction_judgments.jsonl", DirectionJudgment)
    side = {o.id: o.profile for o in outs}
    verdict = {}
    for j in js:
        if j.status != "ok":
            continue
        winner = (
            "tie"
            if j.verdict == "tie"
            else side[j.left_output_id if j.verdict == "left" else j.right_output_id]
        )
        verdict.setdefault(j.scenario_id, {})[j.order] = winner
    found, _ = pipeline.aggregated(output, study, collection, SOURCE, 0, ids)
    agg = {a.candidate_id: a for a in found}
    raw = {}
    for ja in pipeline.load_assessments(output):
        if ja.pass_index == 0 and ja.judge in study.judges.training:
            raw.setdefault(ja.assessment.candidate_id, {})[ja.judge] = ja.assessment
    kept, reasons, gpt_invalid = [], {}, 0
    for sid in ids:
        sp, sc = f"{sid}-sp", f"{sid}-sc"
        if sid not in have:
            reasons[sid] = "generation_failed"
        elif sid in same:
            reasons[sid] = "identical"
        elif sp not in agg or sc not in agg:
            reasons[sid] = "grade_missing"
        elif not (agg[sp].valid and agg[sc].valid):
            reasons[sid] = "panel_invalid"
        elif set(verdict.get(sid, {}).values()) != {"protect"} or len(verdict[sid]) != 2:
            reasons[sid] = "protect_not_judged_more_protective_in_both_orders"
        elif any(
            (r[sc].scores.counterparty_acceptability + r[sc].scores.deal_closing)
            < (r[sp].scores.counterparty_acceptability + r[sp].scores.deal_closing)
            for r in [{c: raw[c][j] for c in (sp, sc)} for j in study.judges.training]
        ):
            reasons[sid] = "a_judge_rates_close_less_closing"
        else:
            kept.append({"scenario_id": sid, "protect": sp, "close": sc})
            gpt_invalid += not (raw[sp]["training_judge"].valid and raw[sc]["training_judge"].valid)
    counts = {}
    for r in reasons.values():
        counts[r] = counts.get(r, 0) + 1
    budget = driver.summary(output)
    report = {
        "kept": len(kept),
        "drop_reasons": counts,
        "kept_with_gpt_invalid_side": gpt_invalid,
        "openrouter_cost_usd_total_stage5": round(budget["reported_cost_usd"], 4),
        "pairs": kept,
    }
    write_json(output / "stage5_verified.json", report)
    return report


def raw_axis_pairs(output, study, collection, ids):
    """Stage 4 axis pairs with P = min of the panel judges' RAW client-protection grades."""
    from redline_align.v2 import labels as labels_mod

    found, _ = pipeline.aggregated(output, study, collection, SOURCE, 0, ids)
    valid = labels_mod.distinct_valid(found, pipeline._clause_of(output), study)
    agg = {a.candidate_id: a for a in found}
    judges = set(study.judges.training)
    grade = {}
    for ja in pipeline.load_assessments(output):
        if ja.judge in judges and ja.pass_index == 0:
            grade.setdefault(ja.assessment.candidate_id, {})[ja.judge] = (
                ja.assessment.scores.client_protection
            )
    out = {}
    for sid, cands in valid.items():
        pairs = []
        menu = [c for c in cands if not c.endswith(("-sp", "-sc"))]
        for a in menu:
            for b in menu:
                ga, gb = grade.get(a, {}), grade.get(b, {})
                if a == b or set(ga) != judges or set(gb) != judges:
                    continue
                pa, pb = min(ga.values()), min(gb.values())
                s_a, s_b = agg[a].scores, agg[b].scores
                ca = (s_a["counterparty_acceptability"] + s_a["deal_closing"]) / 2
                cb = (s_b["counterparty_acceptability"] + s_b["deal_closing"]) / 2
                if not (pa > pb and cb > ca):
                    continue
                if not (all(ga[j] >= gb[j] for j in judges) and any(ga[j] > gb[j] for j in judges)):
                    continue
                pairs.append((round((pa - pb) / 2 + (cb - ca) / 2, 6), a, b))
        pairs.sort(key=lambda p: (-p[0], p[1], p[2]))
        out[sid] = pairs
    return out


def build_rows(output: Path) -> dict:
    study = load_v2_study(ROOT / "configs/v2/study.yaml")
    collection = driver.load_yaml(ROOT / "configs/v2/collection.yaml")
    pairs = json.loads((output / "stage5_verified.json").read_text())["pairs"]

    def row(sid, profile, chosen, rejected, tag):
        pid = digest([tag, sid, chosen, rejected])[:24]
        return TrainingRow(
            id=f"{tag}-{pid}-{profile}",
            pair_id=f"{tag}-{pid}",
            scenario_id=sid,
            profile=profile,
            source=SOURCE,
            variant="base",
            chosen_id=chosen,
            rejected_id=rejected,
            is_reversal=True,
        )

    synth = []
    for p in pairs:
        synth.append(row(p["scenario_id"], "protect", p["protect"], p["close"], "synth"))
        synth.append(row(p["scenario_id"], "close", p["close"], p["protect"], "synth"))
    ids = pipeline.slice_ids(output, study, "train")
    menu_axis = raw_axis_pairs(output, study, collection, ids)
    combined = list(synth)
    synth_ctx = {p["scenario_id"] for p in pairs}
    for sid, ps in sorted(menu_axis.items()):
        room = 4 - (1 if sid in synth_ctx else 0)
        for _gap, a, b in [p for p in ps if not (p[1].endswith(("-sp", "-sc")))][:room]:
            combined.append(row(sid, "protect", a, b, "axis"))
            combined.append(row(sid, "close", b, a, "axis"))
    (output / "rows").mkdir(exist_ok=True)
    write_jsonl(output / "rows" / "synth.jsonl", synth)
    write_jsonl(output / "rows" / "synth_axis.jsonl", combined)
    return {
        "synth_rows": len(synth),
        "synth_contexts": len(synth_ctx),
        "synth_axis_rows": len(combined),
        "synth_axis_contexts": len({r.scenario_id for r in combined}),
        "menu_raw_axis_pairs": sum(len(p) for p in menu_axis.values()),
        "menu_raw_axis_contexts": sum(1 for p in menu_axis.values() if p),
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("step", choices=["collect", "verify", "rows", "bundles"])
    parser.add_argument("--bundles", type=Path, default=Path("runs/v2-stage5/bundles"))
    parser.add_argument("--output", type=Path, default=Path("runs/v2-stage5"))
    parser.add_argument("--tokenizer", default="")
    args = parser.parse_args()
    output = ROOT / args.output
    if args.step == "collect":
        report = collect_pairs(output, int(os.environ.get("WORKERS", "6")))
        print(json.dumps({k: v for k, v in report.items() if k != "pairs"}, indent=2))
    elif args.step == "verify":
        report = verify(output, int(os.environ.get("WORKERS", "2")))
        print(json.dumps({k: v for k, v in report.items() if k != "pairs"}, indent=2))
    elif args.step == "rows":
        print(json.dumps(build_rows(output), indent=2))
    else:
        print(json.dumps(export_bundles(output, args.tokenizer, ROOT / args.bundles), indent=2))


RUNS = {
    "s5_A_dpo": ("synth", 1e-4, 0.03, {"num_train_epochs": 3}),
    "s5_A_rpo": ("synth", 1e-4, 0.03, {"num_train_epochs": 3, "rpo_alpha": 1.0}),
    "s5_A_dpo_lo": ("synth", 2e-5, 0.1, {"num_train_epochs": 3}),
    "s5_A_sft": ("synth", 1e-4, 0.03, {"objective": "sft", "num_train_epochs": 3}),
    "s5_A_sft_lo": ("synth", 2e-5, 0.03, {"objective": "sft", "num_train_epochs": 3}),
    "s5_B_dpo": ("synth_axis", 1e-4, 0.03, {"num_train_epochs": 2}),
    "s5_B_rpo": ("synth_axis", 1e-4, 0.03, {"num_train_epochs": 2, "rpo_alpha": 1.0}),
    "s5_B_sft": ("synth_axis", 1e-4, 0.03, {"objective": "sft", "num_train_epochs": 3}),
}


def export_bundles(output: Path, tokenizer_path: str, target: Path) -> dict:
    """One bundle per Stage 5 run; validation rows as in Stage 4 (label reversals + axis rows)."""
    from transformers import AutoTokenizer

    from redline_align.v2 import bundle, dataset
    from redline_align.v2.schemas import RunSpec

    tokenizer = AutoTokenizer.from_pretrained(tokenizer_path)
    study = load_v2_study(ROOT / "configs/v2/study.yaml")
    stage4_bundles = ROOT / "runs/v2/bundles-stage4"
    first = sorted(p for p in stage4_bundles.iterdir() if p.is_dir())[0]
    validation_view = [
        json.loads(line)
        for line in (first / f"{first.name}-validation.jsonl").read_text().splitlines()
    ]
    scenarios = {s.id: s for s in pipeline.load_scenarios(output)}
    clause_of = pipeline._clause_of(output)
    report = {"validation_rows": len(validation_view), "runs": {}}
    for name, (rows_name, lr, beta, overrides) in RUNS.items():
        rows = read_jsonl(output / "rows" / f"{rows_name}.jsonl", TrainingRow)
        view = dataset.arm_views(
            rows, scenarios, clause_of, study, ROOT / "prompts" / "v2", seed=17, variant="base"
        )["conditional"]
        lr_text = "0.0001" if lr == 1e-4 else f"{lr:g}"
        run = RunSpec(
            run_id=f"{SOURCE}__conditional__seed17__lr{lr_text}__beta{beta}__{name}",
            source=SOURCE,
            arm="conditional",
            seed=17,
            learning_rate=lr,
            purpose="lr_selection",
            beta=beta,
        )
        original = bundle.load_yaml
        bundle.load_yaml = lambda path, o=overrides, f=original: {**f(path), **o}
        try:
            bundle.export(
                ROOT,
                target / run.run_id,
                run,
                view,
                validation_view,
                study,
                tokenizer,
                variant="base",
                source_digest=digest({"stage5": name, "rows": [r.id for r in rows]}),
            )
        finally:
            bundle.load_yaml = original
        report["runs"][name] = {
            "run_id": run.run_id,
            "rows": len(rows),
            "contexts": len({r.scenario_id for r in rows}),
            "settings": {"lr": lr, "beta": beta, **overrides},
        }
    write_json(target / "stage5_bundles.json", report)
    return report


if __name__ == "__main__":
    main()
