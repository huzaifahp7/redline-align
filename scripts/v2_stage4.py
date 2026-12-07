"""Stage 4: profile-contrast ("axis") pairs built from the stored dimension grades, no API calls.

    .venv-train/bin/python scripts/v2_stage4.py --output runs/v2 --tokenizer PATH \
        --bundles runs/v2/bundles-stage4

Per context, over the distinct valid candidates (GPT + Kimi panel, regime3 aggregation, pass 0):

  P(c) = aggregated client_protection (regime3 carries legal correctness = client protection
         x validity in that dimension, DESIGN 11.1)
  C(c) = mean of aggregated counterparty_acceptability and deal_closing

(a, b) is an axis pair when P(a) > P(b), C(b) > C(a), and each panel judge's own
client_protection grade of a is >= its grade of b, with at least one judge strictly greater.
Axis gap = (P(a) - P(b)) / 2 + (C(b) - C(a)) / 2 (both dimensions are on a 0-2 scale).
Protect row: chosen a, rejected b. Close row: chosen b, rejected a (a reversal by construction).

Variants (conditional arm, seed 17): s4_axis_dpo (cap 4 pairs per context, largest gap first,
lr 1e-4, beta 0.03, 2 epochs), s4_axis_rpo (same + rpo_alpha 1.0), s4_axis_top1 (1 pair per
context, 3 epochs), s4_axis_sft (SFT on the protective sides of the top 2 axis pairs for
Protect and the closing sides for Close, distinct candidates, lr 1e-4, 3 epochs),
s4_axis_sft_lo (same at lr 2e-5). Validation rows: the Stage 3 validation reversal rows plus
validation axis rows built the same way on the validation contexts (cap 4), so scoring is fast.
"""

import argparse
import json
import statistics
from collections import Counter, defaultdict
from pathlib import Path

from redline_align.artifacts import digest, write_json
from redline_align.config import load_yaml
from redline_align.v2 import bundle, dataset, labels, pipeline
from redline_align.v2.config import load_v2_study
from redline_align.v2.schemas import RunSpec, TrainingRow

ROOT = Path(__file__).resolve().parents[1]
SOURCE = "regime3_domain"
SEED = 17
VARIANTS = {
    "s4_axis_dpo": {"cap": 4, "lr": 1e-4, "settings": {}},
    "s4_axis_rpo": {"cap": 4, "lr": 1e-4, "settings": {"rpo_alpha": 1.0}},
    "s4_axis_top1": {"cap": 1, "lr": 1e-4, "settings": {"num_train_epochs": 3}},
    "s4_axis_sft": {
        "sft": 2,
        "lr": 1e-4,
        "settings": {"objective": "sft", "num_train_epochs": 3},
    },
    "s4_axis_sft_lo": {
        "sft": 2,
        "lr": 2e-5,
        "settings": {"objective": "sft", "num_train_epochs": 3},
    },
}


def axis_pairs(output, study, collection, ids):
    """Per context, axis pairs (a protective, b closing, gap), largest gap first."""
    found, _ = pipeline.aggregated(output, study, collection, SOURCE, 0, ids)
    valid = labels.distinct_valid(found, pipeline._clause_of(output), study)
    agg = {a.candidate_id: a for a in found}
    judges = set(study.judges.training)
    grade = defaultdict(dict)
    for ja in pipeline.load_assessments(output):
        if ja.judge in judges and ja.pass_index == 0:
            grade[ja.assessment.candidate_id][ja.judge] = ja.assessment.scores.client_protection
    out = {}
    for sid, cands in valid.items():
        pairs = []
        for a in cands:
            for b in cands:
                if a == b:
                    continue
                pa, pb = agg[a].scores["client_protection"], agg[b].scores["client_protection"]
                ca = (
                    agg[a].scores["counterparty_acceptability"] + agg[a].scores["deal_closing"]
                ) / 2
                cb = (
                    agg[b].scores["counterparty_acceptability"] + agg[b].scores["deal_closing"]
                ) / 2
                if not (pa > pb and cb > ca):
                    continue
                ga, gb = grade.get(a, {}), grade.get(b, {})
                if set(ga) != judges or set(gb) != judges:
                    continue
                if not all(ga[j] >= gb[j] for j in judges) or not any(
                    ga[j] > gb[j] for j in judges
                ):
                    continue
                pairs.append((round((pa - pb) / 2 + (cb - ca) / 2, 6), a, b))
        pairs.sort(key=lambda p: (-p[0], p[1], p[2]))
        out[sid] = pairs
    return out


def dpo_rows(pairs, cap):
    rows = []
    for sid, ps in sorted(pairs.items()):
        for _gap, a, b in ps[:cap]:
            pid = digest([sid, a, b])[:24]
            for profile, chosen, rejected in (("protect", a, b), ("close", b, a)):
                rows.append(
                    TrainingRow(
                        id=f"axis-{pid}-{profile}",
                        pair_id=f"axis-{pid}",
                        scenario_id=sid,
                        profile=profile,
                        source=SOURCE,
                        variant="base",
                        chosen_id=chosen,
                        rejected_id=rejected,
                        is_reversal=True,
                    )
                )
    return rows


