# Reproduction

## Offline manuscript and demonstration

Use Python 3.12 from the repository root:

```bash
uv sync --locked
make check
make quickstart
make plan
make paper
```

`uv.lock` pins local dependencies. The quickstart uses committed fictional fixtures.
The manuscript build reads `data/study/results.json` and requires LaTeX/latexmk.
Both run without accounts, GPUs or model downloads. Demonstration manifests may
have different timestamps. Study tables and figures derive from the saved results.

## Full study artifacts

A clean clone contains code, fixtures and numerical results. Replaying the full
study requires the frozen artifact bundle; its public packaging and licensing
remain pending. Local artifact locations are:

| Path | Contents |
| --- | --- |
| `runs/study-v4-recovery/` | Collection, scores, calibration and prospective evaluation design |
| `runs/study-frozen-20261203/` | Reviewed data freeze and objective exclusions |
| `runs/frozen-training-20261203/` | Six matched training views and validation views |
| `dist/modal-input-20261203/` | Exact source/configuration/data snapshot dispatched to L4 |
| `runs/modal-training-20261203/` | Six adapters, trainer logs, manifests and file hashes |
| `runs/policy-outputs-20261203/` | 420 generated responses and completion records |
| `runs/policy-evaluation-20261203/` | Raw judge requests, canonical judgments and recovery records |
| `runs/external-check-20261203/` | Fixed external inputs, outputs and rubric judgments |

After retrieving these artifacts, run:

```bash
make verify-training
uv run --locked python scripts/audit_policy_signal.py \
  --bundle runs/frozen-training-20261203 \
  --collection runs/study-v4-recovery \
  --design runs/study-v4-recovery/evaluation-design/plan.private.json \
  --generations runs/policy-outputs-20261203 \
  --destination runs/reproduced/policy_signal.json
```

The first command verifies shared pair identities and every saved adapter file
against `data/study/training.json`. The second verifies generation hashes and
recomputes training-label overlap and exact generated-clause equality.

## Recompute statistical results

The following command creates a fresh report from the preserved judgments:

```bash
uv run --locked python -m redline_align.evaluation.report \
  --collection runs/study-v4-recovery \
  --design runs/study-v4-recovery/evaluation-design/plan.private.json \
  --bundle runs/frozen-training-20261203 \
  --execution runs/policy-evaluation-20261203 \
  --output runs/reproduced/strict.json
```

For the completed primary sensitivity, add
`--supplement runs/policy-evaluation-20261203/primary-four-recovery` and use
`--output runs/reproduced/completed.json`. This reuses saved verdicts and makes
no model calls. Report both analyses. The [evaluation guide](policy_evaluation.md)
explains their different interpretation and remaining gaps.

The output-author summary can be recomputed from the preserved submissions without
model calls:

```bash
uv run --locked python -m redline_align.evaluation.human \
  --packet runs/policy-human-review-20261203 \
  --results data/study/results.json
```

This updates only the human-review section and preserves the original automated
comparisons. Original review text and follow-up metadata stay in the packet's
`reviews/` directory. The [review record](human_review.md) explains its scope.

The [development archive](../archive/README.md) preserves original dated receipts,
retired recovery tools and the earlier manuscript. The archive has an embedded
file-hash manifest. Executed snapshots and raw experiment folders remain unchanged.
Use the original snapshot for historical collection replay; the active
`scripts/resume_collection_snapshot.py` verifies its source hashes.

## Training and compute

The [GPU guide](modal_execution.md) describes the pinned L4 execution. Python-side
training dependencies are in `training/requirements.txt`. The executed environment
uses Python 3.12.10, CUDA 12.8, BF16 and the immutable base revision in
`configs/training.yaml`. Each of the six jobs took roughly ten minutes on L4.
The seven generation jobs took 21.6 to 36.1 minutes each. Full reproduction also
requires synthetic-data generation and judge calls, whose timing and cost depend
on the provider. Exact GPU billing remains unreconciled.

The training-specific tests require the pinned training environment. Their small
models can run on CPU:

```bash
PYTHONPATH=src HF_HUB_OFFLINE=1 TOKENIZERS_PARALLELISM=false \
  .venv-training/bin/python -m unittest discover -s tests -p 'test_training_*.py'
```

The historical workload-sized L4 smoke supplies GPU reference/update/reload checks.
A fresh GPU rerun can vary numerically across hardware and package versions.

## Credentials and stochastic services

Store `OPENROUTER_API_KEY` in `.env`; the provider never prints it. Modal credentials
remain outside the repository. Completed requests are cached with raw responses,
unique attempt IDs and durable spending reservations. Unknown charges retain their
reservations. Inspect interrupted requests before dispatching any repeat.

Remote model aliases can change over time. The saved requests, serving metadata
and original responses make the reported analysis replayable even when fresh
service calls produce different outputs. Original human submissions and private
review mappings stay separate from the public artifact package.
