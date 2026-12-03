# RedlineAlign

Experiments in preference-conditioned contract redlining. The study compares
conditional DPO, pooled DPO, a shuffled-profile control, and the unchanged base model.

## Current study

- 200 generated fictional SaaS scenarios, split into 140 train, 30 validation and 30 test cases.
- 67 training pairs across 38 contexts after the author audit and exclusions, with 19 validation pairs.
- Six completed QLoRA DPO runs: three arms, each using seeds 17 and 29.
- Qwen3-4B-Instruct-2507 at a fixed revision, BF16 on Modal L4.
- Evaluation: 420 fixed outputs, 864 judge calls and 30 blind human reviews.

All 420 outputs are generated and verified. The 864-judgment run is complete:
847 usable judgments and 17 missing under strict parsing. The author-requested
primary completion now covers all 120 conditional-versus-pooled comparisons: one
prior retry and three saved verdicts recovered from surrounding text. This separate
post hoc analysis has 851 usable judgments overall. All paid work has stopped.
The 30-output human audit remains pending.

The completed supplemental primary comparison has 8 conditional wins, 101 ties
and 11 pooled wins. Its tie-adjusted score is 48.75%, with a 95% transaction-bootstrap
interval of 44.58% to 52.92%. This small study shows no clear conditional advantage.
See the [original strict-parsing results](docs/policy_results.md),
[primary completion](docs/primary_completion_results.md) and earlier
[retry sensitivity](docs/policy_retry_results.md). The separate three-scenario
external check is complete. Calibration fell short of the required coverage, so
the study uses the predeclared 0.20 margin and reports exploratory results.

Training pairs come from AI-generated candidate clauses and fixed, profile-weighted
AI assessments. Huzaifa and Alex reviewed 50 selected pair comparisons across 32
briefs as a quality audit. Their approved objective exclusions removed nine pairs
before training. The final evaluation uses the 30 held-out briefs. Public
RedlineBench clauses appear only in the separate three-scenario external check.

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
