# Reproduction

## Fresh checkout or submission ZIP

Use Python 3.12 and [uv](https://docs.astral.sh/uv/getting-started/installation/).
Run from the directory containing `pyproject.toml`:

```bash
uv sync --locked
make check
make quickstart
make reproduce
make analyze
```

The first command installs exact versions from `uv.lock`; `requirements.txt`
provides the equivalent pinned runtime dependencies. `make check` runs lint,
format checks and CPU tests. Two GPU-library tests are skipped in this lightweight
setup. `make quickstart` demonstrates the pipeline on small committed fictional
fixtures. `make reproduce` verifies and extracts `data/study/artifacts.zip`, then
recomputes the paper's analyses from saved observations. It makes zero model calls
and requires no account, API key, model download or GPU.
`make analyze` exports the numerical tables as CSV and both figures as SVG and PNG
under `runs/analysis-exports/`, with hashes of the summary inputs in `sources.json`.
The exporter is `src/redline_align/analysis/export.py`; the workflow layout is in
`src/redline_align/analysis/workflow.py`. Both commands run offline after installation.

Allow a few minutes for environment installation and less than two minutes for
analysis replay on a modern laptop. The evidence archive is about 39 MB and expands
to roughly 100 MB. The optional adapters add about 0.9 GB uncompressed. A first
install needs internet access for dependencies; subsequent analysis can run offline.

## What is recomputed

| Paper component | Entry point and preserved observations |
| --- | --- |
| Calibration and filtered preference signal, Tables 1-2 | `data/study_report.py`, raw scenarios, candidates, grades, calibration grid and original pairs |
| Main and baseline comparisons, Table 3 and Figure 2 | `evaluation/report.py`, original judgments plus the separate four-judgment recovery, transaction bootstrap with seed 20261126 |
| Judge sensitivity, Table 4 | Same report, fixed eight-transaction audit and paired usable outcomes |
| Exact clause overlap, Figure 2 | `scripts/audit_policy_signal.py`, all 420 saved responses and hashes |
| Profile-switch examples | `scripts/profile_switch_audit.py`, two prospectively selected examples and all 210 profile pairs |
| Development measurement diagnostic | `evaluation/measurement.py`, 44 grades and 88 direct rankings; repeated weighted reversals also recomputed |
| Training and output author audits | `data/study_review_report.py`, `evaluation/human.py`, original labels, exposure metadata and completed-review mappings |
| RedlineBench checks | `scripts/judge_external.py`, original 24 outputs/24 verdicts and separate extension with 96 outputs/96 verdicts |

The CSV exports are `calibration.csv` (Table 1), `training_signal.csv` (Table 2),
`policy_comparisons.csv` (Table 3) and `judge_audit.csv` (Table 4).
`human_validity.csv` and `external_comparisons.csv` supply the additional reported
counts. The figure files are `workflow` (Figure 1) and `study_results` (Figure 2).

Recomputed reports are written under `runs/reproduced/`. The entry point fails if
reported numeric results differ. Explanatory notes and machine-specific source
paths can differ from the original receipts. Stored judgments, labels, dates and
execution records remain unchanged. The original strict and supplemented analyses
are both verified. The 13 remaining secondary/audit gaps stay missing.

The archive's SHA-256 is in `data/study/artifacts.sha256`; each member also has a
digest in its internal `MANIFEST.json`. Extraction validates all members and refuses
to replace a differing existing record. The archive contains the frozen collection,
training views, exact dispatched source, raw request responses, original author
submissions and mappings, development history, and the separate external source.
Historical notes extract into `runs/development-history/`. These historical files
are kept together to keep the active repository readable. Public API docstrings
were added after execution; Pydantic can include these descriptions in new request
schemas. Use the included executed snapshots to reconstruct historical requests. Credentials, environment
files, Python environments and redundant weight downloads are excluded.

## Adapter verification

The separate `redline-align-adapters.zip` contains the six adapters and training
receipts. Place it and its `.sha256` beside each other, then run:

```bash
uv run --locked python scripts/reproduce.py --weights /path/to/redline-align-adapters.zip
```

This verifies every adapter file against both the original completion result and
`data/study/training.json`, and checks that all six jobs use the same 67 pair IDs.
Weights are optional for reproducing the reported analyses. The base model remains
at its [pinned Qwen source](https://huggingface.co/Qwen/Qwen3-4B-Instruct-2507/tree/cdbee75f17c01a7cc42f958dc650907174af0554).

## New training and generation

These steps use GPU compute. Use Linux, Python 3.12.10 and a BF16-capable NVIDIA
GPU with 24 GB VRAM, matching the recorded L4 environment. Provision roughly
30 GB disk for dependencies, the base checkpoint and outputs. Install the GPU
stack in a separate environment:

```bash
uv python install 3.12.10
uv venv .venv-training --python 3.12.10
uv pip sync --python .venv-training/bin/python training/requirements.txt
export PYTHONPATH="$PWD/src"
export TOKENIZERS_PARALLELISM=false
.venv-training/bin/python -m redline_align.training.smoke --output runs/rerun-smoke
```

The workload-sized smoke verifies reference isolation, actual adapter updates and
save/reload agreement. Run all six final-checkpoint jobs with the frozen bundle:

```bash
for study_arm in conditional pooled shuffled; do
  for study_seed in 17 29; do
    study_run="${study_arm}-seed-${study_seed}"
    .venv-training/bin/python -m redline_align.training.train \
      --bundle runs/frozen-training-20261203 --run-id "$study_run" \
      --output "runs/rerun-training/$study_run" \
      --smoke-report runs/rerun-smoke/smoke_report.json
  done
done
```

The frozen settings use rank 16, alpha 32, NF4 double quantization, BF16, beta 0.1,
learning rate 5e-6, two epochs and seeds 17/29. Each job used about ten L4 minutes.
Generate the matched test set using the saved inventory:

```bash
for study_arm in conditional pooled shuffled; do
  for study_seed in 17 29; do
    study_run="${study_arm}-seed-${study_seed}"
    .venv-training/bin/python -m redline_align.evaluation.generation \
      --bundle runs/frozen-training-20261203 \
      --inventory runs/policy-generation-20261203/inventory.private.json \
      --run-id "$study_run" --training-output "runs/rerun-training/$study_run" \
      --output "runs/rerun-outputs/$study_run"
  done
done
.venv-training/bin/python -m redline_align.evaluation.generation \
  --bundle runs/frozen-training-20261203 \
  --inventory runs/policy-generation-20261203/inventory.private.json \
  --run-id base --output runs/rerun-outputs/base
```

The seven original generation jobs took 21.6-36.1 minutes each.
New runs retain separate output directories. Hardware/library differences
can change numeric results; greedy decoding alone does not guarantee identical text.
The optional CPU training checks use the installed training stack:

```bash
uv pip install --python .venv-training/bin/python pytest==9.2.0
HF_HUB_OFFLINE=1 .venv-training/bin/python -m pytest tests/test_training_*.py -q
```

### Modal execution

The recorded cloud environment used Python 3.12.10 on Debian Bookworm, CUDA 12.8
and Modal client 1.7.0. `scripts/package_modal.py` stages the source and frozen
training bundle. `scripts/modal_study.py` provides `--stage smoke` and `--stage train`;
training requires a passed smoke check for the same inputs. Generation uses
`scripts/modal_generate.py` for the main study and `scripts/modal_external.py`
for RedlineBench. Input manifests, image details and executed source snapshots
are preserved in the evidence archive.

## New collection and paid judging

The main raw data are generated fictional briefs. The [data card](data.md),
`configs/collection.yaml` and
`prompts/` document construction, screening, grading and pair selection. Use
`python -m redline_align.collection --initialize-only --output runs/new-collection`
to prepare a fresh run and inspect its frozen inputs before making requests.
The collection command's `scenarios` and `labels` stages then execute the declared
bounded policy. Human review and objective exclusions are explicit recorded stages;
new reviews cannot be inferred from the historical annotations.

For policy judging, use `python -m redline_align.evaluation.runner --help` and
follow [the evaluation guide](policy_evaluation.md). The new generation directory
and a fresh execution directory must be supplied. Full regeneration additionally
requires OpenRouter access and a spending allowance. Keep `OPENROUTER_API_KEY` in
`.env`; it is excluded from packages. Remote aliases may change, so original cached
responses are the reference for exact analysis replay. Unknown charges keep their
reservations. The [external-check guide](external_check.md) describes RedlineBench
selection and the separate generation/judging pipeline.

## Build submission files

After reviewing local changes:

```bash
uv run --locked python scripts/package_submission.py submission
uv run --locked python scripts/package_submission.py weights
```

The first creates the code/evidence ZIP. The second packages
existing local adapters. Each writes a checksum beside
its archive. Packaging performs no upload, commit or push. Publication remains an
author action. [License scope and third-party attribution](../licenses/NOTICE.md)
apply to all packages.
