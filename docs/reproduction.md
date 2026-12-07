# Reproduction

## Offline results

Use Python 3.12 and [uv](https://docs.astral.sh/uv/getting-started/installation/).
Run from the repository root:

```bash
uv sync --locked
make check
make quickstart
make reproduce
make analyze
```

`make check` runs lint, formatting and CPU tests. Two tests require the separate
training environment below. The quickstart uses small fictional fixtures.
`make reproduce` verifies the evidence archive and recalculates the reported
analyses without model calls, credentials or a GPU. Installation needs internet
access; analysis can run offline afterward.

| Analysis | Implementation |
| --- | --- |
| Calibration and original pair selection | `data/study_report.py` |
| Both training sets, baselines and judge agreement | `evaluation/report.py` |
| Retained preferences and exact clause overlap | `scripts/audit_policy_signal.py` |
| Profile-switch examples | `scripts/profile_switch_audit.py` |
| Grading versus direct ranking | `evaluation/measurement.py` |
| Author reviews | `data/study_review_report.py`, `evaluation/human.py` |
| RedlineBench clause checks | `scripts/judge_external.py` |
| Fresh held-out primary comparison | Preserved `evaluate.py` in the held-out evidence |

Reports go to `runs/reproduced/`. Replay fails if reported numerical values differ.
`make analyze` writes CSV tables and SVG/PNG figures to `runs/analysis-exports/`,
including `followup_comparisons.csv` for the larger-data experiment. The workflow
figure describes the original study. Input hashes accompany the exports.

The fresh test compares the two 229-pair conditional adapters with the profile-prompted
base on 100 additional contexts. Its fixed inputs, generation code and judgments are
included in the evidence archive; `make reproduce` checks the result and `make analyze`
exports `heldout_comparison.csv`.

Allow a few minutes for installation and analysis. The evidence archive is about
40 MB and includes final follow-up inputs, outputs and judgments. Its neighboring
SHA-256 file and internal manifest verify the contents. Extraction preserves
existing records and rejects conflicting files. Model weights are optional for
analysis replay.

## Training environment

For new model runs, use Linux, Python 3.12.10 and a BF16-capable NVIDIA GPU with
24 GB VRAM, matching the L4 experiments. Allow roughly 30 GB disk for dependencies,
the base checkpoint and outputs.

```bash
uv python install 3.12.10
uv venv .venv-training --python 3.12.10
uv pip sync --python .venv-training/bin/python training/requirements.txt
export PYTHONPATH="$PWD/src"
export TOKENIZERS_PARALLELISM=false
.venv-training/bin/python -m redline_align.training.smoke --output runs/rerun-smoke
```

The smoke check verifies adapter updates, reference isolation and save/reload
agreement. Training uses the pinned Qwen3-4B-Instruct-2507 checkpoint, rank 16,
alpha 32, NF4 double quantization, BF16, beta 0.1, learning rate 5e-6 and two epochs.
All settings appear in `configs/training.yaml`.

## Matched training and generation

After `make reproduce`, select one of the two included bundles:

```bash
# Original 67-pair dataset.
STUDY_BUNDLE=runs/frozen-training-20261203
# For the 229-pair follow-up, use this path instead.
# STUDY_BUNDLE=runs/training-expansion-20261205/bundle

for study_arm in conditional pooled shuffled; do
  for study_seed in 17 29; do
    study_run="${study_arm}-seed-${study_seed}"
    .venv-training/bin/python -m redline_align.training.train \
      --bundle "$STUDY_BUNDLE" --run-id "$study_run" \
      --output "runs/rerun-training/$study_run" \
      --smoke-report runs/rerun-smoke/smoke_report.json
  done
done
```

The original jobs took about ten L4 minutes each for 18 optimizer steps. The
follow-up took about 36 minutes each for 58 steps. `scripts/prepare_followup.py`
reconstructs the larger dataset from saved grades and the pinned local tokenizer;
its `--help` lists the inputs. `configs/followup.yaml` records the selection rule.

Generate both profiles on the fixed test set:

```bash
for study_arm in conditional pooled shuffled; do
  for study_seed in 17 29; do
    study_run="${study_arm}-seed-${study_seed}"
    .venv-training/bin/python -m redline_align.evaluation.generation \
      --bundle "$STUDY_BUNDLE" \
      --inventory runs/policy-generation-20261203/inventory.private.json \
      --run-id "$study_run" --training-output "runs/rerun-training/$study_run" \
      --output "runs/rerun-outputs/$study_run"
  done
done
.venv-training/bin/python -m redline_align.evaluation.generation \
  --bundle "$STUDY_BUNDLE" \
  --inventory runs/policy-generation-20261203/inventory.private.json \
  --run-id base --output runs/rerun-outputs/base
```

Use separate output directories when running both datasets. Generation takes
roughly 20-40 L4 minutes per model. Hardware and library differences can change
outputs even with greedy decoding. For additional training-library tests:

```bash
uv pip install --python .venv-training/bin/python pytest==9.2.0
HF_HUB_OFFLINE=1 .venv-training/bin/python -m pytest tests/test_training_*.py -q
```

### Modal

The cloud scripts use Modal 1.7.0, Python 3.12.10, Debian Bookworm and CUDA 12.8.
`scripts/package_modal.py` stages source and a chosen bundle. `scripts/modal_study.py`
runs smoke and training stages; `scripts/modal_generate.py` runs generation.
`REDLINE_STAGING`, `REDLINE_EXECUTION`, `REDLINE_APP_NAME` and
`REDLINE_BUDGET_ALLOCATION` select a separate execution. Generation also accepts
`REDLINE_INVENTORY`. The launchers enforce the configured spending limits.

## Collection and judging

The [data guide](data.md), `configs/collection.yaml` and `prompts/` describe scenario
construction and preference labels. To prepare a new collection:

```bash
uv run --locked python -m redline_align.collection \
  --initialize-only --output runs/new-collection
```

The `scenarios` and `labels` stages make paid model requests. Policy judging uses
`redline_align.evaluation.runner`; see its `--help` and the
[evaluation guide](policy_evaluation.md). Keep `OPENROUTER_API_KEY` in `.env`.
New runs need their own execution directories and budget allocations. Remote
model aliases can change, so saved responses support exact result replay.
The [external evaluation guide](external_check.md) covers RedlineBench.

## Optional weights and packages

To verify the six original adapters from a supplied archive:

```bash
uv run --locked python scripts/reproduce.py --weights /path/to/redline-align-adapters.zip
```

Place the archive's `.sha256` file beside it. `scripts/verify_training.py` also
accepts `--adapter-archive` for the follow-up transfer archive, avoiding extraction
of another weight copy. Training receipts record every adapter hash.

`scripts/package_submission.py submission` packages code and evidence;
`weights` packages the original local adapters. Each package has a checksum.
See the [license notice](../licenses/NOTICE.md) for attribution and scope.
