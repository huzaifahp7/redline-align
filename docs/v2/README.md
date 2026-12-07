# RedlineAlign v2: run book

Status: Stages 0 to 6 have run with real models (see [STAGES.md](STAGES.md); result tables in
[results/](results/), loss curves in [figures/](figures/)). The offline steps are tested with fakes
(`tests/v2/test_v2_pipeline.py`, `test_evaluate.py`, `test_cli.py`). Read `docs/v2/DESIGN.md` section
11 first: it overrides earlier sections.

Every command runs from the repository root:

```bash
.venv/bin/python -m redline_align.v2 <step> --root . --output runs/v2 [options]
```

A step that takes a store is **paid** (OpenRouter): without `--paid` it prints what it would call
and exits 2. Budget and request limits come from `configs/v2/collection.yaml`. Modal GPU work
(smoke, training, generation, fetch) runs through `scripts/v2_modal.py`; see `docs/v2/MODAL.md`.

## Flow

1. **Collection.** `collect_scenarios --paid`, then `screen_and_split` (`--prior` takes a JSONL of
   earlier scenarios; it writes `scenario_screen.json` and, if clean, `splits.json`), then
   `collect_menu --paid`. [GUESS] the screen runs before the menu, so flagged duplicates are settled
   before any candidate is generated.
2. **Pilots.** `pilot --source S --paid` for each of `regime1_min`, `regime2_max`, `regime3_domain`,
   `listwise`.
3. **Source decisions.** `decide_study` once every pilot exists. It writes
   `pilot/study_action.json` and stops the study if the required source (`regime3_domain`) failed.
4. **Training labels and rows.** `label_split --source regime3_domain --split train --paid`, the
   same with `--split validation`, then `build_dataset --source regime3_domain --maximum N
   --tokenizer PATH`.
5. **Stage one: nine conditional sweep runs.** `export_bundles --source regime3_domain --purpose
   lr_selection --tokenizer PATH` exports the nine conditional runs (3 learning rates x 3 betas).
   Train any of them on Modal; a partial grid is allowed.
6. **Stage gate.** Write validation inputs with `write_generation_inputs --split validation`, then
   fetch `result.json` for the trained runs. `stage_gate` ranks them by validation reward accuracy
   (`validation_reward`, not loss, because loss is not comparable across beta) and walks the ranking.
   Generate on Modal for `base` and for the stage-one runs to check (the top of the ranking first),
   fetch, then run `stage_gate`. It takes the first run in ranking order that passes manipulation;
   runs without validation generations are skipped and listed as `generated: false`. Runs not
   trained are listed in `missing_runs`.
7. **Pooled arm.** No pooled sweep is run (owner decision). After the gate passes, the pooled arm
   uses the gate's learning rate and beta.
8. **Learning rates.** `select_lr --results-dir runs/v2/results` only after `stage_gate.json` has
   passed. It writes `results/selected_lr.json` with the gate's learning rate and beta for both arms.
9. **Main bundles.** `export_bundles --purpose main` (then `shuffled_control`, `no_reversal_control`).
   These are built from the selected rates, so Modal needs a new staging directory and therefore a
   new smoke run (`--stage smoke`) before the main runs train.
10. **Main runs.** Train on Modal, generate on validation, fetch, then
    `manipulation --run-id RUN` for each run. The record only says pass or fail.
11. **Test labels.** `label_split --source regime3_domain --split test --paid` and
    `write_generation_inputs --split test`, with `--source regime3_domain` for the reward rows.
    Test grading and test labels refuse until `stage_gate.json` passed.
12. **Test generations and judging.** Generate and compute rewards on Modal, fetch, then
    `judge_test --paid` and `score`.

Fetch uses the launcher, e.g.
`MODAL_PROFILE=... .venv-modal/bin/modal run scripts/v2_modal.py --stage fetch --runs base,<run-id>
--split validation --output runs/v2`.

## Gates

- **Pilot (step 2).** `pilot/<source>.json` has `action` `train`, `repair` or `stop`. A `stop` on
  the required source ends the study.
- **Source decision (step 3).** Only sources listed under `train` get labels, bundles and runs.
- **Stage gate (step 6).** `stage_gate.json` with `passed: true` releases the rest of the matrix and
  names the run (`run_id`, `learning_rate`, `beta`) that the arms use. If no stage-one run passes,
  `passed` is false and the study stops.
- **Judging (step 12).** For each trained source, every conditional main run must have a passing
  manipulation record. A failing run of the required source stops the study; a failing run of any
  other source skips that source and `score` reports `{"failed_manipulation": true}`. Pooled,
  shuffled and no-reversal runs are judged whatever their records say (their numbers are descriptive).
- **Holm.** The family is H1 to H3. If any p-value is missing, `results/endpoints.json` reports it as
  incomplete with no adjusted p-values and no rejections.

## Output files

| File | Written by | Read by |
| ---- | ---------- | ------- |
| `scenarios.jsonl`, `scenario_screen.json`, `splits.json`, `menu.jsonl`, `assessments.jsonl`, `rankings.jsonl` | collection steps | pipeline, evaluate |
| `pilot/<source>.json`, `pilot/study_action.json` | `pilot`, `decide_study` | `label_split`, `build_dataset`, `export_bundles`, `judge_test`, `score` |
| `labels/`, `reversals/`, `signal/` (per source and split) | `label_split` | `build_dataset`, `score` |
| `rows/<source>__train.jsonl`, `rows/<source>__validation.jsonl`, `rows/<source>__train__no_reversal.jsonl` | `build_dataset` (refuses to change existing files) | `export_bundles` |
| `bundles/<run_id>/` | `export_bundles` (refuses a bundle built from other rows) | Modal |
| `results/<run_id>/result.json`, `results/selected_lr.json` | Modal training, `select_lr` | `stage_gate` (`result.json`), `export_bundles` and `judge_test` (`selected_lr.json`) |
| `generations/<policy>__<split>.jsonl`, `rewards/<run_id>.jsonl` | Modal | `stage_gate`, `manipulation`, `judge_test`, `score` |
| `stage_gate.json`, `manipulation/<run_id>.json` | `stage_gate`, `manipulation` | `judge_test`, `score` |
| `judgments/...`, `judgments/judge_test.json` | `judge_test` | `score` |
| `results/endpoints.json` | `score` | reviewer |

## Known gaps

- Nothing has been run with real models or on Modal.
- `configs/v2/collection.yaml` still has `[OPEN]` model ids for `training_judge_b` and
  `training_judge_c`; paid steps will not start while those are null.
- A conditional main run without a manipulation record blocks judging (`[GUESS]`, not skipped).
