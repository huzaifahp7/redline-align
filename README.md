# RedlineAlign

A study of preference-conditioned DPO for fictional contract redlining.
Conditional, pooled and shuffled-profile policies use the same preference pairs.

## Result

The completed exploratory primary comparison has 8 conditional wins, 101 ties
and 11 pooled wins: **48.75%**, with a 95% transaction-bootstrap interval of
**44.58% to 52.92%**. This includes a disclosed post hoc format recovery.
The original strict analysis is preserved alongside it.

The final 67 training pairs contain no opposing labels for the same clause pair.
Conditional and pooled models produce identical clauses in 91/120 comparisons,
and 34 primary ties have both clauses judged invalid. The automated experiments
are complete. Both authors reviewed 30 test outputs, agreeing on 26 validity
labels: 19 jointly valid, seven jointly invalid and four unresolved disagreements.
Both rounds have a corrected author-reported review date of November 30, 2026;
the [review record](docs/human_review.md) preserves the conflicting chronology.

Read the [results](docs/results.md), [data description](docs/data.md),
[pre-analysis plan](docs/pre_analysis_plan.md) and [manuscript](paper/main.tex).

## Run locally

Use Python 3.12 and uv:

```bash
uv sync --locked
make check
make quickstart
make plan
make paper
```

The quickstart and manuscript build use committed inputs and make no model calls.
The PDF build requires LaTeX with `latexmk`. For actual model runs, follow the
[reproduction guide](docs/reproduction.md). Store `OPENROUTER_API_KEY` in `.env`;
credentials and generated experiment folders are ignored by Git.

## Layout

| Path | Contents |
| --- | --- |
| `src/redline_align/` | Data construction, preference rules, training and evaluation |
| `configs/`, `prompts/` | Experiment definitions and templates |
| `scripts/` | Packaging, execution and offline analysis entry points |
| `tests/`, `data/fixtures/` | Tests and offline demonstration inputs |
| `data/study/` | Current results and training artifact hashes |
| `paper/` | Manuscript, bibliography and generated tables/figure |
| `docs/` | Methods, results and reproduction guides |
| `archive/` | Dated development records and retired tools |
| `runs/`, `dist/` | Ignored raw experiment records, weights and local packages |

Six QLoRA jobs used Qwen3-4B-Instruct-2507 on L4, with seeds 17 and 29.
The dataset contains 200 synthetic SaaS briefs split 140/30/30. Public RedlineBench
inputs appear only in a separate three-scenario external check. See the
[human-review record](docs/human_review.md) for assistance disclosures and exclusions.
Public packaging and artifact licensing remain pending. The [checklist](docs/tasks.md)
tracks the remaining submission work.
