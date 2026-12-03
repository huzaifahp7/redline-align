# Study results

All comparisons are exploratory because calibration coverage failed.
The automated experiment is complete and paid work has stopped.

| Comparison | Wins / ties / losses | Missing | Score or missing-outcome bounds |
| --- | ---: | ---: | --- |
| Conditional vs. pooled, strict | 8 / 97 / 11 | 4 | [47.08%, 50.42%] bounds |
| Conditional vs. shuffled | 6 / 101 / 11 | 2 | [47.08%, 48.75%] bounds |
| Conditional vs. base | 8 / 103 / 7 | 2 | [49.58%, 51.25%] bounds |
| Pooled vs. base | 9 / 105 / 4 | 2 | [51.25%, 52.92%] bounds |
| Conditional vs. pooled, recovered | 8 / 101 / 11 | 0 | 48.75%, 95% CI [44.58%, 52.92%] |

Ties receive half credit. The completed interval resamples 30 transactions,
keeping both profiles and seeds together. Missing-outcome bounds assign every
missing judgment a win or a loss and do not measure sampling uncertainty.

## Recovery and remaining gaps

The original grid has 847 usable judgments and 17 missing. A separate nine-item
extra-attempt pass recovers one primary tie. Deterministic extraction of complete
terminal JSON from three preserved first responses completes the primary grid.
The original reports and every raw response remain unchanged. This recovery is
post hoc and does not change the exploratory interpretation.

The 13 remaining missing responses comprise two each for conditional/shuffled,
conditional/base and pooled/base, plus seven reversed-order primary-judge checks.
All 420 generated clauses and all six training runs are complete. Additional paid
attempts are unnecessary for reporting these bounds and limitations.

## Retained preference signal

Before the margin and cap, 43 of 183 valid training clause pairs with strict
rankings under both profiles reverse direction. After filtering, two pairs occur
under both profiles with the same winner. After the approved objective exclusions,
none of the final 67 pairs occurs under both profiles. The dataset therefore
contains no direct opposing-pair supervision for the conditional policy.

Conditional and pooled clauses are identical in 91/120 comparisons, while their
complete clause-and-rationale responses match in only 14/120. Among 101 primary
ties, 34 have both clauses judged invalid and 67 have both judged valid. These
observations support a limited effect on operative clauses. They do not isolate
why that effect is small. Data quantity, update budget, decoding and the joint
clause/rationale objective remain possible contributors.

The three-scenario external check gives primary-judge outcomes of 6 conditional
wins, 4 pooled wins and 2 ties; the second judge gives 5, 5 and 2. It supplies mixed
descriptive evidence, with no full benchmark score.

## Grading versus direct ranking

A separate development diagnostic completed 11 of 12 planned fresh pairs, with
44 grading assessments and 88 direct judgments. Direct rankings identify six
stable profile reversals, requiring agreement across both repeats and orders.
Weighted grades identify three reversals with matching directions in both passes.
Only one clears both profiles' 0.05 and 0.10 margins, and none clears 0.20.

The narrower primary hypothesis has limited support: among two pairs with
identical full grade vectors in both passes, one has a stable direct preference
for at least one profile, and neither has a stable direct profile reversal.
Method differences can reflect lost score resolution or changed interpretation
of the dimensions. Direct rankings have no established accuracy advantage.
These model-assessed development cases are excluded from the main study.

The [processed report](../data/release/measurement-v1/report.json) reproduces
from its saved observations using the frozen source snapshot. The
[prospective plan](measurement_v1_plan.md) preserves the original counting rules.

## Generated-output author audit

Both authors returned H01-H30. Alex labels 20 valid, seven invalid and three
uncertain; Huzaifa labels 19 valid, ten invalid and one uncertain. Exact agreement
is 26/30, comprising 19 jointly valid and seven jointly invalid. H06, H08, H19 and
H24 remain unresolved disagreements. The comments identify omitted safeguards,
poor priority fit in some valid clauses, and inaccurate rationale claims.

This coverage sample spans 19 transactions with repeated clauses. Profile-fit
comments remain qualitative; no arm-level estimate or population validity rate
is inferred. The [human-review record](human_review.md) preserves the reported
separate review, chat rendering, prior exposure and conflicting review chronology.
These annotations change no frozen test output or automated judgment.

## Sources and code review

[results.json](../data/study/results.json) consolidates the numerical reports and
source hashes. `make paper` regenerates the manuscript assets offline.
The [development archive](../archive/README.md) preserves the original individual
receipts and code-review record. The review verified all six adapters, all 847
usable original judgment mappings and an independent primary bootstrap calculation.
Both training-specific CPU checks passed in their pinned environment. No
result-changing defect was found in the reviewed critical study paths.
