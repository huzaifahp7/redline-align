"""Offline direction audit (no API, no GPU): do the labels, prompts and judging share one axis?

.venv/bin/python scripts/v2_audit_direction.py --output runs/v2
"""

import argparse
import json
import statistics
from collections import defaultdict
from pathlib import Path

from redline_align.artifacts import read_jsonl
from redline_align.config import load_yaml
from redline_align.v2 import dataset, labels, pipeline
from redline_align.v2.collect import stored
from redline_align.v2.config import load_v2_study
from redline_align.v2.schemas import ClauseOutput, DirectionJudgment

ROOT = Path(__file__).resolve().parents[1]
SOURCE = "regime3_domain"


def ranks(values):
    order = sorted(range(len(values)), key=lambda i: values[i])
    r = [0.0] * len(values)
    i = 0
    while i < len(order):
        j = i
        while j + 1 < len(order) and values[order[j + 1]] == values[order[i]]:
            j += 1
        for k in range(i, j + 1):
            r[order[k]] = (i + j) / 2
        i = j + 1
    return r


def spearman(x, y):
    rx, ry = ranks(x), ranks(y)
    mx, my = statistics.mean(rx), statistics.mean(ry)
    num = sum((a - mx) * (b - my) for a, b in zip(rx, ry, strict=True))
    den = (sum((a - mx) ** 2 for a in rx) * sum((b - my) ** 2 for b in ry)) ** 0.5
    return num / den if den else None


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", type=Path, default=Path("runs/v2"))
    parser.add_argument("--policy", default="")
    args = parser.parse_args()
    output = ROOT / args.output
    study = load_v2_study(ROOT / "configs/v2/study.yaml")
    collection = load_yaml(ROOT / "configs/v2/collection.yaml")
    train_ids = pipeline.slice_ids(output, study, "train")
    found, _ = pipeline.aggregated(output, study, collection, SOURCE, 0, train_ids)
    agg = {a.candidate_id: a for a in found}

    def P(c):
        return agg[c].scores["client_protection"]

    def C(c):
        return (agg[c].scores["counterparty_acceptability"] + agg[c].scores["deal_closing"]) / 2

    report = {"weights": {p: study.profiles[p].weights for p in study.profiles}}
    # 1. label direction on the Stage 3 cap-4 training rows
    tl, tr = pipeline._read_split(output, SOURCE, "train")
    rows = dataset.build_rows(tl, tr, pipeline.load_splits(output), study, split="train")
    table = {}
    for profile in ("protect", "close"):
        for rev in (True, False):
            sel = [r for r in rows if r.profile == profile and r.is_reversal == rev]
            n = len(sel)
            if not n:
                continue
            table[f"{profile}/{'reversal' if rev else 'other'}"] = {
                "n": n,
                "chosen_higher_P": round(
                    sum(P(r.chosen_id) > P(r.rejected_id) for r in sel) / n, 3
                ),
                "chosen_lower_P": round(sum(P(r.chosen_id) < P(r.rejected_id) for r in sel) / n, 3),
                "chosen_higher_C": round(
                    sum(C(r.chosen_id) > C(r.rejected_id) for r in sel) / n, 3
                ),
                "chosen_lower_C": round(sum(C(r.chosen_id) < C(r.rejected_id) for r in sel) / n, 3),
            }
    report["label_direction"] = table
    # 2. P-C correlation within context; same top candidate for both profiles
    valid = labels.distinct_valid(found, pipeline._clause_of(output), study)
    rhos, same_top, n_ctx = [], 0, 0
    for cands in valid.values():
        if len(cands) < 3:
            continue
        rho = spearman([P(c) for c in cands], [C(c) for c in cands])
        if rho is not None:
            rhos.append(rho)
        tops = {}
        for profile in ("protect", "close"):
            w = study.profiles[profile].weights
            u = {c: labels.utility(agg[c].scores, w) for c in cands}
            best = max(u.values())
            tops[profile] = {c for c in cands if u[c] == best}
        n_ctx += 1
        same_top += bool(tops["protect"] & tops["close"])
    report["P_C_spearman_within_context"] = {
        "mean": round(statistics.mean(rhos), 3),
        "median": round(statistics.median(rhos), 3),
        "n_contexts": len(rhos),
    }
    report["top_utility_shared_by_both_profiles"] = f"{same_top}/{n_ctx}"
    # 5. invalidity vs raw protection grade, per GPT
    raw = defaultdict(dict)
    for ja in pipeline.load_assessments(output):
        if ja.pass_index == 0 and ja.assessment.candidate_id in agg:
            raw[ja.judge][ja.assessment.candidate_id] = ja.assessment
    gpt = raw["training_judge"]
    by_grade = defaultdict(list)
    for a in gpt.values():
        by_grade[a.scores.client_protection].append(not a.valid)
    report["gpt_invalid_share_by_raw_client_protection"] = {
        g: f"{sum(v)}/{len(v)} = {sum(v) / len(v):.3f}" for g, v in sorted(by_grade.items())
    }
    # 3. prompt texts
    report["profile_text"] = {p: study.profile_description(p, "base") for p in study.profiles}
    print(json.dumps(report, indent=2))
    # 4. losses of a policy on validation
    if args.policy:
        outs = read_jsonl(output / "generations" / f"{args.policy}__validation.jsonl", ClauseOutput)
        base = read_jsonl(output / "generations" / "base__validation.jsonl", ClauseOutput)
        js = stored(
            output / "judgments" / "validation_e1" / args.policy / "direction_judgments.jsonl",
            DirectionJudgment,
        )
        bj = stored(
            output / "judgments" / "validation_e1" / "base" / "direction_judgments.jsonl",
            DirectionJudgment,
        )
        d = {(o.scenario_id, o.profile): o for o in outs}
        b = {(o.scenario_id, o.profile): o for o in base}
        by_id = {o.id: o for o in outs + base}
        lost = defaultdict(dict)
        for j in js:
            if j.status == "ok" and j.left_output_id in by_id:
                protect_side = "left" if by_id[j.left_output_id].profile == "protect" else "right"
                lost[j.scenario_id][j.order] = (
                    "protect"
                    if j.verdict == protect_side
                    else "tie"
                    if j.verdict == "tie"
                    else "close"
                )
        bverd = defaultdict(dict)
        for j in bj:
            if j.status == "ok" and j.left_output_id in by_id:
                protect_side = "left" if by_id[j.left_output_id].profile == "protect" else "right"
                bverd[j.scenario_id][j.order] = (
                    "protect"
                    if j.verdict == protect_side
                    else "tie"
                    if j.verdict == "tie"
                    else "close"
                )
        shown = 0
        for sid, v in sorted(lost.items()):
            if set(v.values()) == {"close"} and shown < 3:
                shown += 1
                print(
                    "=" * 30, sid, "policy verdicts", v, "base verdicts", dict(bverd.get(sid, {}))
                )
                for who, src in (("BASE", b), ("POLICY", d)):
                    for prof in ("protect", "close"):
                        print(f"{who} {prof}: {src[(sid, prof)].clause[:600]!r}")


if __name__ == "__main__":
    main()
