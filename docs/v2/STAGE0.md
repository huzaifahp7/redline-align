# Stage 0: learning-rate sweep on v1's follow-up pairs

Status: runnable offline up to the GPU steps. No paid API call, no judge.
Code: `scripts/v2_stage0.py`, tests `tests/v2/test_stage0.py`.

## What Stage 0 is

v1's December 5 follow-up trained on 229 preference pairs (margin 0.05) at learning rate 5e-6.
The model barely moved: 88 of 120 test clauses were identical to the base model's. Stage 0
retrains the conditional arm on those same pairs at each rate of the v2 grid
(`study.training.lr_grid`: 5e-6, 2e-5, 5e-5), then measures on v1's 30 validation contexts:

- how often the trained policy's clause differs from the base policy's clause (per context and
  profile), and
- how often the trained policy's Protect and Close clauses differ for the same context.

The base policy's own Protect-vs-Close share is reported alongside, as the reference.

## Why

The v1 null has two candidate causes, and the follow-up could not separate them:

1. The margin removed reversal pairs. A reversal is a candidate pair that Protect and Close
   order in opposite directions. The follow-up had 9 of them in 229 pairs.
2. The model barely moved. At 5e-6 over 58 steps, 88 of 120 clauses stayed identical.

Stage 0 holds the pairs fixed and varies only the learning rate. If no rate moves the policy
(below 30% changed, or below 30% of contexts with Protect and Close differing), the learning
rate alone does not explain the null. If a rate moves it, cause 2 is supported and the v2
design's learning-rate grid and escalation rule (DESIGN section 11, item 8) are justified.

## What it can and cannot show

Can show:
- whether training moves the policy's clauses at each grid rate, measured by the v2
  manipulation check thresholds (`training.min_changed_vs_base`, `training.min_profile_diff`);
- how the rates compare on validation loss and training loss.

Cannot show:
- that the result reproduces v1's follow-up. The completion format changes from clause plus
  rationale JSON to clause text only, and the prompt is the v2 policy prompt with v2's base
  profile descriptions. The pair labels still come from v1's weighted grades.
- quality. There is no judge, so Stage 0 measures movement, not whether the moved clauses
  protect the client better.
- anything reliable at 30 validation contexts beyond a rough movement estimate.

## Commands

### 1. Prepare (local, offline)

```
.venv/bin/python scripts/v2_stage0.py prepare --root . --output runs/v2-stage0 --tokenizer <local tokenizer dir or cached hub id>
```

The pinned TRL (0.24.0, `training/requirements.txt`) must be installed: the token-length check
and `bundle.export` both use it. `prepare` refuses a non-empty output directory.

### 2. Modal (GPU; placeholders until the launcher flags are final)

The launcher is `scripts/v2_modal.py`; its flags are being finalised by another agent, so the
values below are placeholders. The stages are `stage`, `smoke`, `train`, `generate`, `fetch`.

```
modal run scripts/v2_modal.py --stage stage --bundles <bundle dirs, comma-separated> <other flags>
modal run scripts/v2_modal.py --stage smoke <flags>
modal run scripts/v2_modal.py --stage train --runs <three stage0 run ids> <flags>
modal run scripts/v2_modal.py --stage generate --runs base,<three stage0 run ids> --split validation --scenarios runs/v2-stage0/eval/scenarios__validation.jsonl <flags>
modal run scripts/v2_modal.py --stage fetch --runs base,<three stage0 run ids> --split validation --output runs/v2-stage0 <flags>
```

The stage-0 run ids are `stage0__conditional__seed17__lr5e-06`, `stage0__conditional__seed17__lr2e-05`
and `stage0__conditional__seed17__lr5e-05`. [GUESS] the base policy is generated with one of the
bundles' settings. Fetch copies results and generations into `runs/v2-stage0` as listed below.
The GPU spend is the only cost in Stage 0. `configs/v2/modal.yaml` has `gpu_budget_usd: null`
([OPEN]), so the launcher refuses to start until the owner sets a ceiling.

### 3. Measure (local, offline)

```
.venv/bin/python scripts/v2_stage0.py measure --output runs/v2-stage0
```

Prints one line per learning rate and writes `runs/v2-stage0/stage0_results.json`. A run with
missing files is printed as missing and does not stop the others. The base generations are
required.

## Output layout

```
runs/v2-stage0/
  stage0_inputs.json                       counts from prepare (pairs, rows, contexts, reversals, drops)
  bundles/
    stage0__conditional__seed17__lr5e-06/  manifest.json, training.json,
    stage0__conditional__seed17__lr2e-05/    <run_id>-train.jsonl, <run_id>-validation.jsonl
    stage0__conditional__seed17__lr5e-05/
  eval/scenarios__validation.jsonl         the 30 validation Scenario records (generation input)
  generations/base__validation.jsonl       written by fetch (ClauseOutput records)
  generations/<run_id>__validation.jsonl   written by fetch, one per rate
  results/<run_id>/result.json             written by fetch (validation_loss, metrics, steps)
  logs/                                    written by fetch
  stage0_results.json                      written by measure
```

Rows in each training file are the 229 pairs in the conditional arm: the v2 policy prompt with
the row's own profile description, completion = clause text only. Validation rows are the 19
original pairs in the same form.
