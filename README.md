# RedlineAlign

Experiments in preference-conditioned contract redlining. The study compares
conditional DPO, pooled DPO, a shuffled-profile control, and the unchanged base model.

## Current study

- 200 generated fictional SaaS scenarios, split into 140 train, 30 validation and 30 test cases.
- 67 training pairs across 38 contexts after the author audit and exclusions, with 19 validation pairs.
- Six completed QLoRA DPO runs: three arms, each using seeds 17 and 29.
- Qwen3-4B-Instruct-2507 at a fixed revision, BF16 on Modal L4.
- Evaluation: 420 fixed outputs, 864 judge calls and 30 blind human reviews.

All 420 outputs are generated and verified. Automated judging has recorded 225 of
864 results and is paused for host availability. The 30-output author packet is
ready. The separate three-scenario external check is complete. Calibration fell
short of the required coverage, so the study uses the predeclared 0.20 margin and
reports exploratory results. The training and main test data are synthetic.

## Local setup

Use Python 3.12 and [uv](https://docs.astral.sh/uv/), then run from the repository root:

```bash
uv sync --locked
make check
make quickstart
make plan
```

The quickstart uses committed fixtures and runs offline. Its generated outputs live
in `runs/quickstart/`. Real model runs use the frozen study artifacts described in
the [reproduction guide](docs/reproduction.md).

For OpenRouter, put `OPENROUTER_API_KEY` in `.env`. The file is ignored by Git.
Exported variables take precedence. These commands check setup without paid calls:

```bash
uv run --locked redline-align doctor
uv run --locked redline-align doctor --online
```

## Code layout

| Path | Purpose |
| --- | --- |
| `configs/`, `prompts/` | Experiment settings and versioned prompts |
| `src/redline_align/data/` | Scenario checks, splits, preferences, reviews and data freeze |
| `src/redline_align/training/` | Matched bundles, tokenizer checks, smoke tests and DPO |
| `src/redline_align/evaluation/` | Fixed outputs, blinded judging, audits and statistics |
| `src/redline_align/analysis/` | Diagnostic tables and figures |
| `providers.py`, `budget.py`, `artifacts.py` | API requests, spending limits and provenance |
| `scripts/` | Cloud launchers, packaging and historical snapshot replay |
| `tests/`, `data/fixtures/` | Offline verification and demonstration inputs |
| `docs/collection/` | Tracked study receipts and artifact hashes |
| `runs/`, `dist/` | Ignored experiment records and local packages |

## Reproduce the study

1. Read the [pre-analysis plan](docs/pre_analysis_plan.md) and
   [data and review results](docs/study_v4_results.md).
2. Verify the reviewed freeze and six matched bundles using the
   [reproduction guide](docs/reproduction.md).
3. Follow [Modal execution](docs/modal_execution.md) for GPU training.
4. Follow [policy evaluation](docs/policy_evaluation.md) for generation, judging,
   the blind review packet and transaction-level analysis.

`uv.lock` pins the local environment. `training/requirements.txt` pins the separate
GPU environment. Model revisions, input hashes, adapter hashes and request records
bind each result to its inputs. Preserve dispatched snapshots when changing code.

The [task list](docs/tasks.md) tracks remaining work. Earlier pilots and author
reviews remain in `docs/` with their original records. See the
[decision log](docs/decisions.md) for protocol history.

## Dependencies and release

Training uses [TRL](https://huggingface.co/docs/trl/dpo_trainer) and
[Qwen3-4B-Instruct-2507](https://huggingface.co/Qwen/Qwen3-4B-Instruct-2507).
Judging uses the [OpenRouter API](https://openrouter.ai/docs/api/reference/overview).
Checkpoints, raw responses and private reviews are stored separately from Git.
Artifact licensing and public release packaging remain pending.
