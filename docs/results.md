# Results

Preference filtering determines which differences between client priorities reach
training. Lowering the margin from 0.20 to 0.05 retains nine opposing clause pairs
and expands coverage from 38 to 82 contexts. The policy comparisons show no clear
conditioning advantage under the tested settings.

## Policy comparisons

| Training pairs | Comparison | Test contexts | Wins / ties / losses | Win score | 95% CI |
| --- | --- | ---: | ---: | ---: | ---: |
| 229 | Conditional vs. base | 100 | 15 / 362 / 23 | 49.00% | [47.00%, 50.88%] |
| 67 | Conditional vs. pooled | 30 | 8 / 101 / 11 | 48.75% | [44.58%, 52.92%] |
| 229 | Conditional vs. pooled | 30 | 11 / 102 / 7 | 51.67% | [48.33%, 55.00%] |
| 229 | Conditional vs. shuffled | 30 | 9 / 102 / 9 | 50.00% | [47.08%, 53.33%] |
| 229 | Conditional vs. base | 30 | 10 / 105 / 5 | 52.08% | [48.33%, 55.83%] |
| 229 | Pooled vs. base | 30 | 13 / 103 / 4 | 53.75% | [48.75%, 59.17%] |

Each transaction contributes two profiles and two seeds. Ties receive half credit;
95% intervals bootstrap whole transactions. All policies receive the target profile
at inference. The 100-context test is the primary conditional-versus-base comparison.
Its 400 comparisons and 300 audit judgments are complete.

Conditional and base clauses match in 334/400 fresh-test comparisons. Both clauses
are invalid in 117 ties; validity rates are 69.25% and 70.00%, respectively. On the
25 audit transactions, primary-judge order agreement is 93/100 and cross-judge
agreement in the initial order is 95/100.

## Preference supervision

| Margin | Training pairs | Contexts | Protect / Close | Opposing clause pairs |
| --- | ---: | ---: | ---: | ---: |
| 0.20 | 67 | 38 | 24 / 43 | 0 |
| 0.05 | 229 | 82 | 116 / 113 | 9 |

Before filtering, 43 valid clause pairs have opposite winners under the two
profiles. The stricter margin removes every pair with both opposing labels.
In a separate 11-pair diagnostic, direct ranking identifies six stable profile
reversals and weighted grades identify three. One graded reversal clears both
profiles' 0.05 and 0.10 margins; none clears 0.20. This measures lost distinctions
without establishing that direct ranking is more accurate.

## External and human review

The adapted RedlineBench check covers 15 clauses from three negotiations, using
the 67-pair adapters. On the 12-clause extension, the primary judge records
18 conditional wins, 13 ties and 17 pooled wins (51.04%). The audit judge records
21/15/12 (59.38%). Judge agreement is 38/48. The initial three clauses give 6/2/4
and 5/2/5, respectively. See [external evaluation](external_check.md) for scope.

The authors agree on 99/100 candidate-validity labels and 41/44 jointly rankable
training preferences. Output-review agreement is 26/30: 19 jointly valid and seven
jointly invalid, with four disagreements. Reviews identify omitted safeguards,
poor priority fit and misleading rationales. These descriptive author assessments
include repeated text and prior assistance. See [human review](human_review.md).

## Interpretation and reproduction

Calibration agreement exceeded 85%, but coverage missed the required 30 pairs and
eight contexts. The larger training set was selected after the 67-pair results,
reuses the 30-context test, and increases optimizer steps from 18 to 58. The fresh
100-context design was fixed before generating its outputs. These exploratory
analyses cannot isolate the effects of data quantity, composition and training effort.
The 67-pair comparison includes four judgments recovered after its initial analysis;
the archived records preserve both strict and completed results.

`make reproduce` rebuilds the results offline. Numerical reports are in
[results.json](../data/study/results.json),
[heldout_extension.json](../data/study/heldout_extension.json) and
[external_expansion.json](../data/study/external_expansion.json).
Alex's separate [v2 results](v2/STAGES.md) use a direction score and retain their
own evaluation scope.
