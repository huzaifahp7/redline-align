# Main training-pair submissions — 2026-12-02 reviews

Huzaifa and Alex have each submitted all 50 items, giving 100 reviewer-item
observations. Every label, reason, confidence rating, review date and original
exposure declaration is preserved. The remaining T11–T50 submissions were joined
to the previously date-confirmed T01–T10 records; original messages and partial
records remain separate. The complete receipt and source hashes are in
[`collection/study_v4_audit_complete_submissions.json`](collection/study_v4_audit_complete_submissions.json).
The subsequent item-level exposure clarification is preserved in
[`collection/study_v4_audit_exposure_items.json`](collection/study_v4_audit_exposure_items.json).

Completeness does not establish a fully independent blind audit. Both authors
reported reviewing separately without seeing the other author's current labels
or individual AI verdicts. Huzaifa subsequently clarified: “Some exact clauses
were reviewed with AI earlier—I’ll identify the items”, then identified T19, T27,
T41 and T50. Candidate letters and kind of assistance are still unknown. Exact
clause/context matching also links T50 to T01 and T09, and T41 to T20. These three
additional items are possible shared-text overlaps, not additional self-reported
AI reviews. Both clarifications are recorded separately
and prevents the assembled submission from passing the blind-review gate. The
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

## Objective findings awaiting disposition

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
in. A prospective exclusion needs recorded author disposition and consistent
application to every affected training arm; original source data and annotations
must remain intact. Agreement on a concern is not itself an implemented exclusion.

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

Next, clarify Huzaifa's candidate scope and assistance type, resolve how the
required independent review will be satisfied, and record the objective
dispositions. The actual-workload GPU report is also outstanding. No AI agreement
report, label edit, exclusion, data freeze or DPO run has been performed from these
submissions. The study remains exploratory under its saved calibration rule.
