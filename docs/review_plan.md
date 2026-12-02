# Author review and lecture-informed proposals

Prepared 2026-11-29 after inspection of pilot v2. These are review priorities and
proposed amendments, not adopted changes to the primary endpoint or frozen rules.
That original status review did not include new paid requests, training, commits,
or pushes; later authorized pilot work is recorded below.

Update 2026-12-01: Huzaifa's batch-01 labels and R2 clarification are recorded.
See `docs/annotation_review_01.md` for the comparison with both AI passes and
proposed follow-up. Huzaifa subsequently reported Alex's agreement and authorized
the v3 amendment (`docs/pilot_v3_plan.md`). Separately submitted independent Alex
v2 labels remain unavailable; the reported agreement does not establish reliability.

Later on 2026-12-01, v3 resumed after credit recovery and completed eligible
processing. Only 3/12 scenarios passed the automated audit, and none of seven
retained profile pairs at margin 0.05 retained their preference direction on
repeat (two reversed, three tied, two failed repeat validity). See
`docs/pilot_v3_results.md`. All 12 v3 scenarios are now available for development
review, with AI verdicts omitted. At that reporting point no fresh human labels
had been received.

Subsequently, Huzaifa supplied labels and evidence for all 12 v3 scenarios and
explicitly corrected the attachment's reviewer header to identify his own
independent annotation. See `docs/annotation_review_02.md`: four coherence
disagreements and two feasibility uncertainties initially required adjudication.

Alex subsequently supplied his own complete v3 labels, reporting no exposure to
the AI verdicts or private mapping. See `docs/annotation_review_03.md`: the authors
differ on coherence for S06/S08/S11 and feasibility for S02/S09/S11. The user later
confirmed that Alex had neither seen Huzaifa's labels nor discussed the cases
with him before submission. This reported separate review is preserved as an
explicit clarification. Candidate validity/ranking reviews were still pending
at that point.

Subsequently, both authors independently submitted pilot-v4 R2 candidate reviews,
reporting separate review and no individual AI-verdict exposure. Both label the
scenario C, A valid, B uncertain, and both preferences SKIP. See
`docs/annotation_review_04.md`. These provide a validity-interpretation diagnostic,
not an observed profile reversal. At that point V4 R1/R3/R4 and the main-study
audits remained pending.

Both authors have now completed all four v4 items. See
`docs/annotation_review_05.md`: R1 favors A for both profiles; R2 remains skipped;
R3/R4 each have an observed Protect=B, Close=A reversal from both reviewers.
Huzaifa disclosed R2 feedback exposure and separately assessed R1/R3/R4; Alex
reports no prior exposure for those three. Preserve Huzaifa's informed R2 revision
and Alex's reported carry-over separately from the original R2 observations.
They do not add independent annotations. The original packet review is complete;
the main-study audits remain pending.

## Immediate priorities after the v4 review

1. **Validity scope:** adjudicate the R2 payment/notice and R4 verification-scope
   disagreements using the exact original text. Record any later clarification
   or repaired comparison under a new version without overwriting these labels.
2. **Grade versus ranking measurement:** R3 has identical AI grades in both passes,
   despite both humans identifying the cash-flow/customer-concession trade-off.
   A weight-only adjustment cannot distinguish identical feature vectors. Before
   bulk labeling, predeclare a diagnostic on fresh cases comparing the existing
   grading route with direct pairwise profile rankings. Retain common winners,
   ties and invalid/uncertain cases; do not select or revise cases for reversals.
   That diagnostic is now complete: `docs/measurement_v1_results.md` records six
   stable direct reversals and three repeated raw grading reversals across eleven
   complete pairs. Neither consistently grade-tied pair has a stable direct
   reversal. Review the fresh packet independently before individual AI findings;
   distinguish coarse categories from a changed interpretation of closing. This
   has not changed the main endpoint, scoring prompt, weights or evidence gate.
