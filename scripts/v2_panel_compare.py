"""Offline panel comparison on stored grades (no API calls).

    .venv/bin/python scripts/v2_panel_compare.py runs/v2 [runs/v2-judge-d]

1. Slice (train + validation): labels with GPT + Kimi vs GPT + Kimi + GLM, one pass:
   pair labels, reversal pairs, reversals per context, contexts with a reversal, and the share
   of two-judge labels whose winner is unchanged under three judges.
2. Pilot (20 first-round contexts): one-pass labels from pass 0 checked against pass 1 for the
   panels GPT+Kimi, GPT+Kimi+GLM and, if a second output with training_judge_d grades is given,
   GPT+Kimi+D; plus each extra judge's validity rate, mean grades and pass-to-pass consistency.
"""

import json
import statistics
import sys
from collections import defaultdict
from pathlib import Path

from redline_align.artifacts import read_jsonl
from redline_align.config import load_yaml
from redline_align.v2 import gates, labels, pipeline
from redline_align.v2.config import load_v2_study
from redline_align.v2.schemas import JudgeAssessment

ROOT = Path(__file__).resolve().parents[1]
GK = ["training_judge", "training_judge_b"]


def with_panel(study, panel):
    return study.model_copy(update={"judges": study.judges.model_copy(update={"training": panel})})


def use_grades(grades):
    pipeline.load_assessments = lambda output: grades


def reversal_pairs(labs):
    win = defaultdict(dict)
    for lab in labs:
        win[lab.pair_id][lab.profile] = lab.winner_id
    return {p for p, w in win.items() if len(w) == 2 and w["protect"] != w["close"]}


def label(output, study, collection, source, ids, passes):
    _, menu = pipeline._subset(output, ids)
    graded = [pipeline._graded(output, study, collection, source, p, ids) for p in passes]
    return labels.grade_labels(
        graded,
        pipeline._clause_of(output),
        study,
        source,
        "base",
        candidate_ids=[m.id for m in menu],
    )


def judge_profile(grades, judge):
    rows = defaultdict(dict)
    for g in grades:
        if g.judge == judge:
            rows[g.pass_index][g.assessment.candidate_id] = g.assessment
    p0, p1 = rows.get(0, {}), rows.get(1, {})
    every = list(p0.values()) + list(p1.values())
    same = sum(p0[c].scores == p1[c].scores for c in p0 if c in p1)
    dims = defaultdict(list)
    for a in every:
        for d, v in a.scores.model_dump().items():
            dims[d].append(v)
    return {
        "n": len(every),
        "valid": round(sum(a.valid for a in every) / len(every), 3) if every else None,
        "mean_grades": {d: round(statistics.mean(v), 2) for d, v in sorted(dims.items())},
        "identical_across_passes": f"{same}/{sum(c in p1 for c in p0)}",
    }


def main() -> None:
    output = ROOT / sys.argv[1]
    extra = ROOT / sys.argv[2] if len(sys.argv) > 2 else None
    study = load_v2_study(ROOT / "configs/v2/study.yaml")
    collection = load_yaml(ROOT / "configs/v2/collection.yaml")
    # training_judge_d is defined by scripts/v2_extra_judges.py, not in collection.yaml.
    collection["roles"].setdefault("training_judge_d", "mistralai/mistral-small-2603")
    grades = read_jsonl(output / "assessments.jsonl", JudgeAssessment)
    report = {"slice": {}, "pilot": {}, "judges": {}}
    ids = pipeline.slice_ids(output, study, "train") + pipeline.slice_ids(
        output, study, "validation"
    )
    use_grades(grades)
    for source in ("regime3_domain", "regime1_min"):
        two = label(output, with_panel(study, GK), collection, source, ids, [0])
        three = label(
            output, with_panel(study, [*GK, "training_judge_c"]), collection, source, ids, [0]
        )
        out = {}
        for name, labs in (("gpt_kimi", two), ("gpt_kimi_glm", three)):
            rev = reversal_pairs(labs)
            ctx = {lab.scenario_id for lab in labs if lab.pair_id in rev}
            out[name] = {
                "pair_labels": len(labs),
                "reversal_pairs": len(rev),
                "reversals_per_context": round(len(rev) / len(ids), 3),
                "contexts_with_reversal": f"{len(ctx)}/{len(ids)}",
            }
        same, total = labels.agreement(two, three)
        out["two_judge_labels_same_winner_under_three"] = f"{same}/{total} = {same / total:.3f}"
        report["slice"][source] = out
    pilot_ids = json.loads((output / "pilot" / "regime3_domain.json").read_text())[
        "first_context_ids"
    ]
    panels = {"gpt_kimi": (GK, grades), "gpt_kimi_glm": ([*GK, "training_judge_c"], grades)}
    if extra:
        d = read_jsonl(extra / "assessments.jsonl", JudgeAssessment)
        panels["gpt_kimi_mistral_small"] = ([*GK, "training_judge_d"], grades + d)
        report["judges"]["training_judge_d"] = judge_profile(d, "training_judge_d")
    report["judges"]["training_judge_c"] = judge_profile(grades, "training_judge_c")
    for source in ("regime3_domain", "regime1_min"):
        for name, (panel, pool) in panels.items():
            use_grades(pool)
            st = with_panel(study, panel)
            labs = label(output, st, collection, source, pilot_ids, [0])
            check = label(output, st, collection, source, pilot_ids, [1])
            agree, total = labels.agreement(labs, check)
            rev = reversal_pairs(labs)
            ra, rt = labels.agreement([x for x in labs if x.pair_id in rev], check)
            r = gates.evaluate_pilot(labs, len(pilot_ids), agree, total, st, source=source)
            report["pilot"][f"{source}/{name}"] = {
                "g1": round(r.g1_rate, 3),
                "g1_reversal_labels": f"{ra}/{rt} = {ra / rt:.3f}" if rt else None,
                "reversals_per_context": r.reversals_per_context,
                "share_contexts_with_reversal": r.share_contexts_with_reversal,
                "g2_pass": r.g2_pass,
            }
    (output / "results").mkdir(exist_ok=True)
    (output / "results" / "panel_compare.json").write_text(json.dumps(report, indent=2))
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
