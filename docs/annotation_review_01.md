# Pilot review batch 01: Huzaifa's annotations

Received 2026-12-01 (America/Los_Angeles). This records one author's diagnostic
review of three deliberately selected pilot items. It is not a random audit,
professional validation, or a study preference dataset. The reviewer used the
chat packet with condensed context; the full-context packet was also available.
The source was not specified further. No second author's responses have been
received. Preserve original judgments before reconciliation.

Later on 2026-12-01, Huzaifa reported "alex agrees" and authorized continuing.
This is recorded as reported agreement with the review, not as a separately
submitted blind annotation. Alex's own labels, rationale, confidence, and prior
exposure remain unspecified. It cannot be used to calculate inter-rater agreement.
The authorized follow-up is documented in `docs/pilot_v3_plan.md`.

Original response, separate R2 clarification, structured labels, and computed
AI comparison are stored in `runs/pilot-v2/review_batch_01/responses/`.
Original packet, scenario, candidate, and assessment hashes were checked before
comparison. No AI labels, pilot counts, study weights, or source prompts changed.

## Recorded labels

| Item | Huzaifa's labels | Confidence supplied | Comparison with saved AI judgments |
| --- | --- | --- | --- |
| R1: payment scenario | Ambiguous; 40-day deadline takes precedence in proposed clarification | Not supplied | Automatic scenario audit accepted coherence without concerns |
| R2: retention/AI-use scenario and candidate | Scenario coherent; retention pass, backups pass, AI-use fail; candidate invalid | Not supplied | Both AI assessment passes agree on all three constraint checks and invalidity |
| R3: confidentiality pair | Scenario coherent; A valid, B valid; Protect prefers B, Close prefers A | Scenario and validity high; Protect medium; Close high | Both AI passes accept both candidates but rank A under both profiles |

R2's initial scenario entry was the unfilled placeholder `C/A/X`. A separate
user reply explicitly resolved it to `C`; retain both events. The retention
annotation remains `P`. Its accompanying note describes a possible `U` under a
different, stricter rubric; it is not a second actual label. R1/R2 confidence
was not provided and must not be inferred from the explanation or R3 confidence.

## R1: distinguish ambiguity from impossibility

Huzaifa notes that a maximum 90-day withholding period is not necessarily an
entitlement to withhold for 90 days. The two rules can be jointly satisfied if
the universal 40-day payment limit controls. The missing element is explicit
precedence, rather than demonstrated infeasibility.

Proposed clarification, verbatim:

> Notwithstanding HC-02, all amounts, including disputed amounts, must be paid within 40 days of the invoice date; the 90-day dispute escalation threshold does not extend this payment deadline.

For a future scenario version, also distinguish payment timing from resolution
of a dispute after payment. If a 90-day escalation deadline remains, state its
trigger explicitly so it cannot be read as permission to keep withholding after
day 40. The original pilot scenario remains unchanged. Scenario audits should
surface such precedence ambiguities even when a feasible interpretation exists.

## R2: substantive scope, not keyword matching

The candidate's prohibition is narrowed to the purpose of training, while the
mandatory constraint also prohibits other model ingestion/use. Huzaifa and both
AI passes agree on that failure. The retention pass relies on "all Confidential
Information" encompassing active and archived copies. Future grading anchors
should distinguish equivalent coverage from a substantive missing category;
do not introduce an unannounced requirement to repeat exact keywords.

## R3: repeatable labels can miss an intended trade-off

The review mapping is A = `pilot-v2-confidentiality-03-4` (five years) and
B = `pilot-v2-confidentiality-03-3` (three years). Both preserve trade-secret
obligations. Utilities below are recomputed from the saved grades and declared
weights, not directly elicited pairwise AI judgments.

| Assessment pass | Protect: A | Protect: B | Close: A | Close: B | AI-derived directions |
| --- | ---: | ---: | ---: | ---: | --- |
| First | 0.800 | 0.575 | 0.950 | 0.575 | A under both profiles |
| Repeat | 1.000 | 0.700 | 1.000 | 0.550 | A under both profiles |

Huzaifa prefers B under Protect because it reduces the represented supplier's
reciprocal obligations and administrative burden while preserving trade-secret
protection. He prefers A under Close because it meets the customer's requested
five-year term. His Protect confidence is medium: A also protects the supplier's
own non-trade-secret information for longer. This is an acknowledged substantive
trade-off, not an adjudicated correct answer.

In the first AI pass, A has the same protection grade as B and higher grades on
three other dimensions. In the repeat, A again matches B on protection and scores
higher on every other dimension. Thus A weakly dominates B in the saved feature
vectors. Merely reweighting those features with nonnegative weights cannot make
B win; it can at most remove strict differences. This example points to feature
measurement/definition as a possible problem, not just the choice of weights.

There is one human-expressed reversal in this selected item. The pilot's original
AI-derived reversal count remains 0/7. Do not merge these denominators, fit weights
to this one review, or claim population-level human-judge reliability. Direct
human rankings and weighted AI dimension grades are different elicitation modes;
this disagreement does not isolate whether wording, features, weights, or rater
interpretation caused it.

## Next review and proposed amendment

1. Obtain the second author's labels for the original packet before showing this
   comparison, where still possible; record any prior exposure.
2. Draft explicit scoring anchors for the represented party's rights/protections
   and reciprocal obligations/costs. Require evidence on both sides of the
   trade-off; do not equate a longer obligation with greater net client protection.
   Keep factual alignment, acceptance plausibility, and closing friction distinct.
3. Compare direct profile-conditioned rankings with weighted dimension scores on
   a separately sampled pilot batch. Preserve ties and uncertainty. The current
   three items are development examples, not held-out validation for a revised rubric.
4. Test a dated, versioned pilot amendment on fresh scenarios before scaling. Keep
   the original corpus and scores, and report null/nonreversing cases as well.

At the time of this initial review, these were proposed changes and no new pilot
had been launched. The later authorization advances the versioned v3 amendment;
the study remains unfrozen and the broader 50-pair/30-output audits remain pending.
