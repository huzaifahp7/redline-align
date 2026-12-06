# Policy evaluation

Each training setting uses the same fixed evaluation design: 420 outputs, 480
main comparisons and 384 judge/order checks. Eight test transactions receive
both judge and order checks. We select the 30-output human sample before generation
to cover 19 transactions and the policy, profile, issue and seed categories.

All six adapters and the base receive the same target-priority prompt and greedy
decoding settings. We generate the base once per setting and reuse it across seed
comparisons. Judges see the clause and rationale under anonymous A/B labels.
A valid revision beats an invalid one; two invalid revisions tie.

## Analysis

`make reproduce` rebuilds the [results](results.md) without model calls. We resample
whole transactions, retaining both profiles and seeds. Incomplete comparisons receive
missing-outcome bounds. Calibration coverage makes all comparisons exploratory;
the larger-data follow-up also reuses the original test set.

We retain strict and completed reports separately. The original primary comparison
includes four post hoc recovered verdicts. The follow-up uses two saved-response
format recoveries for secondary/audit judgments, leaving its primary result unchanged.

## Human review

Recreate the original blinded packet with:

```bash
uv run --locked python -m redline_align.evaluation.report --mode human-packet \
  --collection runs/study-v4-recovery \
  --design runs/study-v4-recovery/evaluation-design/plan.private.json \
  --generations runs/policy-outputs-20261203 \
  --output runs/policy-human-review-20261203
```

Keep arm mappings separate during review. Record labels, reasons, confidence and
prior exposure. The [completed review](human_review.md) covers the original models.

## New evaluation

`scripts/modal_generate.py` generates the seven model outputs on L4 GPUs.
`redline_align.evaluation.runner` prepares judge inputs; `--execute` enables paid
requests. It verifies input hashes, reuses completed responses and limits each
judgment to three attempts. Use a new execution directory for a new experiment.
See [reproduction](reproduction.md) for environment setup and training commands.
