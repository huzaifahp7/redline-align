# Fixed policy evaluation

The prospective design is `runs/study-v4-recovery/evaluation-design/plan.private.json`:
420 unique policy outputs, 480 original comparisons, 384 additional judge/order
audit calls, and 30 outputs selected for human review. The human sample spans 19 distinct
transactions and covers marginal arm/profile/issue/seed categories. It is a
coverage sample, not a uniform probability sample. No output content selected it.

`scripts/modal_generate.py` uses the immutable Modal training snapshot and the
already-hashed fictional test prompts. It requires all six final checkpoints to
exist, then dispatches seven independent L4 inference jobs through one remote CPU
controller. Each job has a one-hour execution limit, no automatic retry, and a
USD 2 reservation. USD 1 covers setup/controller overhead; USD 15 comes from the
existing contingency, keeping the project ceiling at USD 200. Completed output
text is never selectively regenerated. The original USD 22 training stage remains
unchanged. Provider billing, rather than elapsed-time estimates, is authoritative.

The inference payload contains source, frozen synthetic training/validation data,
the fixed synthetic test prompts and output/run identities. It contains no keys,
environment files, original human submissions or training-review audit mapping.
OpenRouter judging runs locally; no OpenRouter key is installed in the GPU image.

```bash
.venv-modal/bin/modal run --profile redline-align --detach scripts/modal_generate.py
```

Retrieve each generation job's `work` directory into
`runs/policy-outputs-20261203/<run_id>`. Preserve the remote attempt and invocation
records separately. Validate every output hash against its completed run result.
The unchanged base outputs are generated once and reused in every comparison.

Create the blind packet before opening individual judge verdicts:

```bash
.venv/bin/python -m redline_align.evaluation.report --mode human-packet \
  --collection runs/study-v4-recovery \
  --design runs/study-v4-recovery/evaluation-design/plan.private.json \
  --generations runs/policy-outputs-20261203 \
  --output runs/policy-human-review-20261203
```

Both authors review `packet.md` independently. Keep `mapping.private.json` and AI
verdicts separate from the review packet. Preserve original labels and any stated
assistance; this audit cannot establish professional legal suitability.

Prepare the local evaluation without paid calls, then execute the identical inputs:

```bash
.venv/bin/python -m redline_align.evaluation.runner \
  --collection runs/study-v4-recovery \
  --design runs/study-v4-recovery/evaluation-design/plan.private.json \
  --generations runs/policy-outputs-20261203 \
  --output runs/policy-evaluation-20261203
# Repeat with --execute to make the bounded judge calls.
```

The runner enforces a USD 30 allowance and at most 2,592 HTTP attempts, including
schema retries. A valid verdict never retries. Transport interruptions stop new
dispatch and preserve unknown-cost reservations; inspect them before recovery.
An inspected interruption can use its next remaining attempt through a
`recovery.json` record binding the unchanged attempt hash and retained reservation.
The first recovery preserves the original input manifest and executed runner in
`runs/policy-evaluation-20261203/recovery-01`. Its tracked receipt records the
source change and identical request settings.
Resume verifies input hashes and reuses completed judgments. Raw responses remain
separate from canonical left/right outcomes. Malformed policy text stays invalid,
jointly invalid responses tie, and exhausted judge responses remain missing.

```bash
.venv/bin/python -m redline_align.evaluation.report \
  --collection runs/study-v4-recovery \
  --design runs/study-v4-recovery/evaluation-design/plan.private.json \
  --bundle runs/frozen-training-20261203 \
  --execution runs/policy-evaluation-20261203 \
  --output runs/policy-evaluation-20261203/report.json
```

Analysis resamples transactions, retaining matched seeds and profiles together.
Original primary judgments stay separate from every audit pass. Report missingness,
ties, validity, order flips and cross-judge agreement with their full denominators.
All policy results remain exploratory because the calibration coverage gate failed.

## Completed results

All 864 planned judgments have a final record: 847 usable and 17 missing. The
missing judgments all belong to the primary judge; all 256 audit-judge calls are
usable. Each original judgment retained its three-attempt limit. Main and
supplemental calls share USD 22.266828 in reported charges and USD 1.577432 in
unknown-cost reservations, within the USD 30 cap. No GPU apps or judge processes
remain active.

See [policy results](policy_results.md), [retry sensitivity](policy_retry_results.md)
and `collection/policy_evaluation_results.json`. Every comparison in the original
strict-parsing analysis has missing judgments, so that report gives missing-outcome
bounds with no complete-grid estimate or sampling interval. The separate primary
completion below supplies a post hoc estimate. The 30-output human audit remains pending.

```bash
MPLCONFIGDIR=/tmp/redline-matplotlib-cache .venv/bin/python scripts/build_policy_assets.py \
  --report runs/policy-evaluation-20261203/report.json \
  --destination runs/policy-evaluation-20261203/report-assets
```

