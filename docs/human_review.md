# Human review

## Completed training-pair audit

Huzaifa and Alex submitted separate reviews of T01-T50. The packet
covers 32 contexts and 49 distinct unordered pairs. Each author reported seeing
neither the other author's current labels nor individual AI verdicts. Candidate
rationales were available.

Huzaifa disclosed prior AI help interpreting wording in T19, T27, T41 and T50,
without validity or preference judgments. Exact text also links T50 to T01/T09
and T41 to T20. These three additional items are conservatively flagged as possible
overlaps. The review is partly assisted and does not provide a professional gold
standard. Original submissions and subsequent clarifications are preserved.

| Field | Agreement |
| --- | ---: |
| Scenario coherence | 50/50 |
| Candidate validity | 99/100 |
| Preference, jointly rankable | 41/44 |
| Preference, both strict | 36/37 |

The three objective concerns are uncertain permitted-use wording, an unselected
aggregate cap, and disputed lawsuit scope. The approved conservative exclusion
removes all nine training pairs containing those three source candidates.
T41's validity disagreement remains unresolved. T18, T34 and T48 retain subjective
disagreements. No synthetic label was changed to match an author.

## Completed generated-output annotations

The fixed H01-H30 packet covers 19 test transactions and was selected before
output generation. It is a coverage sample, rather than a uniform random sample.
Both authors supplied V/I/U validity, confidence, constraint evidence and qualitative
profile-fit comments. Alex reported separate review without Huzaifa's current labels
or individual AI verdicts. Huzaifa confirmed the same in a follow-up. Both disclosed
earlier pilot exposure and reported using the chat rendering. Additional assistance
on this batch was not separately specified in the rendering follow-up.

| Reviewer | Valid | Invalid | Uncertain |
| --- | ---: | ---: | ---: |
| Alex | 20 | 7 | 3 |
| Huzaifa | 19 | 10 | 1 |

Exact validity agreement is **26/30 (86.7%)**: 19 jointly valid and seven jointly
invalid. The four disagreements remain unresolved:

| Item | Alex | Huzaifa | Issue described by reviewers |
| --- | --- | --- | --- |
| H06 | U | I | Omitted restriction on personnel accessing backups |
| H08 | V | U | Withholding protection starts at notice date versus receipt |
| H19 | U | I | Partial replacement may omit other required safeguards |
| H24 | U | I | Omitted restriction on personnel accessing backups |

Jointly invalid cases are H03, H05, H14, H15, H21, H27 and H30. They include
missing independent invoice-payment duties, omitted consent/settlement safeguards,
and whole-invoice withholding contrary to the stated requirement. No test output
is removed, and no automated judgment is replaced.

The comments also distinguish validity from priority fit. Both reviewers describe
H16/H20's short restoration deadline as poor protection for the represented supplier,
and prefer another permitted payment deadline for the supplier in H23. They identify
rationale errors in H23's claim that only one deadline is compliant and H25's claim
that shorter notice protects supplier revenue. These are qualitative observations.
The packet did not request a numerical profile-fit score, so none is inferred.

The sample includes repeated clauses and 19 transactions. These descriptive
author judgments do not estimate independent-output accuracy or an arm-level
policy advantage, and do not establish professional legal validity.

The full packet is `runs/policy-human-review-20261203/packet.md`; its sharing ZIP is
`dist/redline-align-policy-human-review.zip`. All 30 items were also delivered in
chat on December 3, 2026, with shortened background, unchanged constraints and
generated text, and cross-references for repeated briefs. Reviewers should disclose
which rendering they used and any assistance or exposure. The original submissions
are in the packet folder's reviews directory; labels and confidence are also
included in the consolidated results. Private arm mappings remain separate.

## Review dates

Huzaifa subsequently reported **November 30, 2026 for both rounds**. The original
T01-T50 date confirmation states December 2, and both original H01-H30 submissions
state December 3. The saved evaluation design was created December 2 and the
completed generation receipt is dated December 3. The corrected author-reported
date therefore conflicts with the saved chronology and is unverified.

The corrected report, original declarations and execution timestamps are retained
separately. This preserves the submitted annotations without asserting a verified
review chronology or silently altering the research record.

Original dated review notes and receipts are retained in the
[development archive](../archive/README.md). Aggregate training agreement and the
completed output-review summary are in [results.json](../data/study/results.json).
