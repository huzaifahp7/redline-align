# Main collection and training results

Collection and synthetic scoring are complete. The study remains exploratory.
The 2026-12-03 author dispositions produced the reviewed data freeze. GPU
qualification and all six matched training jobs are complete. All 420 held-out
outputs are generated and verified. All 864 planned judgments are recorded, with
847 usable and 17 missing under strict parsing. The author-requested supplemental
primary completion retains one retry tie and recovers three more from saved first
responses, completing all 120 primary comparisons. Paid execution has stopped.
See [original policy results](policy_results.md),
[primary completion](primary_completion_results.md) and the earlier
[retry sensitivity](policy_retry_results.md).

## What was collected

The original bounded construction accepted 192 cases. The separately documented
clock-direction refill supplied the remaining eight while preserving the accepted
records. All 200 passed the automated construction and duplicate screens, with
50 per issue family and the declared 140/30/30 split. This is automated screening,
not a human certification of every brief's coherence.

There were 680 candidate requests for the 170 training/validation contexts. One
response failed schema validation, leaving 679 parsed candidates. Of their first
assessments, 673 were usable: three responses failed schema validation and three
did not cover exactly the required constraint IDs. All failures and raw responses
remain preserved. All 48 calibration candidates have both assessments, for the
complete 96-response calibration grid. Test candidates were not generated.

## Calibration and actual supervision

| Margin | Repeat direction agreement | Distinct pairs | Contexts | Qualifies |
| --- | --- | --- | --- | --- |
| 0.05 | 21/23 (91.3%) | 19 | 7 | No |
| 0.10 | 12/13 (92.3%) | 11 | 5 | No |
| 0.20 | 4/4 (100%) | 4 | 2 | No |

No threshold meets the predeclared minimum of 30 distinct pairs across eight
contexts. The saved fallback is therefore 0.20, with **exploratory-only** status.
The transaction-bootstrap intervals are [0.76, 1.00], [0.705, 1.00], and [1.00, 1.00].
The last interval is degenerate because every observed repeat agrees in a tiny
selected set; it does not establish certainty or repair the evidence shortfall.

| Split | Assessed candidates | AI-valid candidates | Retained profile-pairs | Contexts with pairs |
| --- | --- | --- | --- | --- |
| Train | 553 | 380 (68.7%) | 76: 26 Protect, 50 Close | 40/140 |
| Validation | 120 | 86 (71.7%) | 19: 4 Protect, 15 Close | 7/30 |

The 100 training and 23 validation contexts yielding no original pairs remain
reported. The 76 original training rows are not 76 independent contexts. The
subsequent author-approved objective exclusions remove nine rows, leaving 67
across 38 contexts (102 training contexts now have no retained pair). The shared
tokenizer filter removes no further pairs, and all six datasets contain those
same 67 training pair IDs. Validation retains all 19 pairs across seven contexts.

## What the trade-off measurements show

Before the margin and cap, the training set has 374 valid, distinct unordered
candidate pairs. Of these, 183 have strict directions under both profiles; 43
reverse direction (23.5%), across 25 contexts. The other 191 pairs tie under at
least one profile. Validation has 12 reversals among 51 strictly ranked pairs.

After the fixed margin and cap, only two training unordered pairs survive under
both profiles, and both retain the same winner. **No opposing profile labels
survive jointly in training.** Thus the pooled arm currently contains no directly
opposed labels for the same candidate pair. This limits a claim that conditional
DPO learns to resolve conflicting pairwise supervision. It does not prove that
human trade-offs are absent or predict the eventual policy-comparison result.
The six planned runs remain an exploratory comparison; no threshold or label has
been changed to manufacture reversals.

## Review and GPU handoff

