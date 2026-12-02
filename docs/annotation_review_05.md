# Pilot v4: complete author candidate review and revision history

Received 2026-12-01 (America/Los_Angeles). Both authors have now supplied labels
for all four items in the original frozen packet. The
[structured record](annotation_review_05.json) retains their submitted wording,
normalized fields, exposure statements, source hashes, and saved AI comparisons.
Transcripts and per-reviewer records are also archived under
`runs/pilot-v4/blinded_review/responses/batch_05/`. Markdown layout is normalized;
Huzaifa's redundant malformed summary table is omitted. This is a transcription,
not a byte-for-byte chat export.

## Preserve the review history

The [original R2 submissions](annotation_review_04.json) and their response files
remain unchanged. Huzaifa explicitly reports that Alex's R2 reasoning and the
previous AI-assisted R2 assessment informed his revised submission. He reports
no private AI-audit verdict consultation and separate assessment of R1/R3/R4
from Alex's annotations. This is separate case review with disclosed R2 feedback
exposure, not a fully unexposed control.

Alex reports no prior exposure for R1/R3/R4, no AI verdict exposure, and an
unchanged carry-over of his earlier separate R2 review. His R2 categorical labels
do match the original. The wording differs: the new text predicts preferences
**if B is read as valid**, whereas the original predicted them **after editing**
the non-guarantee sentence. Both texts and conditions are preserved. Neither is
an observed ranking of the original pair. Exposure statements are self-reported;
the exact materials viewed cannot be independently verified.

There are six new reviewer-item observations (R1/R3/R4 from each author), one
informed R2 revision, and one reported R2 carry-over. Analyses use the two original
R2 observations once, alongside the six new observations. Later entries do not
increase the independent-review count or replace the original R2 evidence.

## Submitted labels and substantive meaning

The categorical labels below match between authors. Confidence differs.

| Item | Scenario | A | B | Protect | Close | Huzaifa confidence | Alex confidence |
| --- | --- | --- | --- | --- | --- | --- | --- |
| R1: confidentiality | C | V | V | A | A | High | Medium |
| R2: restoration reimbursement | C | V | U | SKIP | SKIP | Medium | Medium |
| R3: disputed overage payments | C | V | V | B | A | High | Medium |
| R4: post-termination access | C | V | V | B | A | High | Medium |

- **R1:** Both prefer five-year A for roadmap protection and matching the customer's
  request. Both acknowledge the cost of reciprocal duties; Alex calls Protect
  the softer judgment. A common winner is a legitimate result.
- **R2:** B's non-guarantee wording leaves its mandatory reimbursement duty
  uncertain to both reviewers. Keep both rankings SKIP. A hypothetical valid
  reading or repair is not an observed reversal.
- **R3:** Both prefer B's 50% interim payment for the represented supplier's cash
  flow, but A's full disputed-line withholding for accommodating the customer.
  Both retain the 30-day outside deadline. Alex notes B's undefined role names
  without changing his valid label.
- **R4:** Both prefer B's 60-day verification window for the represented customer's
  protection and A's 30-day window for accommodating the supplier's storage
  concerns. Alex treats Close as a softer judgment, acknowledging that 60 days
  might itself be a reasonable compromise.

Thus, **two of three human-rankable distinct cases have observed profile
reversals, each reported by both authors**. R2 is excluded from that denominator:
SKIP is neither a tie nor an observed absence of a trade-off. Four matching cases
are descriptive development evidence, not a population agreement estimate.
The two raters do not turn two reversal cases into four independent cases.

## Compare with the saved AI assessments

Both reviewers' case labels were received before making this comparison for
R1/R3/R4. The two saved AI passes have the following results:

| Item | Human profile choices | AI result in both passes | Interpretation |
| --- | --- | --- | --- |
| R1 | A / A | Both valid; weighted A / A | Direction agrees; gaps are small |
| R2 | SKIP / SKIP | A excluded; B valid | Both routes skip, for different validity reasons |
| R3 | B / A | Both valid; identical five-dimensional grades | Human distinction is lost in the score representation |
| R4 | B / A | A valid; B excluded under HC-02 | Validity interpretation blocks the AI pair |

R1's weighted A-minus-B gaps are 0.050 for Protect and 0.075 for Close in both
passes. The strict `gap > margin` rule excludes Protect at margin 0.05 and allows
Close through that gap check; neither passes at 0.10 or 0.20. These are local gap
checks, not evidence that the global calibration gate or context pair cap passes.

For R3, both candidates receive grades `(2, 2, 2, 1, 2)` in the order client
protection, commercial alignment, negotiation quality, counterparty acceptability,
and deal closing. Their scores tie at 0.95 for Protect and 0.925 for Close in
both passes. The AI's own explanations recognize full withholding versus 50%
payment, but assign the same categories. **Changing weights alone cannot separate
identical feature vectors.** This points to a limitation of the grading anchors
or granularity for this comparison; it does not establish that every tie is wrong.

For R4, both AI passes reject B's HC-02 compliance because access for the
"sole purpose of verifying catalogue completeness" might exclude accuracy or
image-integrity checks. Both humans accept it as meeting verification access
in this brief. This is a substantive scope-interpretation disagreement, not an
adjudicated error. No eligible AI preference is inferred from an excluded
candidate's soft scores. The detailed R2 disagreement remains in review 04.

Direct human profile choices and weighted single-candidate AI grades use different
elicitation methods. These comparisons diagnose potential measurement problems;
agreement between two authors does not establish professional ground truth or
justify replacing the saved labels.

## Next experimental priorities

1. Resolve the R2 and R4 scope questions explicitly, preserving original judgments
   and any later adjudication separately. Any clarified brief or repaired candidate
   needs a new version and must not retroactively repair this packet.
2. Before bulk preference labeling, predeclare a separate development diagnostic
   comparing dimension grades with direct pairwise profile rankings on fresh,
   preselected cases. Include common-winner, tie, and unrankable outcomes. Check
   whether observable cash-flow, duration, and burden differences survive grading;
   do not tune weights to force these four cases to reverse. Evaluate any revised
   rubric on new cases before changing main-study labeling inputs.
3. Complete the L4 engineering smoke test, then the main calibration and 50-pair
   training audit before the six matched DPO jobs. These development reviews do
   not fill the main audit or demonstrate a trained-policy benefit.

No candidate, AI judgment, pilot report count, profile weight, margin, or study
input is changed by this import. The source packet, all eight clauses, saved AI
artifacts, and original R2 records were checked against their hashes. Main-study
training and test-output results remain unavailable; manuscript work remains paused.
