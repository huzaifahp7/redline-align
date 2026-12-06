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
| `runs/` | Ignored experiment records and outputs |

Each training set uses six QLoRA jobs with Qwen3-4B-Instruct-2507, NVIDIA L4 GPUs
and seeds 17 and 29. The [dataset](docs/data.md) contains 200 synthetic SaaS briefs
split 140/30/30. Original code uses the MIT license; original synthetic data and
annotations use CC BY 4.0. See the [license notice](licenses/NOTICE.md).