The fixed 50-profile-pair audit is prepared in
`runs/study-v4-recovery/author-audit/`. It covers 32 contexts and 49 distinct
unordered pairs, with 19 Protect and 31 Close items. The public ZIP is
`dist/redline-align-training-audit-1913803c8c28.zip`; it contains the full packet,
five ten-item reading batches and a blank response template. It contains no private
mapping or individual AI verdicts. Both authors review the same packet separately.
Both authors have now submitted all 50 items, dated 2026-12-02. The original
batch-one receipt/date clarification remain preserved; the complete receipt is
`collection/study_v4_audit_complete_submissions.json`. Huzaifa identified prior
AI-assisted review in T19, T27, T41 and T50. Exact text also links to T01, T09 and
T20; these are possible additional overlaps. Huzaifa subsequently confirmed
wording-only help without validity/preference judgments. All candidates in those
seven items are conservatively flagged; this permits the reported judgment-blinding
check with assistance disclosed, not a fully unassisted review claim. See
`collection/study_v4_audit_wording_assistance.json`. Descriptive human agreement
is 50/50 for scenarios, 99/100 for candidate
validity, and 41/44 for preferences where both authors found the pair rankable.
Three distinct clause concerns span six items; T41 A is the sole validity
disagreement. T18, T34 and T48 retain their preference disagreements. See
[`annotation_review_06.md`](annotation_review_06.md) for the findings and
`study_review.md` for preservation and adjudication requirements. No individual
AI comparison was used for author adjudication. The subsequent descriptive
comparison of the preserved originals records 36 same/2 other/6 tie/6 nonrankable
outcomes for Huzaifa and 35 same/4 other/6 tie/5 nonrankable outcomes for Alex;
all 50 items remain in each denominator. Huzaifa authorized conservative exclusion of all
three source candidates, including T41 without resolving the original disagreement.
The exact decision and nine affected pairs are preserved in the reviewed freeze.

The actual candidate/profile views all fit 3,072 tokens. Their maximum prompt is
1,496 tokens and maximum completion is 480. The new synthetic workload has measured
prompt/chosen/rejected lengths 1,539/518/513. It passed on Modal L4 BF16 with all
reference, update, frozen-state and reload checks and 7.44 GiB peak allocated memory. Matching
T4 FP16 and L4 BF16 notebooks and ZIPs are available; see `gpu_training.md`.
All six study jobs used the frozen BF16 configuration.

All six matched jobs completed after the actual-workload smoke passed. Each ran
18 optimizer steps with the final checkpoint retained. Their adapters and logs are
downloaded, and every adapter file matches its recorded hash. Training loss ranges
from 0.5891 to 0.6179. The primary policy comparison records eight conditional wins,
97 ties, 11 pooled wins and four missing judgments. Of those ties, 34 have both
clauses judged invalid. This exploratory study shows no clear conditional advantage.
The separate completed primary analysis adds four valid-clause ties. Its score is
48.75%, with a 95% transaction-bootstrap interval of 44.58% to 52.92%, preserving
the interpretation. Three verdicts required post hoc extraction from surrounding
text, so this analysis retains that explicit qualification.
The initial USD 22 GPU stage is bounded inside the user's new USD 200 overall ceiling.
The generation, bounded judging, transaction-level reporting and blind human-packet
paths are implemented. All 420 outputs passed exact JSON parsing and artifact-hash
verification. The seven generation jobs took 21.6 to 36.1 minutes each. These format
checks do not establish substantive validity. The original judging grid has 847
usable judgments and 17 exhausted results. The extra attempt on nine selected
missing items recovers one tie and leaves eight non-JSON responses. Original
results and the supplemental analysis are both retained.
The fixed 30-output packet has been delivered for separate author review.
No test-output selection may depend on observed outcomes.

## Recovery, cost and reproducibility

The recovery reused all 839 retained task files byte-for-byte, including every
received candidate and calibration result. Scenarios, splits, screen, candidate
file, calibration and evaluation design are unchanged. All 584 new HTTP requests
returned successfully for USD 7.249699; malformed/incomplete assessments remain
failures. There were no new transport failures or unsettled recovery reservations.

Across study-data runs v1–v4 and the refill/recovery, reported charges total
USD 13.671783792. Historical unknown-charge reservations total USD 18.518439 and
have not been released. Conservative accounted spend is USD 32.190222792 of the
USD 33 data allocation. The current overall project ceiling is USD 200. Separate pilot,
measurement, GPU and policy-evaluation allocations are not included in these
data-only totals. Reservations are not asserted to be actual provider charges.

The aggregate record and source hashes are in `collection/study_v4_labels.json`.
The private reproducible diagnostics are in
`runs/study-v4-recovery/pretraining-diagnostics.json`. Replay commands and the
construction/infrastructure amendments are documented in `study_review.md` and
`study_collection_plan.md`. Original source snapshots and budgets remain intact.