def sft_rows(pairs, top):
    """Protect targets: protective sides of the top axis pairs; Close: the closing sides."""
    rows = []
    for sid, ps in sorted(pairs.items()):
        for profile, side, other in (("protect", 1, 2), ("close", 2, 1)):
            seen = []
            for p in ps[:top]:
                if p[side] not in seen:
                    seen.append(p[side])
                    rows.append(
                        TrainingRow(
                            id=f"axis-sft-{sid}-{profile}-{len(seen)}",
                            pair_id=f"axis-sft-{sid}-{profile}-{len(seen)}",
                            scenario_id=sid,
                            profile=profile,
                            source=SOURCE,
                            variant="base",
                            chosen_id=p[side],
                            rejected_id=p[other],
                            is_reversal=False,
                        )
                    )
    return rows


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--output", type=Path, default=Path("runs/v2"))
    parser.add_argument("--tokenizer", required=True)
    parser.add_argument("--bundles", type=Path, required=True)
    parser.add_argument("--only", default="")
    args = parser.parse_args()
    from transformers import AutoTokenizer

    tokenizer = AutoTokenizer.from_pretrained(args.tokenizer)
    output = ROOT / args.output
    study = load_v2_study(ROOT / "configs/v2/study.yaml")
    collection = load_yaml(ROOT / "configs/v2/collection.yaml")
    scenarios = {s.id: s for s in pipeline.load_scenarios(output)}
    clause_of = pipeline._clause_of(output)
    prompt_dir = ROOT / "prompts" / "v2"
    train_ids = pipeline.slice_ids(output, study, "train")
    val_ids = pipeline.slice_ids(output, study, "validation")
    train_pairs = axis_pairs(output, study, collection, train_ids)
    val_pairs = axis_pairs(output, study, collection, val_ids)

    def view(rows):
        return dataset.arm_views(
            rows, scenarios, clause_of, study, prompt_dir, seed=SEED, variant="base"
        )["conditional"]

    # Validation: Stage 3's reversal rows (every labelled validation reversal) + axis rows.
    val_labels, val_rev = pipeline._read_split(output, SOURCE, "validation")
    assignments = pipeline.load_splits(output)
    big = study.model_copy(
        update={"labels": study.labels.model_copy(update={"max_pairs_per_context_profile": 10_000})}
    )
    rev_rows = [
        r
        for r in dataset.build_rows(val_labels, val_rev, assignments, big, split="validation")
        if r.is_reversal
    ]
    axis_val = dpo_rows(val_pairs, 4)
    validation_view = [
        {**row, "is_reversal": True, "row_set": kind}
        for kind, rows in (("label_reversal", rev_rows), ("axis", axis_val))
        for row in view(rows)
    ]
    counts = Counter(len(p) for p in train_pairs.values())
    gaps = [p[0] for ps in train_pairs.values() for p in ps]
    report = {
        "dimension_mapping": {
            "P": "client_protection (regime3, carries legal correctness = protection x validity)",
            "C": "mean(counterparty_acceptability, deal_closing)",
        },
        "train_contexts": len(train_ids),
        "train_contexts_with_axis_pair": sum(1 for p in train_pairs.values() if p),
        "axis_pairs_per_context": dict(sorted(counts.items())),
        "median_axis_gap": statistics.median(gaps) if gaps else None,
        "train_axis_pairs": len(gaps),
        "validation_contexts_with_axis_pair": sum(1 for p in val_pairs.values() if p),
        "validation_rows": {"label_reversal": len(rev_rows), "axis": len(axis_val)},
        "variants": {},
    }
    base_settings = load_yaml(ROOT / "configs/training.yaml")
    only = set(filter(None, args.only.split(",")))
    for name, spec in VARIANTS.items():
        if only and name not in only:
            continue
        rows = (
            sft_rows(train_pairs, spec["sft"])
            if "sft" in spec
            else dpo_rows(train_pairs, spec["cap"])
        )
        overrides = spec["settings"]
        lr_text = "0.0001" if spec["lr"] == 1e-4 else f"{spec['lr']:g}"
        run = RunSpec(
            run_id=f"{SOURCE}__conditional__seed{SEED}__lr{lr_text}__beta0.03__{name}",
            source=SOURCE,
            arm="conditional",
            seed=SEED,
            learning_rate=spec["lr"],
            purpose="lr_selection",
            beta=0.03,
        )
        original = bundle.load_yaml
        bundle.load_yaml = lambda path, o=overrides, f=original: {**f(path), **o}
        try:
            bundle.export(
                ROOT,
                ROOT / args.bundles / run.run_id,
                run,
                view(rows),
                validation_view,
                study,
                tokenizer,
                variant="base",
                source_digest=digest({"stage4": name, "rows": [r.id for r in rows]}),
            )
        finally:
            bundle.load_yaml = original
        settings = {**base_settings, **overrides}
        batch = settings["per_device_train_batch_size"] * settings["gradient_accumulation_steps"]
        report["variants"][name] = {
            "run_id": run.run_id,
            "rows": len(rows),
            "contexts": len({r.scenario_id for r in rows}),
            "epochs": settings["num_train_epochs"],
            "approx_steps": -(-len(rows) // batch) * settings["num_train_epochs"],
            "learning_rate": spec["lr"],
            "settings": overrides,
        }
    write_json(ROOT / args.bundles / "stage4_bundles.json", report)
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
