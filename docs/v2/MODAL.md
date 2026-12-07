# Running v2 on Modal: owner runbook

v2 runs only in the Modal workspace **azq-64607**, the server name of the profile **azq**. It must
never run in the course workspace **cs312-f26** (profile `cs312-f26`), nor in any workspace whose
name starts with `cs312`. The launcher (`scripts/v2_modal.py`) and the guard
(`src/redline_align/v2/modal_guard.py`) enforce this at import, before anything is created.

## Status

Stages 0 to 6 ran on Modal through this launcher (see [STAGES.md](STAGES.md)). To run from another
account, set `workspace` (and, if needed, `forbidden_workspaces`) in `configs/v2/modal.yaml` and the
profile name below to your own; the guard refuses any workspace other than the configured one.

Every command below sets `MODAL_PROFILE=azq`. The guard checks the workspace the server reports for
the active credentials, so a wrong profile is refused rather than used.

## 0. Install the Modal environment

```bash
cd redline-align   # repository root
uv venv .venv-modal --python 3.12
uv pip install --python .venv-modal/bin/python "modal==1.7.0" pyyaml
```

`.venv` (the project environment) does not contain Modal and does not need it.

## 1. Workspace check

This is a read-only check of the profile and of the workspace the guard sees. It prints
`verified_workspace` and the billing summary, and launches nothing.

```bash
MODAL_PROFILE=azq .venv-modal/bin/modal profile list
MODAL_PROFILE=azq .venv-modal/bin/modal run scripts/v2_modal.py --stage billing
```

The printed `verified_workspace` must be `azq-64607`. Any other value, or a `WrongWorkspace` error,
means stop and fix the profile. The guard refuses `cs312-f26` and every other `cs312*` name.

## 2. Stage the snapshot (local only)

Bundles come from `redline_align.v2.bundle.export`, one directory per run. Stage **all** run
bundles in one call. A snapshot cannot be restaged once a task has been dispatched from it: a new
snapshot needs a new directory, set with `REDLINE_V2_STAGING`.

```bash
MODAL_PROFILE=azq .venv-modal/bin/modal run scripts/v2_modal.py --stage stage \
  --bundles <bundle-dir>,<bundle-dir>,...
```

`stage` copies files into `dist/v2-modal-input` and writes `input_manifest.json`. It starts no App
and makes no remote call of its own; the import guard runs first, as it does for every entry.

## 3. Smoke (one L4, detached)

```bash
MODAL_PROFILE=azq .venv-modal/bin/modal run --detach scripts/v2_modal.py --stage smoke
```

Read the report at `/<input_id>/smoke/work/smoke_report.json` on the volume (or the smoke log) before
training. Training refuses to start unless that report says `passed`.

## 4. Train: the stage-one sweep

The sweep is the three `regime3_domain` conditional learning-rate runs. `--runs` takes at most
`max_containers` (4) run ids per dispatch; a larger list is refused before anything is reserved.

```bash
MODAL_PROFILE=azq .venv-modal/bin/modal run --detach scripts/v2_modal.py --stage train --runs \
  regime3_domain__conditional__seed17__lr5e-06,regime3_domain__conditional__seed17__lr2e-05,regime3_domain__conditional__seed17__lr5e-05
```

When the sweep finishes, fetch the results (section 7) and read them before any further training.

### Stage-one decision (manual)

The launcher does not enforce this gate. Before training any further run, the owner must:

1. read the smoke report,
2. pick the learning rate on validation loss (`validation_loss` in each run's `result.json`),
3. confirm that the selected conditional run changes the policy on at least 30% of validation
   inputs and differs across profiles on at least 30% of contexts (`training.min_changed_vs_base`
   and `training.min_profile_diff`, both awaiting approval).

If the selected rate fails, the one-step escalation in DESIGN section 7 applies. If that fails too,
the study stops.

## 5. Generate on validation: the base policy and trained runs

Validation generation needs no rows file. A trained run is prompted with the profile text of the
variant its bundle was trained on; `base` uses the `base` variant (the launcher passes no
`--variant`, so the policy default applies). `[GUESS]`

```bash
MODAL_PROFILE=azq .venv-modal/bin/modal run --detach scripts/v2_modal.py --stage generate \
  --runs base,<run-id> --split validation --scenarios <scenarios.jsonl>
```

`--rows` is refused for `--split validation`. Rewards are computed only on the test split.

## 6. Later steps (not yet allowed)

Test-split generation and rewards (`--split test --rows <rows.jsonl>`) and the rest of the matrix
wait until every conditional run passes the manipulation check (DESIGN section 8). `--runs all`
would try to reserve the stage-one runs again and be refused, so name the remaining run ids.

```bash
MODAL_PROFILE=azq .venv-modal/bin/modal run --detach scripts/v2_modal.py --stage train --runs <run-id>,<run-id>
```

## 7. Fetch results to this machine

`fetch` reads the staged snapshot's `input_id` (from `dist/v2-modal-input`, or `REDLINE_V2_STAGING`
for an older snapshot). It reads files through the Modal 1.7.0 `Volume.read_file` API inside the
guarded process; it never runs `modal volume get`, and it never downloads adapters or checkpoints.
Missing remote files are listed under `missing` and do not stop the run.

