"""Stage 3: data-efficiency variants on the 100 + 40 context slice (regime3_domain, conditional).

    .venv-train/bin/python scripts/v2_stage3.py --output runs/v2 --tokenizer PATH \
        --bundles runs/v2/bundles-stage3

Builds one bundle per variant from the labels label_split wrote for the current slice:

  s3_ref       DPO, cap 4 pairs per context and profile, reversals first, 2 epochs
  s3_rpo       ref + SFT term on the chosen clause (DPOConfig rpo_alpha=1.0)
  s3_robust    ref + noise-robust DPO (loss_type="robust", label_smoothing=0.2)
  s3_allpairs  cap 8, 1 epoch (about the ref step count, more distinct pairs)
  s3_clean     cap 8, then only pairs whose label strength (regime3 score gap) is at least the
               median strength of the cap-4 rows; 2 epochs

Every variant uses lr 1e-4, beta 0.03, seed 17. Validation rows are ALL labelled validation pairs
of the slice (no cap), with is_reversal set, so the reward gate's reversal n is as large as the
labels allow. Variant settings (loss_type, label_smoothing, rpo_alpha, num_train_epochs) are
written into each bundle's training.json; v2/train.py applies them.
"""

import argparse
import json
import statistics
from pathlib import Path

from redline_align.artifacts import digest, write_json
from redline_align.config import load_yaml
from redline_align.v2 import bundle, dataset, pipeline
from redline_align.v2.config import load_v2_study
from redline_align.v2.schemas import RunSpec

ROOT = Path(__file__).resolve().parents[1]
SOURCE = "regime3_domain"
LR, BETA, SEED = 1e-4, 0.03, 17
VARIANTS = {
    "s3_ref": {"cap": 4, "settings": {}},
    "s3_rpo": {"cap": 4, "settings": {"rpo_alpha": 1.0}},
    "s3_robust": {"cap": 4, "settings": {"loss_type": "robust", "label_smoothing": 0.2}},
    "s3_allpairs": {"cap": 8, "settings": {"num_train_epochs": 1}},
    "s3_clean": {"cap": 8, "settings": {}, "clean": True},
    "s3_sft": {"cap": 4, "settings": {"objective": "sft", "num_train_epochs": 3}, "sft": True},
    "s3_sft_ties": {
        "cap": 4,
        "settings": {"objective": "sft", "num_train_epochs": 3},
        "sft": True,
        "ties": True,
    },
}


def sft_rows(output, study, collection, train_ids, train_labels, *, ties=False):
    """Per context and profile, one row whose chosen side is the top-utility valid candidate.

    Utility is the profile-weighted regime3 grade (labels.utility) of the aggregated GPT + Kimi
    grades; valid = distinct valid candidates as for labels. A tie for the top skips the
    context-profile unless labelled-pair wins break it. The rejected side (the lowest-utility
    candidate) only keeps the bundle
    format; SFT trains on prompt + chosen alone.
    """
    from redline_align.v2 import labels
    from redline_align.v2.schemas import TrainingRow

    found, _incomplete = pipeline.aggregated(output, study, collection, SOURCE, 0, train_ids)
    valid = labels.distinct_valid(found, pipeline._clause_of(output), study)
    by_id = {a.candidate_id: a for a in found}
    wins = {}
    for lab in train_labels:
        key = (lab.scenario_id, lab.profile, lab.winner_id)
        wins[key] = wins.get(key, 0) + 1
    rows, skipped = [], 0
    for sid in sorted(valid):
        tops = {}
        for profile in sorted(study.profiles):
            weights = study.profiles[profile].weights
            ranked = sorted(
                (
                    (
                        labels.utility(by_id[c].scores, weights),
                        wins.get((sid, profile, c), 0),
                        c,
                    )
                    for c in valid[sid]
                ),
                key=lambda r: (-r[0], -r[1], r[2]),
            )
            if len(ranked) < 2:
                tops[profile] = None
                continue
            if ties:
                best = [r for r in ranked if r[0] == ranked[0][0]][:2]  # cap 2, wins then id
                tops[profile] = ([r[2] for r in best], ranked[-1][2])
            elif ranked[0][:2] == ranked[1][:2]:
                tops[profile] = None
            else:
                tops[profile] = ([ranked[0][2]], ranked[-1][2])
        protect, close = tops.get("protect"), tops.get("close")
        if ties and protect and close and len(protect[0]) == len(close[0]) == 1:
            if protect[0] == close[0]:  # one shared top for both profiles: no profile signal
                skipped += 2
                continue
        for profile, top in sorted(tops.items()):
            if top is None:
                skipped += 1
                continue
            chosen, rejected = top
            for n, cid in enumerate(chosen):
                rows.append(
                    TrainingRow(
                        id=f"sft-{sid}-{profile}-{n}",
                        pair_id=f"sft-{sid}-{profile}-{n}",
                        scenario_id=sid,
                        profile=profile,
                        source=SOURCE,
                        variant="base",
                        chosen_id=cid,
                        rejected_id=rejected if rejected != cid else top[1],
                        is_reversal=False,
                    )
                )
    return rows, skipped