3. **Training readiness:** the T4 FP16 engineering smoke now passes all checks
   (`docs/gpu_training.md`). Complete main calibration and the distinct 50-pair
   training audit, freeze matched data, and qualify actual completion lengths.
   The BF16 study still requires a matching GPU smoke, or a prospective shared
   FP16 amendment. The four development items do not substitute for these checks.

The user approved explicit mandatory reimbursement and broad verification access
for new R2/R4 versions. `docs/validity_clarifications_v1.md` records their scope and
links the actual new clauses. Those requirements do not adjudicate the original
wording or assign labels to the new text. Keep their exposed development review
separate from the eleven fresh measurement pairs and the eventual study audits.

## Review order

1. **Data coherence and validity.** Both authors' v3 scenario labels are recorded.
   Use `runs/pilot-v3/scenario_review/adjudication/packet.md` to discuss S11, S08,
   S06, S02, and S09. Preserve original labels and keep future clarifications
   separate from judgments of the brief as written. Also resolve the shared-human
   versus AI coherence differences on S05/S07/S10; the v2 three-item review is recorded.
   Check whether guardrails can hold simultaneously and permit alternatives.
   Distinguish a problematic current clause (allowed) from contradictory mandatory
   constraints (not allowed). Check candidates against explicit inputs, including
   the scope of exceptions, deadlines, survival provisions, and invented facts.
2. **Profiles and grading anchors.** Review `configs/study.yaml` and
   `prompts/score.jinja`. Decide what protection and closure should mean for the
   represented party. Identify observable distinctions among commercial alignment,
   negotiation quality, acceptability, and closure. Grading currently compresses
   into the middle category. Request examples at each grade and counterexamples;
   do not request guaranteed profile reversals. After scenario review, adjudicate
   the repeat validity/direction changes recorded in
   `runs/pilot-v3/repeat_disagreement_diagnostics.json` against exact candidate text.
3. **The research claim and pre-analysis plan.** Review
   `docs/pre_analysis_plan.md` and `docs/decisions.md`: confirm the conditional versus
   pooled primary comparison, profile-exposure caveat, shuffled control, six matched
   runs, fixed checkpoint, calibration evidence gate, treatment of failures, and
   transaction-level uncertainty. Record any experiments performed outside this
   repository. Decide whether new lecture-inspired endpoints belong in a dated
   secondary amendment before collecting their outcomes.
4. **Code and reproducibility.** Review `src/redline_align/pilot.py`,
   `src/redline_align/pilot_report.py`, `src/redline_align/data/preferences.py`, and
   `src/redline_align/training/dataset.py`, with their tests. Have the other author
   run the offline quickstart from a fresh checkout/environment. GPU training and
   production evaluation remain separate implementation work.
5. **External check and manuscript.** Review the RedlineBench applicability plan
   before selecting cases. Shape manuscript claims only after real experiments.

## What the initial annotations mean

The three chat items deliberately cover scenario coherence, validity, and
profile-dependent ranking. They are selected diagnostics, not a random sample.
Contexts in chat are condensed; the packet preserves every original scenario
field and exact candidate clauses. Model identities, strategy labels, rationales,
and AI judgments are omitted from the review packet. The private mapping retains
original IDs and selection reasons. Rationale omission is deliberate: an appealing
explanation must not repair a defective clause.

Both authors should label separately before comparing answers. Save each original
response with reviewer identity, date, evidence, and confidence before discussing
disagreements. Existing pilot summaries have already been seen; do not describe
this batch as an unexposed independent validation sample. Do not overwrite AI
labels with these answers or count them toward the planned 50-pair training audit.
If more than the displayed context is needed, label uncertain and name the missing
information rather than assuming it. Legal expertise is not required for explicit
constraint checks; these author annotations do not establish professional validity.

The next diagnostic batch should cover the remaining issue families and valid,
invalid, and uncertain cases. A separately sampled, frozen audit is needed for
aggregate human-versus-judge reliability estimates. Later the draft still requires
both authors' independent review of the same 50 training pairs and 30 test outputs.
Those test outputs are a quality audit, not automatically human preference votes
on the primary model comparisons.

## Lecture 14: Inversion (highest priority)

