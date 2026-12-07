# RedlineAlign

RedlineAlign examines how language models can adapt contract revisions to different
negotiation priorities. Using 200 fictional SaaS scenarios, we compare
profile-conditioned DPO with pooled and shuffled-profile controls under matched
training settings.

## Main results

**Preference filtering shapes whether training preserves differences between client
priorities.** The stricter score-gap threshold retains no clause pair with opposite
winners under Protect and Close. Lowering the threshold preserves nine such pairs
and expands training coverage from 38 to 82 contexts.

| Training set | Contexts | Pairs with opposing labels | Conditional vs. pooled win score | 95% CI |
| --- | ---: | ---: | ---: | ---: |
| 67 pairs, margin 0.20 | 38 | 0 | 48.75% | [44.58%, 52.92%] |
| 229 pairs, margin 0.05 | 82 | 9 | 51.67% | [48.33%, 55.00%] |

Both confidence intervals include 50%, leaving the conditioning advantage unresolved.
These comparisons are exploratory: calibration fell short of the planned coverage,
and the larger-data follow-up reuses the same 30 test transactions while changing
pair selection, data composition and training updates.

A separate 11-pair diagnostic finds six stable profile reversals with direct ranking
and three with weighted rubric grades. Together, these findings show why personalized
alignment studies should check which preference differences survive both scoring
and filtering.

We also evaluate 15 RedlineBench clauses from three negotiations and review candidate
and generated clauses. See the [results](docs/results.md) for the external evaluation,
baseline comparisons and human review.

## Original study workflow

![RedlineAlign workflow](docs/figures/workflow.png)

*Completed workflow. The starred score is the recovered primary sensitivity estimate with a 95% transaction-bootstrap interval. The external check covers 15 clauses from three RedlineBench negotiations and reports no full benchmark score.*

## v2 study (in progress)

v2 asks why v1 found no conditioning advantage and tests fixes in stages: new labels
chosen for Protect/Close reversals, multi-judge grading, learning-rate and beta sweeps,
direction-based gates and SFT/RPO variants. It adds files only; the v1 pipeline and
results above are unchanged. Start with the [stage notes](docs/v2/STAGES.md), then the
[design](docs/v2/DESIGN.md) and [run book](docs/v2/README.md). Result tables are in
[docs/v2/results/](docs/v2/results/) and loss curves in [docs/v2/figures/](docs/v2/figures/).
Results are provisional until the confirmatory test is reported in the stage notes.

v2 GPU runs use Modal and are locked to one workspace in `configs/v2/modal.yaml`; change
`workspace` there before launching from another account (see [docs/v2/MODAL.md](docs/v2/MODAL.md)).
Run only the v2 tests with `uv run --locked pytest tests/v2`; `make check` runs v1 and v2.

## Run locally

Use Python 3.12 and uv:

```bash
uv sync --locked
make check
make quickstart
make reproduce
```

The quickstart and analysis replay use included inputs and make no model calls.
For actual model runs, follow the [reproduction guide](docs/reproduction.md). Store `OPENROUTER_API_KEY` in `.env`.
Credentials and generated experiment folders are ignored by Git.

## Layout

| Path | Contents |
| --- | --- |
| `src/redline_align/` | Data construction, preference rules, training and evaluation |
| `configs/`, `prompts/` | Experiment definitions and templates |
| `scripts/` | Packaging, execution and offline analysis entry points |
| `tests/`, `data/fixtures/` | Tests and offline demonstration inputs |
| `data/study/` | Results, training hashes and compressed study evidence |
| `docs/` | Methods, results and reproduction guides |
| `src/redline_align/v2/`, `tests/v2/` | v2 pipeline (`python -m redline_align.v2 <step>`) and its tests |
| `configs/v2/`, `prompts/v2/`, `scripts/v2_*.py` | v2 settings, templates, stage and Modal scripts |
| `docs/v2/` | v2 design, run book, Modal guide, stage notes, result tables and figures |
| `runs/` | Ignored experiment records and outputs |

Each training set uses six QLoRA jobs with Qwen3-4B-Instruct-2507, NVIDIA L4 GPUs
and seeds 17 and 29. The [dataset](docs/data.md) contains 200 synthetic SaaS briefs
split 140/30/30. Original code uses the MIT license; original synthetic data and
annotations use CC BY 4.0. See the [license notice](licenses/NOTICE.md).
