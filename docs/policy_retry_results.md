# Supplemental retry sensitivity

Post hoc analysis: one additional attempt recovered 1 of 9 selected missing judgments. The original analysis is preserved.

All results are exploratory. The evaluation contains 30 test transactions, two priority profiles and two matched training seeds. The calibration coverage requirement did not pass.

| Comparison | Usable / expected | Wins / ties / losses | Missing | Win score | Interval or bounds | Invalid left / right |
| --- | ---: | ---: | ---: | ---: | --- | ---: |
| Conditional vs. pooled | 117/120 | 8/98/11 | 3 | -- | [0.475, 0.500] bounds | 39/37 |
| Conditional vs. shuffled | 118/120 | 6/101/11 | 2 | -- | [0.471, 0.487] bounds | 42/39 |
| Conditional vs. base | 118/120 | 8/103/7 | 2 | -- | [0.496, 0.512] bounds | 41/37 |
| Pooled vs. base | 118/120 | 9/105/4 | 2 | -- | [0.512, 0.529] bounds | 38/38 |

Win scores give ties half credit. Complete comparisons receive 95% intervals from 10,000 transaction-level bootstrap resamples. For an incomplete grid, the bounds assign every missing result a loss or a win. Those bounds do not measure sampling uncertainty. No complete-grid estimate is reported in that case.

Invalidity counts refer to the completed pairwise judgments. An output can be assessed more than once. These counts are separate from unique-output rates.

In the primary comparison, 34 of 98 ties have both clauses judged invalid. The remaining ties have both clauses judged valid.

## Judge sensitivity

| Audit | Same winner / paired results | Opposite strict winners | Tie versus strict | Missing pairs |
| --- | ---: | ---: | ---: | ---: |
| Primary judge, order reversal | 111/117 | 0 | 6 | 11 |
| Across judges, original order | 119/124 | 0 | 5 | 4 |
| Audit judge, order reversal | 123/128 | 0 | 5 | 0 |
| Across judges, reversed order | 112/121 | 0 | 9 | 7 |

The judge audit covers eight selected transactions. Agreement describes evaluator consistency and does not establish professional correctness.

Numerical source SHA256: `0a41f44d34b0a89e50fa64fa3f21af13ba4f38f130657fb1266ab2c0647bea7f`.
