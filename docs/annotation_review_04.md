# Pilot v4 R2: separate author candidate reviews

Received 2026-12-01 (America/Los_Angeles) in one user message containing separately
attributed Huzaifa and Alex submissions. Each explicitly reports reviewing separately
from the other reviewer and not seeing individual AI verdicts beforehand. Aggregate
pilot findings had already been shared in chat. The chat presented a condensed brief
and the exact candidate clauses, with the full four-item packet linked. The exact
materials each reviewer opened cannot be independently verified. Preserve this
reported provenance rather than claiming unexposed or experimentally verified blinding.

The two original texts are archived in
`runs/pilot-v4/blinded_review/responses/`. The tracked
[structured record](annotation_review_04.json) includes their original text, labels,
reasons, source hashes, and a comparison with the saved AI passes. Candidate clauses
were checked against the original packet and candidate records. This is one
development case, not the main-study 50-pair audit or professional validation.

## Original labels

| Reviewer | Scenario | A | B | Protect | Close | Confidence |
| --- | --- | --- | --- | --- | --- | --- |
| Huzaifa | C | V | U | SKIP | SKIP | Medium |
| Alex | C | V | U | SKIP | SKIP | Medium |

Both reviewers identify uncertainty over whether B's sentence, "This reimbursement
is not a guaranteed payment," qualifies the ceiling or weakens the mandatory
reimbursement duty. Their label remains **U**, not a newly inferred fail. Alex also
flags B's addition of "directly" to causation, unspecified verification mechanics,
and the effect of A's opening verification condition on advance notice. He retains
**C** for the scenario and **V** for A despite those caveats; the importer does not
silently change his categorical decisions based on narrative concerns.

The original categorical fields match on this one case. The two SKIP entries are
procedural agreement about ineligibility for ranking, not agreement on a preferred
candidate, a tie, or evidence of no underlying trade-off. There are **zero observed
human profile rankings and zero observed human reversals** in this submission.
Multiple fields and two reviewers do not turn this single case into independent
population-reliability observations.

## Compare only this completed review item with saved AI judgments

| Candidate | Human labels | AI first pass | AI repeat |
| --- | --- | --- | --- |
| A | V from both | Excluded: HC-02 uncertain | Excluded: HC-01 and HC-02 fail |
| B | U from both | Valid; all constraints pass | Valid; all constraints pass |

The AI first pass questions whether A's notice duty is conditional on verification.
The repeat also reads "failure caused by LedgerBridge Software" as a narrower
supplier-causation requirement than a failure of the supplier's software. Alex
mentions a related sequencing concern but still labels A valid. Both AI passes
read B's non-guarantee wording as consistent with actual-cost reimbursement and
the permitted ceiling. Both humans instead mark that wording uncertain.

This is a substantive human--AI interpretation disagreement, not an established
error rate or adjudicated legal answer. Repeated AI validity agrees within this
pair, while human labels differ from that repeated result. A's underlying constraint
findings also change across AI passes even though its exclusion status is stable.
The case illustrates why repeat consistency alone cannot resolve measurement validity.

Under the original AI pair rule, A was excluded, so this A/B pair did not supply a
valid preference comparison. Under these human labels, B is uncertain, so both
human rankings are correctly skipped. Neither route establishes a reversal for
the original text. No original AI labels, candidate text, report counts, weights,
calibration thresholds, or study inputs are overwritten by this import.

## Conditional prediction is separate evidence

Huzaifa identifies A's $10,000 ceiling as a compromise and B's $20,000 ceiling as
greater financial cover, while requiring clarification of B. He does not submit
a ranked preference after a hypothetical edit.

Alex predicts that, **if** B's non-guarantee sentence were fixed to refer to the
ceiling, B would probably win Protect and A would probably win Close. This is a
useful hypothesis for a new development comparison. It is not a submitted ranking
of the original candidates, an annotation of an actual repaired candidate, or a
confirmed profile reversal. His additional causation and verification concerns
also remain recorded; one wording edit cannot be assumed to resolve all of them.

## Next review

Complete the original packet's R1, R3, and R4 separately before discussing their
individual AI judgments. R3 is the next queued item; keep its original clauses
and labels unchanged. Preserve these reviews before any optional new comparison
that controls the mandatory reimbursement language and varies an allowed commercial
term. A repaired version would have a new ID and recorded prior exposure. Do not
select only cases expected to reverse, convert SKIP to a tie, or fit weights to
these observations. Any rubric change needs a prospective amendment and new
evaluation examples; this reviewed case would remain development data.
