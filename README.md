# RedlineAlign

RedlineAlign studies whether language models can adapt contract revisions to
negotiation priorities. We train Qwen3-4B with conditional, pooled and
shuffled-profile DPO using 200 fictional SaaS scenarios, then compare the
conditional model with a profile-prompted base on 100 additional test contexts.

## Results

| Comparison | Test contexts | Win score | 95% CI |
| --- | ---: | ---: | ---: |
| Conditional vs. base, 229 training pairs | 100 | 49.00% | [47.00%, 50.88%] |
| Conditional vs. pooled, 67 training pairs | 30 | 48.75% | [44.58%, 52.92%] |
| Conditional vs. pooled, 229 training pairs | 30 | 51.67% | [48.33%, 55.00%] |

Lowering the pair-selection margin from 0.20 to 0.05 preserves nine clause pairs
with opposing profile preferences, compared with none at the higher margin.
Training coverage increases from 38 to 82 contexts. The policy comparisons show
no clear advantage from conditioning under these settings.

The 100-context evaluation contains 400 comparisons and 700 completed primary
and audit judgments. It addresses the pre-analysis feedback on the primary
baseline and held-out sample size. We also report an adapted RedlineBench check and author
reviews. See [results](docs/results.md) and [methods](docs/data.md) for the findings,
calibration limits and evaluation design.

Alex's [v2 experiments](docs/v2/README.md) examine alternative labels, training
objectives and profile-following behavior. They use a separate direction score.

## Workflow

![RedlineAlign workflow](docs/figures/workflow.png)

*Preference construction and matched training comparisons on the 200-scenario corpus. The diagram shows the 67-pair setting; the 229-pair setting uses the same procedure. A separate primary evaluation compares the 229-pair conditional policies with the profile-prompted base on 100 additional transactions.*

## Setup

Use Python 3.12 and uv:

```bash
uv sync --locked
make check
make quickstart
make reproduce
make analyze
```

The quickstart, result replay and analysis export run offline. Model calls require
`OPENROUTER_API_KEY` in `.env`; GPU training uses the separate pinned training
environment. See [reproduction](docs/reproduction.md) for commands and compute.

## Layout

| Path | Contents |
| --- | --- |
| `src/redline_align/` | Construction, preference rules, training and evaluation |
| `configs/`, `prompts/` | Settings and prompt templates |
| `scripts/` | Execution and analysis entry points |
| `tests/`, `data/fixtures/` | Tests and demonstration inputs |
| `data/study/` | Results and evidence for offline replay |
| `docs/` | Methods, results and reproduction guides |
| `src/redline_align/v2/`, `docs/v2/` | Separate v2 implementation and documentation |
| `runs/` | Ignored local experiment outputs |

Original code uses MIT. Original synthetic data and annotations use CC BY 4.0.
Third-party terms remain in the [license notice](licenses/NOTICE.md).
