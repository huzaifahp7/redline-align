# RedlineAlign

A study of preference-conditioned DPO for fictional contract redlining. We compare
conditional, pooled and shuffled-profile policies using matched data and training settings.

## Main results

Reducing the preference margin retains more training examples and restores opposing
profile labels. **Neither training set establishes a clear conditioning advantage.**

| Training set | Contexts | Pairs with opposing labels | Conditional vs. pooled win score | 95% CI |
| --- | ---: | ---: | ---: | ---: |
| 67 pairs, margin 0.20 | 38 | 0 | 48.75% | [44.58%, 52.92%] |
| 229 pairs, margin 0.05 | 82 | 9 | 51.67% | [48.33%, 55.00%] |

The larger-data follow-up reuses the original 30 test transactions. All results
are exploratory because calibration did not meet the required coverage. The
follow-up changes the margin, data composition and number of updates together.

We also evaluate 15 RedlineBench clauses from three negotiations and compare
rubric grading with direct ranking. Read the [results](docs/results.md) for these
findings, baseline comparisons and human review.

## Original study workflow

![RedlineAlign workflow](docs/figures/workflow.png)

*Completed workflow. Calibration coverage failed, so all analyses are exploratory. The starred score is the recovered primary sensitivity estimate with a 95% transaction-bootstrap interval. The external check covers 15 clauses from three RedlineBench negotiations and reports no full benchmark score.*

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
