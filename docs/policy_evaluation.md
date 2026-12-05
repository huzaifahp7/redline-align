# Policy evaluation

The prospective design fixes 420 outputs, 480 original comparisons, 384 judge/order
audit tasks and a 30-output human sample. Eight test transactions receive the
judge/order audit. The human sample covers 19 transactions and marginal
arm/profile/issue/seed categories. It was selected before generation as a coverage
sample, without using response content.

All six adapters and the base receive the same target-priority prompt and greedy
decoding settings. The base is generated once and reused across seed comparisons.
The evaluator sees the clause and rationale with anonymous A/B labels. One valid
revision beats an invalid revision; two invalid revisions tie. Original judgments
stay separate from reversed-order and second-judge assessments.

The completed original run has 847 usable judgments and 17 missing. All 256
second-judge responses are usable. A separate extra-attempt pass and terminal-JSON
recovery complete the four originally missing primary comparisons. That analysis
has 851 usable responses, leaving six secondary-comparison and seven reversed-order
responses missing. The primary recovery is post hoc. See [results](results.md).

## Offline analysis

The commands in [reproduction](reproduction.md) regenerate both statistical reports
without paid requests. Analysis resamples whole transactions, retaining both
profiles and seeds. Incomplete grids receive missing-outcome bounds. These bounds
are distinct from sampling intervals. The calibration shortfall makes all study
comparisons exploratory.

The strict three-attempt records, nine-item extra-attempt selection and deterministic
format recovery remain in the original execution folder. Recovery accepts exactly
one schema-valid terminal object from a stopped response and changes no verdict
field. The historical utilities and individual receipts are preserved in the
[evidence archive](../data/study/artifacts.zip).

## Human packet

Recreate the fixed packet before consulting individual judge verdicts:

```bash
uv run --locked python -m redline_align.evaluation.report --mode human-packet \
  --collection runs/study-v4-recovery \
  --design runs/study-v4-recovery/evaluation-design/plan.private.json \
  --generations runs/policy-outputs-20261203 \
  --output runs/policy-human-review-20261203
```

Keep the private arm mapping separate. Preserve each author's original labels,
reasons, confidence and exposure declarations. See [human review](human_review.md).

## Fresh execution

The completed study needs no additional paid work. For a separately authorized
reproduction, `scripts/modal_generate.py` dispatches seven bounded L4 jobs against
the frozen training snapshot and fixed synthetic prompts. The payload excludes
credentials, original human submissions and private review mappings.

The local `redline_align.evaluation.runner` module prepares the judge inputs.
Its `--execute` flag enables paid requests. It verifies input hashes, reuses cached
responses, limits each judgment to three attempts and stops dispatch after transport
interruptions. A successful verdict is never retried because of its outcome.
The recorded main judging allowance was USD 30, including supplemental requests.
Original source snapshots and budget ledgers govern historical replay.