```bash
MODAL_PROFILE=azq .venv-modal/bin/modal run scripts/v2_modal.py --stage fetch \
  --runs base,<run-id> --split validation --output runs/v2
```

For each trained run it writes, under `runs/v2`:

- `results/<run>/result.json` (training loss, steps, seconds, validation loss, peak memory),
- `results/<run>/trainer_state.json`,
- `logs/<run>-train.log`, and for generation `generations/<run>__<split>.jsonl` and
  `logs/<run>-<split>-generation.log`.

On the test split, a trained run also gives `rewards/<run>.jsonl`. `base` has no training files.

## 8. Billing

```bash
MODAL_PROFILE=azq .venv-modal/bin/modal run scripts/v2_modal.py --stage billing
```

It prints the workspace's metered and billed cost for the current billing cycle, from
`Workspace.billing.summary()` `[GUESS: unexecuted]`. The figure covers everything in the workspace,
not only v2. If the call fails, the error is printed as `error` and the command still exits cleanly.

## 9. Stop a detached app

```bash
MODAL_PROFILE=azq .venv-modal/bin/modal app list
MODAL_PROFILE=azq .venv-modal/bin/modal app stop <app-id>
```

Use the app id from `app list`. `stop` asks for confirmation unless `--yes` is given.

## 10. What the guard checks, and where

- **Every local entry** (`modal run`, `deploy`, `serve`, `shell`, `::function`) imports
  `scripts/v2_modal.py` first. At that import, before any App, Volume or image object is created,
  it calls `modal_guard.check_launch`:
  1. `gpu_budget_usd` must be set and positive (`configs/v2/modal.yaml`: 50);
  2. the workspace is the one the server reports for the active credentials
     (`modal.Workspace.from_context()`, hydrated, `.name`);
  3. that name must equal `azq-64607` (case and whitespace ignored), and must not start with
     `cs312`, whatever the config says. A config that names a `cs312` workspace is refused.
- **Inside a container**, the same server lookup runs at import and refuses unless it is
  `azq-64607`. `execute` and `orchestrate` call `verify_workspace()` again before any GPU work.
- **Before any dispatch**, `main` checks run ids, the split and rows rules, and the
  `max_containers` batch size (`plan_targets`), then checks the reservation total against the
  ceiling. `orchestrate` checks the run ids again against the snapshot in the container.
- **Budget.** `gpu_budget_usd: 50` is the owner's reservation ceiling. It is not measured spend.
  Each task reserves its full timeout at `L4_USD_PER_HOUR` (0.80, `[GUESS]`): 12 h at 0.80 is 9.60
  USD per task. Reservations are recorded in `runs/v2-modal-execution/reservations.json`. Use
  `--stage billing` for the billed figure.
- The profile name is never used as the workspace name.

## 11. Known gaps

- Nothing has run against Modal (see Status).
- `L4_USD_PER_HOUR` (0.80) and the 12-hour timeout are `[GUESS]`.
- The stage-one gate is manual; the launcher does not read the manipulation check.
- Base-policy generation has no bundle of its own. It reads the first staged run's bundle for the
  model settings `[GUESS]`, and uses the `base` profile variant.
- The volume path with a leading slash (`/<input_id>/...`) is `[GUESS]`; check the first `fetch`
  output against `missing`.
- If the local process dies while the controller runs, reservation statuses stay at `submitted`
  and the controller summary is not written. Check the volume's `orchestration/` records and each
  run's `attempt.json` before any retry; an identical retry is refused by design.
- The `execute` function (GPU work) has no offline test; its argument lists are tested through
  `policy_generate_args` and `policy_rewards_args`, which parse with `policy.build_parser()`.