def with_cap(study, cap):
    return study.model_copy(
        update={"labels": study.labels.model_copy(update={"max_pairs_per_context_profile": cap})}
    )


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--output", type=Path, default=Path("runs/v2"))
    parser.add_argument("--tokenizer", required=True)
    parser.add_argument("--bundles", type=Path, required=True)
    parser.add_argument("--only", default="", help="comma-separated variant names")
    args = parser.parse_args()
    from transformers import AutoTokenizer

    tokenizer = AutoTokenizer.from_pretrained(args.tokenizer)
    output = ROOT / args.output
    study = load_v2_study(ROOT / "configs/v2/study.yaml")
    collection = load_yaml(ROOT / "configs/v2/collection.yaml")
    assignments = pipeline.load_splits(output)
    scenarios = {s.id: s for s in pipeline.load_scenarios(output)}
    clause_of = pipeline._clause_of(output)
    prompt_dir = ROOT / "prompts" / "v2"
    train_labels, train_rev = pipeline._read_split(output, SOURCE, "train")
    val_labels, val_rev = pipeline._read_split(output, SOURCE, "validation")
    strength = {(lab.pair_id, lab.profile): lab.strength for lab in train_labels}
    rev_strength = {}
    for lab in train_labels:
        rev_strength[lab.pair_id] = min(rev_strength.get(lab.pair_id, lab.strength), lab.strength)

    def rows_for(cap, labels, reversals, split):
        return dataset.build_rows(labels, reversals, assignments, with_cap(study, cap), split=split)

    def row_strength(row):
        if row.is_reversal:
            return rev_strength[row.pair_id]
        return strength[(row.pair_id, row.profile)]

    ref_rows = rows_for(4, train_labels, train_rev, "train")
    # Separate medians: a reversal's strength is the weaker of its two labels, so one shared
    # median would drop every reversal (Stage 3 build, 2026-12-06).
    threshold = {
        flag: statistics.median(row_strength(r) for r in ref_rows if r.is_reversal == flag)
        for flag in (True, False)
    }
    validation = rows_for(10_000, val_labels, val_rev, "validation")  # every labelled pair
    reversal = {row.id: row.is_reversal for row in validation}

    def view(rows):
        return dataset.arm_views(
            rows, scenarios, clause_of, study, prompt_dir, seed=SEED, variant="base"
        )["conditional"]

    validation_view = [{**row, "is_reversal": reversal[row["row_id"]]} for row in view(validation)]
    base_settings = load_yaml(ROOT / "configs/training.yaml")
    report = {
        "train_contexts": len({r.scenario_id for r in ref_rows}),
        "validation_rows": len(validation_view),
        "validation_reversal_rows": sum(r["is_reversal"] for r in validation_view),
        "clean_strength_threshold": {
            "reversal": threshold[True],
            "non_reversal": threshold[False],
        },
        "variants": {},
    }
    only = set(filter(None, args.only.split(",")))
    for name, spec in VARIANTS.items():
        if only and name not in only:
            continue
        skipped = None
        if spec.get("sft"):
            train_ids = sorted({lab.scenario_id for lab in train_labels})
            rows, skipped = sft_rows(
                output, study, collection, train_ids, train_labels, ties=spec.get("ties", False)
            )
        else:
            rows = rows_for(spec["cap"], train_labels, train_rev, "train")
        if spec.get("clean"):
            rows = [r for r in rows if row_strength(r) >= threshold[r.is_reversal]]
        overrides = spec["settings"]
        run = RunSpec(
            run_id=f"{SOURCE}__conditional__seed{SEED}__lr0.0001__beta{BETA}__{name}",
            source=SOURCE,
            arm="conditional",
            seed=SEED,
            learning_rate=LR,
            purpose="lr_selection",
            beta=BETA,
        )
        # bundle.export reads configs/training.yaml; the variant's settings are layered on top.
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
                source_digest=digest({"stage3": name, "rows": [r.id for r in rows]}),
            )
        finally:
            bundle.load_yaml = original
        settings = {**base_settings, **overrides}
        steps = (
            -(
                -len(rows)
                // (
                    settings["per_device_train_batch_size"]
                    * settings["gradient_accumulation_steps"]
                )
            )
            * settings["num_train_epochs"]
        )
        report["variants"][name] = {
            "run_id": run.run_id,
            "rows": len(rows),
            "reversal_rows": sum(r.is_reversal for r in rows),
            "contexts": len({r.scenario_id for r in rows}),
            "epochs": settings["num_train_epochs"],
            "approx_steps": steps,
            "settings": overrides,
            "sft_skipped_context_profiles": skipped,
        }
    write_json(ROOT / args.bundles / "stage3_bundles.json", report)
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