The generated Markdown and PDF derive directly from the report. The artifact
manifest records both the report hash and the plotting source hash.

## Author-requested supplemental retries

After the status update at 376 recorded judgments, the author requested retries of
its nine missing judgments. Each receives one additional attempt with the original
payload. The selection is fixed in `retry-nine/selection.json` under the execution
directory. The separate cache and results preserve every original missing record.
Both passes share the USD 30 ledger. Any recovered labels are reported in a post hoc
sensitivity analysis alongside the original three-attempt analysis.
The extra pass recovered one judgment. Eight responses were still non-JSON.
All nine calls cost USD 0.222592, with no unsettled reservation in this pass.
The receipt is `collection/policy_retry_nine.json`.

```bash
.venv/bin/python scripts/retry_missing_judgments.py \
  --collection runs/study-v4-recovery \
  --design runs/study-v4-recovery/evaluation-design/plan.private.json \
  --generations runs/policy-outputs-20261203 \
  --execution runs/policy-evaluation-20261203 \
  --destination runs/policy-evaluation-20261203/retry-nine
# Add --execute for the authorized one-attempt supplemental pass.
```

To derive the sensitivity report, repeat the report command with
`--supplement runs/policy-evaluation-20261203/retry-nine` and a separate
`--output runs/policy-evaluation-20261203/retry-nine/report.json`. The original
report and canonical judgments remain unchanged.

## Author-requested primary completion

The author subsequently requested completion of the four originally missing
conditional-versus-pooled judgments. One already had a usable retry. Each of the
other three first original responses contains exactly one complete JSON verdict
after explanatory text. A separate parser accepts that terminal object only when
it matches the full schema, the response ended normally, and the trailing content
is whitespace or a closing Markdown fence. Multiple verdicts and substantive
trailing text fail. No labels or evidence are edited, and no model calls are made.

The four recovered outcomes are ties. The completed primary comparison has eight
conditional wins, 101 ties and 11 pooled wins: a score of 48.75% with a 95%
transaction-bootstrap interval of 44.58% to 52.92%. This is post hoc and exploratory.
The three other comparisons and the remaining audit gaps retain their original
missingness. The original strict report and the earlier nine-item retry report
remain byte-for-byte unchanged. Their executed analysis source is preserved in
Git commit `2405778`.

The source-selection plan and results are in
`collection/primary_four_recovery_plan.json` and
`collection/primary_four_recovery_results.json`. See the
[completed primary analysis](primary_completion_results.md).

```bash
.venv/bin/python -m redline_align.evaluation.format_recovery \
  --collection runs/study-v4-recovery \
  --design runs/study-v4-recovery/evaluation-design/plan.private.json \
  --generations runs/policy-outputs-20261203 \
  --execution runs/policy-evaluation-20261203 \
  --destination runs/policy-evaluation-20261203/primary-four-recovery
```

Repeat the report command with
`--supplement runs/policy-evaluation-20261203/primary-four-recovery` and a separate
`--output runs/policy-evaluation-20261203/primary-four-recovery/report.json`.

## Host sleep recovery

Local judging was suspended at 225 recorded results when the laptop entered
closed-lid sleep. Of these, 219 are usable and six exhausted their schema attempts.
Judging resumed after the laptop reopened on power. All GPU jobs and the separate
external check have finished.

`runs/policy-evaluation-20261203/host-sleep-pause.json` records the suspended process
IDs and retained reservations. The matching resume record preserves the verified
process identities and unchanged limits. The first wake produced a remote protocol
interruption. Its original supervisor and log are saved in `recovery-host-wake/`.
The updated supervisor verifies read timeouts and remote protocol interruptions,
requires an absent response and a retained unknown-cost reservation, and records
the original attempt hashes before resuming. The original three-attempt and USD 30
limits remain in force. Receipts remain in the numbered recovery directories.
Inspect cached attempts before recovery and keep one runner active at a time.

Two profile-switch examples were fixed before reading output text or judge verdicts.
The metadata-only selection covers conditional seeds 17 and 29 with different
transactions and issue families. See `collection/profile_switch_selection.json`.
Export the preserved profile pairs and exact-clause equality counts with:

```bash
.venv/bin/python scripts/profile_switch_audit.py \
  --collection runs/study-v4-recovery \
  --design runs/study-v4-recovery/evaluation-design/plan.private.json \
  --generations runs/policy-outputs-20261203 \
  --selection docs/collection/profile_switch_selection.json \
  --destination runs/policy-profile-review-20261203
```

Review whether the changed terms follow the priorities while satisfying the shared
constraints. Exact text differences alone do not establish substantive control.
These examples are descriptive and cannot replace the full policy comparison.
