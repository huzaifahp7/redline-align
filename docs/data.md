# Data and supervision

The main dataset consists of 200 AI-generated fictional SaaS negotiation briefs:
50 each for liability, termination, confidentiality and payment. The split is
140 training, 30 validation and 30 test contexts. These are research scenarios,
with no claim to sample executed commercial agreements.

The initial bounded construction accepted 192 scenarios. A separately documented
construction amendment filled eight remaining slots before labeling. The existing
accepted records were preserved. Structural validation, an automated semantic
audit and duplicate screening preceded candidate generation.

Two generators produced four proposed revisions per training/validation context.
There were 680 requests, 679 parsed candidates and 673 usable first assessments.
Twelve validation contexts supplied 48 candidates with two assessments each.
The complete 96-response calibration grid failed the minimum coverage requirement
at every declared margin:

| Margin | Direction agreement | Distinct pairs | Contexts |
| --- | ---: | ---: | ---: |
| 0.05 | 21/23 | 19 | 7 |
| 0.10 | 12/13 | 11 | 5 |
| 0.20 | 4/4 | 4 | 2 |

The predeclared fallback margin is 0.20, with exploratory interpretation.
First-pass valid candidates numbered 380/553 in training and 86/120 in validation.
The original filter retained 76 training pairs across 40 contexts and 19 validation
pairs across seven contexts. The [author audit](human_review.md) led to three
conservative candidate exclusions, removing nine training pairs.

The final freeze contains **67 training pairs across 38 contexts**, with 24 Protect
and 43 Close labels. Validation retains all 19 pairs. All six training views use
the same pair identities, with zero tokenizer-length exclusions. The 30 test briefs
are used only for final policy generation and evaluation.

Model identities, utility weights, sources and outcome counts are recorded in
`configs/`, `data/study/` and the [pre-analysis plan](pre_analysis_plan.md).
Raw scenarios, scores, original reviews and source snapshots remain under `runs/`.
The [archive](../archive/README.md) retains detailed construction and review history.
The [external check](external_check.md) uses separate public RedlineBench inputs.
