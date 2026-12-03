# RedlineAlign

Codebase for preference-conditioned contract redlining. The study compares conditional DPO, profile-omitted pooled DPO, a shuffled-profile control, and the unchanged base model.

**Status (2026-12-03):** all 200 main-study scenarios are constructed and screened,
with the declared 140/30/30 split. Candidate collection returned 679 parsed outputs
from 680 requests. Calibration is complete but lacks the required pair/context
coverage; the fixed 0.20 fallback and exploratory interpretation apply. Scoring is
complete: 76 training pairs from 40 contexts and 19 validation pairs. No opposing
profile labels survive jointly in the retained training set. See the
[main collection results](docs/study_v4_results.md). The six actual DPO jobs are
running on Modal L4; held-out policy outcomes remain unobserved.

The T4 FP16 engineering smoke passed. A separate [workload check](docs/gpu_training.md)
now covers the observed longer completions and has passed on L4 BF16, including
adapter updates, reference invariance and save/reload agreement (7.44 GiB peak). Both
authors' [50-item submissions and wording-only assistance disclosures are preserved](docs/annotation_review_06.md).
Huzaifa approved three conservative candidate exclusions, leaving **67 training
pairs across 38 contexts**. The reviewed freeze and all six matched datasets are
ready; no pairs were removed by the common length filter. The [task list](docs/tasks.md)
tracks the Modal L4 workload check and actual experiments. The user requested a
draft by tonight; empirical claims remain limited to completed evidence.

As of 2026-12-01, [v4](docs/pilot_v4_results.md) has 12/12 audit-accepted structured
scenarios, 45 parsed candidates, and 90 assessments. Three candidate transport
requests failed. Preference calibration still lacks the required evidence.
The [main collection plan](docs/study_collection_plan.md) preserves that gate.
The [L4 smoke test](docs/gpu_training.md) passed before study training started.

Both authors' [12-scenario reviews](docs/annotation_review_03.md) are now recorded.
They match on 9/12 coherence labels and 9/12 feasibility labels. Five scenarios
need author adjudication; three others share a coherent label from both authors
but were flagged by the automated audit. Those v3 adjudications remain pending.

Both authors' [complete v4 candidate reviews](docs/annotation_review_05.md) are
recorded. R1 favors A for both profiles; R2 remains unranked; R3 and R4 show
matching profile reversals from both authors. The AI grades tie on R3 and exclude
B on R4, identifying grading and validity-interpretation issues to investigate.
The [original R2 reviews](docs/annotation_review_04.md) remain separate from
Huzaifa's informed revision and Alex's carry-over. These are four development
cases; the main-study human audits and six DPO jobs remain pending.

The [grading-versus-ranking diagnostic](docs/measurement_v1_results.md) is complete:
11 fresh candidate pairs, 44 grading assessments and 88 direct judgments, for
USD 1.47. Direct ranking finds six stable profile reversals; weighted grades find
three raw reversals, with one clearing both profile margins at 0.05 or 0.10.
Neither of the two consistently grade-tied pairs has a stable direct reversal.
Both measurements are retained; primary study rules remain unchanged. The
[clarified R2/R4 versions](docs/validity_clarifications_v1.md) are separately saved
development drafts with author-approved requirements and no assigned review labels.

## Setup

