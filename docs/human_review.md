# Human review

## Completed training-pair audit

Huzaifa and Alex separately reviewed T01-T50 on December 2, 2026. The packet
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

## Pending generated-output audit

The fixed H01-H30 packet covers 19 test transactions and was selected before
output generation. It is a coverage sample, rather than a uniform random sample.
Both authors should review separately, recording V/I/U validity, confidence,
constraint IDs and how the clause fits the stated priorities. Review the rationale
against the clause as well. Preserve uncertainty and disagreement.

The full packet is `runs/policy-human-review-20261203/packet.md`; its sharing ZIP is
`dist/redline-align-policy-human-review.zip`. All 30 items were also delivered in
chat on December 3, 2026, with shortened background, unchanged constraints and
generated text, and cross-references for repeated briefs. Reviewers should disclose
which rendering they used and any assistance or exposure. No test-review results
are claimed until submissions arrive. Keep private arm mappings and AI verdicts
separate from the author-facing packet.

Original dated review notes and receipts are retained in the
[development archive](../archive/README.md). Aggregate training agreement and the
pending test-review status are in [results.json](../data/study/results.json).