Source: supplied `CS329H Lecture 14 -- Inversion.pptx.pdf`, especially PDF pages
9, 15, 17-19, 21-25, and 33-37.

The direct connection is measurement validity: repeated judgments can agree while
measuring the wrong construct. Our 47/48 validity agreement cannot tell us whether
the judge is too strict, too lenient, or faithfully applying a contradictory input.
Separate judge-repeat agreement, human-human agreement, and human-judge agreement.
Report category frequencies, disagreement evidence, and uncertainty; consider
nominal agreement measures for validity and ordinal measures for dimension grades.
A tiny convenience sample cannot justify a population-level reliability claim.

Distinguish intended profile changes from nuisance measurement frames. Changing
the client's priorities is the treatment of interest. Swapping A/B order or changing
rating versus direct-ranking elicitation holds that target fixed and tests the
measurement. Preserve disagreement across legitimate client profiles rather than
voting it away. A later rating-versus-ranking audit could diagnose whether weighted
scores and direct preferences express the same priorities; retain both originals.

Prediction-powered inference (PPI) is a possible later secondary analysis if the
target becomes a defined human preference mean. It combines a large set of model
predictions with a representative human-labeled set to estimate/correct prediction
error. It does not turn AI labels into human ground truth. Our hand-selected pilot
items cannot supply its correction sample. Specify the target population, sampling
probabilities, judge freezing, and transaction-cluster dependence before using it;
with only 30 test contexts, a direct human audit may be more useful than adding PPI.
See the [original PPI paper](https://arxiv.org/abs/2301.09633). Do not replace the
declared AI-judged primary endpoint retrospectively.

## Parametric Utility Models: clarify the existing model

Source: supplied `CS329H Lecture 15 -- Parametric Utility Models (bonus).pptx.pdf`,
especially PDF pages 4-6.

We already specify a restricted utility model over feasible revisions:

`U_z(y | x) = sum_d w[z,d] * grade_d(x,y) / 2`, for revisions passing every hard
constraint. The weights are declared operational definitions, not estimated lawyer
preferences. Hard constraints define feasibility; a high weighted score cannot
compensate for violating one.

The same candidate menu under both profiles lets us isolate the weighting change.
Inspect grade differences between candidates, not just total score histograms:
if candidates differ only along dimensions that move together, changing weights
may never reverse a ranking. Zero reversals could arise from inadequate candidate
diversity, coarse/overlapping grades, or genuinely similar preferences over this
menu. This pilot cannot distinguish those explanations yet.

A prespecified pilot weight-sensitivity grid and candidate-difference table would
be useful diagnostics. Do not tune weights until the primary effect becomes
positive or fit five weights from a few author answers. Learned human utility
would need informative comparisons, normalization/identification assumptions,
and held-out prediction checks. Reference-point or loss-aversion extensions require
their own controlled manipulation; current labels do not identify them.

## Computationally Tractable Choice: a focused optional extension

Source: supplied `CS329H Lecture 15 -- Computationally Tractable Choice.pdf`,
especially slides 11-15 and 25-29 (PDF pages 72-84 and 154-179).

Computational limits can affect observed choices; an apparent preference difference
can instead reflect a decision procedure or resource limit. Camara's formal
results concern a specific menu domain, expected-utility assumptions, and a
computational hardness assumption. They do not prove that our four-candidate
ranking problem is hard or that our weighted rubric describes real negotiators.
See [Camara's paper](https://mkcamara.github.io/ctc.pdf).

An optional new pilot could hold the scenario, candidate menu, profile, judge family,
and response schema fixed while randomizing a small versus larger reasoning
allowance. Record actual tokens, parse failures, truncation, validity decisions,
and ranking changes. This is a compute-sensitivity diagnostic, not a theorem test
or a direct test of human bounded rationality. Costs/latency also depend on provider
behavior. Another future design could compare separate versus joint clause choices,
but that would expand the current single-clause task substantially.

Recommendation: add the inversion/measurement framing and explicit utility model
to the method discussion first. Keep compute sensitivity and PPI optional until
the core validity and trade-off problems are resolved.