Use Python 3.12 and [uv](https://docs.astral.sh/uv/). From the repository root:

```bash
uv sync --locked
uv run --locked redline-align doctor
make check
make quickstart
```

`uv.lock` records exact resolved versions. `requirements.txt` exports runtime
dependencies. For pip, in a Python 3.12 virtual environment:

```bash
python -m pip install -r requirements.txt
python -m pip install --no-deps -e .
redline-align quickstart
```

Development checks require the uv development group. Run commands from this
directory or use `redline-align --root /path/to/redline-align ...`.

## OpenRouter

Keep the existing `.env`. On a fresh checkout, create it from `.env.example` and
set `OPENROUTER_API_KEY`. Exported environment variables take precedence over the
file. Secrets and generated API artifacts are ignored by Git.

```bash
# Local key-presence check; no key output or network request.
uv run --locked redline-align doctor

# Read-only authentication and model-catalog checks; no paid inference.
uv run --locked redline-align doctor --online
```

The online check saves selected model metadata in `runs/preflight/` and fails if
authentication fails or a configured model is absent. Catalog presence alone does
not establish account access, endpoint parameter support, or snapshot stability.
Resolve those in a small pilot before freezing production settings.

The Python `OpenRouterClient.complete_json` method supports actual, billable JSON
completions, bounded retries, raw attempt logs, and caching. Every intentional judge
repeat requires a different `request_id`; reusing the same request replays its cache.
Malformed responses fail explicitly. The pilot command adds a durable run budget.

## Live pilot

```bash
# Offline plan: 12 scenarios + audits, 48 revisions, 96 assessments; $3.90 run budget.
uv run --locked redline-align pilot --dry-run

# Generate scenarios, then inspect runs/pilot-v3/scenarios.jsonl.
uv run --locked redline-align pilot --stop-after scenarios

# Continue the same run; completed requests are reused.
uv run --locked redline-align pilot
```

These live commands incur OpenRouter charges. `configs/pilot_v3.yaml` caps the current run at
$3.90 in reported charges plus conservative reservations and 180 HTTP attempts,
including retries. Provider token-price ceilings are sent on every request. Missing
cost information retains its reservation. The report distinguishes reported costs
from unsettled amounts; provider billing remains authoritative.

Inspect `runs/pilot-v3/report.md` and `report.json`. The report
covers schema failures, constraint validity, profile reversals, pair yield, and
repeat-label agreement with transaction-bootstrap intervals. Pilot data are excluded
from study training exports and cannot freeze the study's calibration margin.
See [pilot operation and recovery](docs/pilot.md).

V3's planned pair-review packet could not be created because two issue families
lack a complete candidate set; `blinded_review/selection_status.json` records why.
Start author review with `runs/pilot-v3/scenario_review/packet.md`, which presents
all 12 scenarios without AI verdicts. The [v3 results](docs/pilot_v3_results.md)
and [review priorities](docs/review_plan.md) explain the remaining measurement work.
The [v3 amendment](docs/pilot_v3_plan.md) preserves the prospective changes, and
the [v2 results](docs/pilot_results.md) preserve the preceding diagnostic outcomes.

## Offline quickstart

```bash
uv run --locked redline-align quickstart --output runs/quickstart
uv run --locked redline-align plan
uv run --locked redline-align validate PreferencePair runs/quickstart/pairs.jsonl
```

The demo splits 12 fictional scenarios, constructs preferences from assigned grades,
exports matched datasets, simulates blinded judgments, and calculates a transaction
bootstrap interval. Its outputs are:

```text
runs/quickstart/
├── manifest.json                   # Code/config/input hashes and environment
├── splits.json
├── pairs.jsonl
├── exclusions.jsonl
├── datasets/                       # Three arms, two seeds
├── policy_outputs.jsonl             # Simulated
├── judgments.jsonl                  # Simulated
├── evaluation_grid.json
└── report/
    ├── summary.json
    ├── comparison.csv
    ├── comparison.png
    └── comparison.pdf
```

This is a small CPU-only run; initial font setup may add overhead. No API key,
GPU, or model download is needed. Outputs explicitly identify themselves as
demonstrations and must never enter study data or findings.

## Organization

| Path | Responsibility |
| --- | --- |
| `configs/` | Study, model roles, training, evaluation, experiment registry |
| `prompts/` | Versioned generation, scoring, policy, comparison templates |
| `src/redline_align/schemas.py` | Validated records and cross-field invariants |
| `src/redline_align/artifacts.py` | Serialization, hashes, and manifests |
| `src/redline_align/providers.py` | OpenRouter transport, authentication, cache, retries |
| `src/redline_align/pilot.py` | Isolated, resumable live data orchestration |
| `src/redline_align/budget.py` | Durable cost reservations and request limits |
| `src/redline_align/pilot_report.py` | Pilot validity, reversal, and repeatability diagnostics |
| `src/redline_align/pilot_review.py` | Score-blind review sampling before assessments |
| `src/redline_align/data/` | Splits, duplicate screening, weighting, calibration, pairs |
| `src/redline_align/training/` | Matched dataset views and shared length filtering |
| `src/redline_align/evaluation/` | Blinding, validity precedence, statistics |
| `src/redline_align/analysis/` | Tables and figures from computed statistics |
| `data/fixtures/` | Committed fictional integration examples |
| `tests/` | Offline tests of scientific and operational failure modes |
| `docs/` | Protocol, decisions, data dictionary, reproduction, backlog |
| `runs/` | Ignored generated artifacts and raw provider responses |

## Protocol and reproduction

Read the [pre-analysis plan](docs/pre_analysis_plan.md) before collecting labels.
It specifies one primary comparison, six required training runs, two matched
seeds, fixed hyperparameters, calibration, blinding, and failure handling.
`redline-align plan` derives counts from the experiment registry.

The plan remains a draft until pilot settings, model revisions, data partitions,
calibration, and previous experimentation are recorded. See the
[decision log](docs/decisions.md), [implementation backlog](docs/tasks.md),
[data dictionary](docs/data_dictionary.md), and [reproduction guide](docs/reproduction.md).

```bash
make check          # Ruff, format check, offline tests
make requirements   # Regenerate the exact runtime dependency export
```

CI installs the locked environment, runs checks and quickstart, and verifies the
dependency export. Heavy GPU dependencies are pinned separately in
`training/requirements.txt`. The implemented trainer requires a reviewed data
bundle and a matching GPU smoke report covering every training row's token shape.
The passing T4 engineering trial used FP16; `configs/training.yaml` still declares
BF16 until one shared precision is recorded for all six jobs.

## Attribution and release

The intended trainer is [TRL](https://huggingface.co/docs/trl/dpo_trainer) with
[Qwen3-4B-Instruct-2507](https://huggingface.co/Qwen/Qwen3-4B-Instruct-2507).
External rubric checks will use [RedlineBench](https://github.com/crosbylegal/redline-bench).
Transport follows the [OpenRouter API reference](https://openrouter.ai/docs/api/reference/overview).
No benchmark data or model weights are bundled. Select repository and artifact
licenses before public distribution; a third-party license does not automatically
apply to this code.
