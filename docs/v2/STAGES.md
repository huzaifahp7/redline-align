# V2 results

The v2 study measures whether training makes Protect outputs more protective than
Close outputs. Scores below are direction scores, separate from the main study's
validity-first policy comparisons.

## Validation

| Training variant | Validation contexts | Best reported score | Base score |
| --- | ---: | ---: | ---: |
| Learning-rate and beta sweep | 16 | 0.469 | 0.625 |
| Menu-label and objective variants | 40 | 0.650 | 0.675 |
| Dimension-based pairs | 40 | 0.662 | 0.675 |
| Purpose-written contrasts | 40 | 0.675 | 0.675 |
| Expanded contrast set | 38 of 40 | 0.566 | 0.675 on all 40 |
| Judge-ranked base-model drafts | 40 | 0.675 | 0.675 |

No reported validation point estimate exceeds its base reference. The expanded
contrast row has two missing context scores, so its means use different coverage.
Full per-policy tables are in [results/](results/); settings and loss traces are
in [figures/run_summary.csv](figures/run_summary.csv) and
[figures/loss_curves.csv](figures/loss_curves.csv).

## Held-out direction evaluation

The selected policy is `s6_dpo_lo`, trained on 298 contrast pairs. Its primary
judgments are complete on both held-out sets.

| Set | Contexts | Base | Tuned | Tuned minus base, 95% CI |
| --- | ---: | ---: | ---: | --- |
| Test | 60 | 0.625 | 0.492 | -0.133 [-0.292, 0.017] |
| Set B | 73 | 0.623 | 0.521 | -0.103 [-0.219, 0.021] |
| Combined | 133 | 0.624 | 0.508 | -0.117 [-0.211, -0.019] |

The combined analysis extends the first test and favors the base on this measure.
It does not isolate a cause: training sets, objectives and update counts differ
across development variants. See the [test report](results/confirmatory_test/confirm_report.json)
and [set B report](results/heldout_b/heldout_b_report.json).

## External check

Seven policies are evaluated on first-turn RedlineBench inputs under three grading
regimes and majority voting. The common comparison contains 12 tasks from three
negotiations. Two judge requests are incomplete. No policy consistently exceeds
the base across profiles and rules. The [complete table](results/redlinebench/redlinebench_scores_with_s6.md)
reports each policy, coverage and common-task scores.

## Scoring scope

The saved v2 reports remain unchanged. Their audit aggregates include contexts
outside the selected sample, and the plain-text generation path does not preserve
truncation status. Corrected audit scores and a truncation check require the raw
outputs and judgments. The primary test reports contain no missing judgments.
These v2 summaries are separate from the fully replayed 100-context main evaluation.

## Compute

V2 used NVIDIA L4 GPUs through Modal and model requests through OpenRouter.
Reported total usage is approximately $188. Pinned dependencies and model IDs
are in the repository. See [methods](DESIGN.md) and [execution](MODAL.md).
