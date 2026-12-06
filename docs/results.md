# Results

**Lowering the score-gap threshold preserves more profile-dependent preferences,
but we find no clear conditioning advantage in either training setting.** All
results are exploratory because calibration did not meet the required coverage.

## Training data and main comparison

| Training set | Contexts | Protect / Close labels | Opposing clause pairs | Conditional wins / ties / pooled wins | Win score | 95% CI |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| 67 pairs, margin 0.20 | 38 | 24 / 43 | 0 | 8 / 101 / 11 | 48.75% | [44.58%, 52.92%] |
| 229 pairs, margin 0.05 | 82 | 116 / 113 | 9 | 11 / 102 / 7 | 51.67% | [48.33%, 55.00%] |

Each comparison covers 30 test transactions, two profiles and two seeds, giving
120 outcomes. Ties receive half credit. We bootstrap whole transactions to keep
related profiles and seeds together.

The larger-data experiment is a post hoc follow-up using the same test set. It
retains all 67 original training pairs and adds 162. We keep the validation set,
model, optimizer settings and two-epoch schedule fixed. The larger dataset increases
optimizer steps from 18 to 58. Since selection, composition and training effort
change together, these results do not isolate the effect of dataset size.

The original primary score includes four post hoc recovered judgments. Two saved
responses complete secondary/audit judgments in the follow-up; its primary comparison
needs no recovery. The evidence preserves the strict and completed analyses.

## Baseline comparisons

The 229-pair follow-up gives:

| Comparison | Wins / ties / losses | Win score | 95% CI |
| --- | ---: | ---: | ---: |
| Conditional vs. pooled | 11 / 102 / 7 | 51.67% | [48.33%, 55.00%] |
| Conditional vs. shuffled | 9 / 102 / 9 | 50.00% | [47.08%, 53.33%] |
| Conditional vs. base | 10 / 105 / 5 | 52.08% | [48.33%, 55.83%] |
| Pooled vs. base | 13 / 103 / 4 | 53.75% | [48.75%, 59.17%] |

All intervals include 50%. Conditional and pooled policies produce identical
clauses in 88/120 follow-up comparisons, compared with 91/120 originally. Both
clauses are invalid in 35 follow-up ties and 34 original ties. A tie therefore
does not necessarily indicate an acceptable revision.

The original secondary comparisons retain two missing outcomes each. Assigning
every missing outcome a win or a loss gives bounds of [47.08%, 48.75%] for
conditional vs. shuffled, [49.58%, 51.25%] for conditional vs. base and
[51.25%, 52.92%] for pooled vs. base. These bounds describe the possible effect
of missing outcomes and provide no estimate of sampling uncertainty.

## Preference supervision

Before filtering, 43 of 183 valid training clause pairs with strict rankings under
both profiles have opposite winners. The 0.20 margin and candidate exclusions
leave no pair with both opposing labels. The 0.05 margin retains nine such pairs
across six contexts. This shows how pair selection changes the direct evidence
of differing priorities available for training.

In a separate development diagnostic, direct ranking identifies six stable profile
reversals among 11 pairs. Weighted rubric grades identify three; only one clears
both profiles' 0.05 and 0.10 margins, and none clears 0.20. These results suggest
that scoring and filtering can lose preference distinctions. They do not establish
that direct rankings are more accurate. These cases remain outside training.

## External clause evaluation

We evaluate the original adapters on 15 clauses from three RedlineBench negotiations.
The additional 12 clauses produce the following results:

| Judge | Conditional wins | Ties | Pooled wins | Win score |
| --- | ---: | ---: | ---: | ---: |
| Primary | 18 | 13 | 17 | 51.04% |
| Audit | 21 | 15 | 12 | 59.38% |

Judges agree on 38/48 comparisons, with eight opposite strict preferences and two
tie-versus-strict disagreements. The initial three clauses give 6/2/4 under the
primary judge and 5/2/5 under the audit judge. The evidence remains sensitive to
the evaluator. These selected clauses share three source negotiations and use
shortened context, so they provide an adapted clause check rather than a full
RedlineBench score. See [external evaluation](external_check.md).

## Human review

The authors agree on 99/100 candidate-validity labels and 41/44 jointly rankable
preferences in the training audit. Their review of 30 original-model outputs
gives **26/30 validity agreement**: 19 jointly valid and seven jointly invalid.
Four disagreements remain unresolved. They also identify valid clauses that poorly
fit client priorities and rationales that misstate the requirements.

These descriptive author reviews include repeated clauses and prior assistance.
They do not establish professional legal validity or evaluate the follow-up models.
See [human review](human_review.md) for the labels and scope.

All numerical reports are in [results.json](../data/study/results.json) and
[external_expansion.json](../data/study/external_expansion.json).
`make reproduce` recalculates the results from saved observations without model calls.
