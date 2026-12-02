# Grading versus direct ranking: completed development diagnostic

The [prospective plan](measurement_v1_plan.md) and implementation were committed
as `dd70f9f` before the first paid request. The complete case-level report is in
`data/release/measurement-v1/report.json`, alongside the processed observations,
frozen review packet and source hashes. Raw responses and the original source
snapshot remain in `runs/measurement-v1/`. This is a development diagnostic,
excluded from main-study calibration, training and test data.

## Coverage and cost

| Quantity | Observed |
| --- | ---: |
| Preselected slots | 12 |
| Structurally valid, audit-accepted new briefs | 11 |
| Duplicate flags against the declared comparison corpora or within the batch | 0 |
| Complete candidate pairs | 11 |
| Single-candidate grading assessments | 44 |
| Direct profile judgments | 88 |
| HTTP attempts | 177 |
| Reported and accounted cost | USD 1.46768124 |
| Unsettled cost reservations | USD 0 |

The third termination specification used an undeclared placeholder and failed
schema validation. It was not repaired or replaced. All 22 candidate requests and
all 132 judgment requests for the remaining eleven briefs succeeded. Thus the
conditional measurement grid is complete, while the original twelve-slot plan
has one explicit shortfall. No additional requests were made to fill it. The
original USD 5 diagnostic cap and USD 100 total allowance were unchanged.

## Results under the declared counting rules

Among eleven complete pairs, direct rankings produce **six stable profile
reversals, two stable ties for both profiles, one pair with a mixed Close judgment,
and two consistently skipped pairs**. A stable result requires agreement across
both repeats and both presentation orders. Eight pairs are stably rankable under
both profiles; six of those eight reverse. Reporting six of eleven complete pairs
alongside that conditional denominator avoids hiding excluded or mixed cases.

The primary score-compression diagnostic is more limited:

- Two pairs have both candidates valid and identical five-dimensional grades in
  both grading passes.
- One of those pairs also ties under both direct profiles.
- The other has a stable direct Protect preference, but Close yields one TIE and
  three preferences for the other candidate. It remains **MIXED**, without a
  majority-vote label.
- Therefore **one of two** consistently grade-tied pairs has a stable direct
  preference for at least one profile, and **zero of two** has a stable direct
  profile reversal. The stronger identical-vector/reversal hypothesis did not
  replicate in this small fresh batch.

Weighted grades produce three raw profile reversals with the same directions
in both grading passes. All three also reverse stably under direct ranking.
Only one weighted reversal has both profile gaps strictly above 0.05; that same
case clears 0.10, and none clears 0.20. These are descriptive local gap checks,
not a passed study calibration gate or a new margin selection. The remaining
three stable direct reversals have a common winner under the weighted grades.

Across complete direct comparisons, A/B-order agreement is 43/44 including SKIP,
or 35/36 when both comparisons are rankable. Same-order repeat agreement has
the same counts. These are dependent profile/pass/order comparisons on eleven
cases, not 44 independent reliability observations or evidence of human correctness.

## What the evidence suggests

The result supports the presence of profile-dependent choices in these generated
examples. It does not establish a trained-policy benefit, professional validity,
or that direct ranking is a better ground truth.

The differences between methods have more than one source. In the restoration
ceiling case, single-candidate grading gives both alternatives the same
counterparty-acceptability category even though their ceilings differ. Direct
ranking distinguishes the smaller requested supplier concession for Close. In
the notice-period case, both alternatives receive the highest protection and
commercial-alignment grades, while direct Protect ranking distinguishes the
supplier's additional planning time. These are plausible losses of resolution
within categories even though the full feature vectors are not identical.

There is also possible **construct drift** between the methods. In the payment-
deadline case, direct Close reasoning favors movement toward the counterparty's
requested deadline as a stronger closing path. The fixed grading anchor gives
both candidates maximum deal-closing credit for selecting a permitted, actionable
deadline; counterparty concessions are scored separately. Direct qualitative
weighting therefore cannot be assumed to implement the same numerical utility
as the weighted 0/1/2 grades. Human review should inspect whether it is capturing
a useful distinction, changing the meaning of closing, or double-counting a
counterparty concession.

One case has an eligibility disagreement between methods. A candidate selects
1095 days when the brief offers only 730 or 1460. The first grading pass accepts
it; the repeat and all direct judgments exclude it. The numerical range did not
make every intermediate value an allowed alternative. A second case is excluded
by both methods. There were no candidate-eligibility changes across the direct
profiles in this run. These findings remain model assessments, not adjudicated
human labels.

## Decision and remaining gates

Keep the primary study's current weights, grading prompt, eligibility rule and
calibration requirements unchanged. Preserve direct ranking as a development
measurement comparison rather than silently substituting its labels. The next
human measurement check is the already frozen eleven-pair packet, preferably
reviewed separately before consulting individual AI results. Its pairs were
fixed before scoring; none was selected for a reversal or disagreement. Preserve
every outcome, including ties and SKIP. These reviews would remain development
data and would not replace the main 50-pair training audit.

After that check, any revision to grading anchors or the interpretation of closing
needs an explicit amendment and new evaluation examples. The main calibration
and actual L4 smoke result still precede the six DPO jobs. This diagnostic does
not justify changing weights merely to increase reversal yield.

Separately, the user approved explicit reimbursement and verification requirements
for future R2/R4 versions. The [new development pairs](validity_clarifications_v1.md)
have new IDs and no assigned human or AI labels. They did not enter this run.
Original pilot data, reviews and main-study inputs remain unchanged.

## Verification

The release exporter verified every frozen input hash and reproduced the report
from saved assessments and canonicalized rankings before copying the processed
files. It rejects a changed report or an overwrite of a different release.
Tests cover reversed labels and validity, both-valid/SKIP enforcement, incomplete
grids, mixed outcomes, case denominators, cached replay, changed-input rejection,
and report corruption. Repository checks pass; the run performed no GPU training
or manuscript updates.
