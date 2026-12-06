# Human review

## Training-pair review

Huzaifa and Alex reviewed T01-T50 separately, covering 32 contexts and 49 distinct
clause pairs. Both reported reviewing without seeing the other author's current
labels or individual AI verdicts. Candidate rationales were available, and the
review record includes prior AI assistance with ambiguous wording.

| Field | Agreement |
| --- | ---: |
| Scenario coherence | 50/50 |
| Candidate validity | 99/100 |
| Preference, both able to rank | 41/44 |
| Preference, both choosing a strict winner | 36/37 |

The review identified three candidate issues: ambiguous permitted-use wording,
an unselected aggregate cap, and disputed lawsuit scope. Excluding the nine
training pairs containing these candidates left 67 pairs for training.

## Generated-output review

The H01-H30 sample covers 19 test transactions and was selected before generation
for coverage of the evaluation set. Both authors recorded validity, confidence,
constraint evidence and comments on how each clause fit the stated priorities.
They reported separate review without seeing current labels or individual AI
verdicts, and disclosed earlier pilot exposure.

| Reviewer | Valid | Invalid | Uncertain |
| --- | ---: | ---: | ---: |
| Alex | 20 | 7 | 3 |
| Huzaifa | 19 | 10 | 1 |

Validity agreement was **26/30 (86.7%)**, comprising 19 jointly valid and seven
jointly invalid outputs. Four disagreements remain unresolved.
V, I and U denote valid, invalid and uncertain:

| Item | Alex | Huzaifa | Issue |
| --- | --- | --- | --- |
| H06 | U | I | Missing restriction on backup-access personnel |
| H08 | V | U | Withholding protection starts at notice date versus receipt |
| H19 | U | I | Partial replacement may omit required safeguards |
| H24 | U | I | Missing restriction on backup-access personnel |

Jointly invalid clauses omitted payment or settlement safeguards, or permitted
withholding beyond the stated constraints. Reviewers also identified valid clauses
that poorly matched client priorities, including the restoration deadlines in
H16/H20 and payment terms in H23. Comments on H23 and H25 identified inaccurate
rationale claims. These observations remain qualitative; test outputs and automated
judgments were unchanged.

## Scope and records

These author reviews support descriptive findings about the original models.
They do not establish professional legal validity, population accuracy or follow-up
model performance. We keep profile-fit comments qualitative.

[results.json](../data/study/results.json) contains the agreement summaries.
The [evidence archive](../data/study/artifacts.zip) retains original annotations,
exposure details and date declarations. The later author-reported November 30 date
conflicts with the original December 2-3 declarations and generation records;
review timing remains unverified. The output-review packet is
`runs/policy-human-review-20261203/packet.md` after extraction.
