# Main training-pair submissions — 2026-12-02 reviews

Huzaifa and Alex have each submitted all 50 items, giving 100 reviewer-item
observations. Every label, reason, confidence rating, review date and original
exposure declaration is preserved. The remaining T11–T50 submissions were joined
to the previously date-confirmed T01–T10 records; original messages and partial
records remain separate. The complete receipt and source hashes are in
[`collection/study_v4_audit_complete_submissions.json`](collection/study_v4_audit_complete_submissions.json).
The subsequent item-level exposure clarification is preserved in
[`collection/study_v4_audit_exposure_items.json`](collection/study_v4_audit_exposure_items.json).
The final wording-only clarification is preserved in
[`collection/study_v4_audit_wording_assistance.json`](collection/study_v4_audit_wording_assistance.json).

Completeness does not establish a fully independent blind audit. Both authors
reported reviewing separately without seeing the other author's current labels
or individual AI verdicts. Huzaifa subsequently clarified: “Some exact clauses
were reviewed with AI earlier—I’ll identify the items”, then identified T19, T27,
T41 and T50, then confirmed “Only help interpreting the wording”, with no validity
or preference judgments. Exact
clause/context matching also links T50 to T01 and T09, and T41 to T20. These three
additional items are possible shared-text overlaps, not additional self-reported
AI reviews. All candidates in these seven items are conservatively flagged,
without guessing individual candidate exposure. All clarifications are preserved.
The judgment-blinding check now passes with this disclosed limitation; it does
not establish fully unassisted review. The
original no-individual-AI-verdicts declarations are retained; the clarification
does not establish access to the private audit mapping. Alex's disclosures are
unchanged. Candidate rationales were available to both reviewers.

## Descriptive agreement

These counts compare the submitted labels without opening the private mapping
or comparing either author with the AI-selected winners.

| Field | Agreements / eligible comparisons |
| --- | --- |
| Scenario coherence | 50/50 |
| Candidate validity, counting A and B separately | 99/100 |
| Preference where both reviewers considered the pair rankable | 41/44 |
| Preference where both reviewers chose a strict A/B winner | 36/37 |

All scenario labels are C. Six packet items have an objective concern from at
least one reviewer. They are excluded from the both-rankable denominator, not
deleted from the audit. The packet covers 32 contexts and 49 distinct unordered
pairs; repeated contexts and candidate texts mean these are not independent
observations. The fixed coverage sample and disclosed exposure do not support
an unqualified blind-validation or population-accuracy claim.

## Original objective findings and recorded disposition

The six occurrences reduce to three exact clause/context combinations:

| Case | Candidate occurrences | Original labels | Concern recorded by reviewers |
| --- | --- | --- | --- |
| O01 | T01 A, T09 B, T50 B | Both U | Whether permissive service/analytics wording excludes other internal purposes; Alex also identifies the disclosure-boundary wording. |
| O02 | T19 A, T27 B | Both I | The aggregate cap remains an unselected choice between USD 20,000 and USD 40,000. |
| O03 | T41 A | Huzaifa U; Alex V | The covered-lawsuit trigger omits “against the customer”; the authors differ on whether the remaining wording is sufficient. |

The local adjudication packet at
`runs/study-v4-recovery/author-audit/adjudication/packet-with-exposure-update.md`
includes the original
context, exact clauses and both authors' reasons. Its JSON and blank response
template preserve the grouping and source hashes. No decision has been filled
in the original template. Huzaifa subsequently authorized all three conservative
exclusions on 2026-12-03. T41's original disagreement remains unresolved; no new
consensus is attributed to Alex. The frozen pair file removes all nine existing
pairs containing those three source candidates, leaving 67 training pairs across
38 contexts and all 19 validation pairs. The original pair file, decisions and
reviews are preserved. See
[`collection/study_v4_objective_freeze.json`](collection/study_v4_objective_freeze.json).

## Subjective differences remain observations

| Item | Huzaifa | Alex |
| --- | --- | --- |
| T18 | B | A |
| T34 | A | Tie |
| T48 | Tie | A |

These concern the commercial effect of added pricing, post-export, or renewal
wording. Both authors marked both candidates valid. No consensus is required to
erase these preference differences, and they do not justify changing synthetic
labels to match an author or forcing a profile reversal.

All six matched datasets have been exported with 67 training pairs each and no
length exclusions. GPU qualification and all six training runs are complete;
see `collection/modal_training_results.json`. Original labels and agreement counts
are unchanged. The subsequent descriptive comparison
with the synthetic winner retains all 50 items per author:

| Reviewer | Same winner | Other winner | Tie | Uncertain preference | Not rankable |
| --- | --- | --- | --- | --- | --- |
| Huzaifa | 36 | 2 | 6 | 0 | 6 |
| Alex | 35 | 4 | 6 | 0 | 5 |

Among strict human choices only, this is 36/38 and 35/39 respectively; those
conditional denominators must not conceal ties or nonrankable cases. See
[`collection/study_v4_author_ai_agreement.json`](collection/study_v4_author_ai_agreement.json).
These are selected-sample descriptive comparisons with disclosed wording
assistance, not population accuracy estimates or unassisted validation. The
comparison does not relabel any subjective preference or change the separately
approved objective exclusions. The study remains exploratory under its saved
calibration rule.
