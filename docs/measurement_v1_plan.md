# Prospective grading-versus-ranking diagnostic

Recorded after author review 05 and before this diagnostic's first generated
brief or judgment. Existing information includes all v4 outcomes, the authors'
R1 common winner, R2 skipped comparison, R3/R4 reversals, R3 identical AI grades,
and R2/R4 human–AI validity disagreements. This design responds to those findings;
it is development work, not an outcome-free redesign or a study preregistration.

## Fixed inputs and selection

Use the twelve slots in `configs/measurement_v1.yaml`: three per clause family,
six represented suppliers and six represented customers. Topics, roles, variation
indices, seeds, model roles, prompts and analysis code are saved before requests.
No old pilot pair or main-study case is selected for this comparison. Generate
one fresh structured specification per slot with the existing specification prompt
and drafting model. One generation attempt per slot; no semantic repair or
replacement. Bounded transport retries are distinct from content retries.

Audit every structurally valid specification with the existing scenario audit.
Failed/missing specifications, wrong represented roles, and failed/missing audits
remain recorded shortfalls. Do not replace them. Check accepted contexts against
each other and the existing pilot/study-v4 scenarios at the existing 0.92 near-
duplicate threshold; flagged contexts are excluded from this fresh comparison
without replacement. The comparison-corpus files are frozen in the snapshot.

For each remaining context request exactly two candidates, one from each existing
generator. Protective/compromise instructions alternate across slots so neither
generator always receives one strategy. This is coverage design, not evidence
that the resulting text expresses either preference. Keep the first parsed output
of each request. No regeneration for validity, preferred direction or pair yield.
Freeze candidate A/B mappings and an author review packet before either measurement
method runs. All complete pairs enter; no score-based selection or pair cap.

## Two measurement methods

The same training-judge model performs both methods in separate requests. This
holds model identity fixed but does not establish independent-model validation.
The drafting model also shares this family. Keep study weights and the original
scoring prompt unchanged. Both methods receive the same context and exact clauses;
generator rationales, strategies and identities are withheld. In the grading
request the existing rationale field is an empty string. This presentation choice
differs from the original pilot, which supplied rationale text, and is recorded
prospectively for both methods here.

1. **Dimension grading:** two separate passes for each candidate, with all five
   existing 0/1/2 grades, validity findings and evidence. Apply the existing
   weights in Python. Report raw direction, exact ties and strict-margin eligibility
   separately at 0.05/0.10/0.20. Do not select a new study margin from this diagnostic.
2. **Direct ranking:** for each profile, two passes in each of the original and
   reversed A/B orders. Supply the profile description and weights plus the exact
   dimension definitions/anchors from the original scoring prompt. Ask for direct
   comparison without numeric grading. Each request also independently checks
   mandatory constraints. A/B/TIE is eligible only if both clauses pass all
   constraints and factual/well-formedness checks; otherwise require SKIP.

Direct comparisons and weighted ordinal grades are different elicitation methods,
not mathematically interchangeable estimators. The direct prompt is not a replacement
for the study's policy-evaluation prompt: its both-valid/SKIP rule intentionally
matches the training-pair review question. The study's valid-beats-invalid endpoint
is unchanged. A profile may change a soft preference, never a mandatory rule.

For twelve complete slots the maximum logical grid is 12 specifications, 12
scenario audits, 24 candidates, 48 grades and 96 direct judgments: **192 requests**.
Methods receive no previous judgment outputs. Dispatch order is fixed by a saved
seed. Both presentations use the same requested seed within a pass; actual provider
determinism is not assumed. Opposite orders and repeated requests are dependent
measurements on the same case, not additional independent cases.

## Frozen reporting rules

Report all twelve slots and every shortfall. Preserve schema failures, transport
failures, duplicates, skipped pairs, ties and mixed results. Never convert missing
or invalid observations into ties. Reverse displayed A/B labels back to the frozen
candidate IDs before any comparison. Enforce exact constraint-ID coverage.

For each case show both grading passes and all four direct judgments per profile.
A direct direction is stable only when all four available judgments agree and
the full four-request grid is complete. Mixed judgments remain MIXED; missing
judgments remain MISSING; no majority-vote cleanup. A stable profile reversal
requires opposite strict winners for Protect and Close. A tied or skipped profile
does not count as a reversal.

Primary descriptive diagnostic: among cases with both candidates valid and
identical feature vectors in **both** grading passes, how many show a stable
direct preference for either profile, and how many show a stable direct profile
reversal? Also report all complete/rankable denominators, same-order repeat
agreement, order agreement, and cases with validity disagreement across methods
or across direct profiles. Inspect concrete evidence for these disagreements.
Common winners remain legitimate. Numerical margins are not inferred from direct
rankings. Do not treat stable direct choices as human truth or as proof that the
grading route is wrong. No population significance test or policy-effect claim.

The next decision follows the evidence: if grades lose supported distinctions,
develop a versioned rubric on development examples and evaluate it on fresh cases;
if direct judgments are unstable, address that limitation rather than adopting
them; if validity differs, resolve scope before interpreting preferences. A tie or
null diagnostic is reportable. Do not tune weights, prompts or sample size after
seeing this run. Any follow-up is a new dated development version.

## Budget and boundaries

Allocate USD 5 from the existing USD 10 reserve to this diagnostic, leaving USD 5
reserve and the total USD 100 unchanged. Durable reservations, explicit provider
price ceilings and at most 240 HTTP attempts bound dispatch, including retries.
Stop if either cap is reached; never reset reservations to finish a grid. Preserve
the source snapshot, task inputs, provider responses and costs. This run is excluded
from study training, calibration and test data. Do not update manuscript artifacts.

R2 and R4 original validity disagreements still require explicit author adjudication;
new model votes do not resolve those earlier cases. Preserve original, revised,
and any later adjudicated records separately. The L4 smoke result and main-study
human audits remain prerequisites for the six DPO jobs.

Run with `uv run --locked python -m redline_align.measurement`. Resume after other
code changes with `uv run --locked python scripts/resume_measurement_snapshot.py
--run runs/measurement-v1`. Requests are cached by immutable inputs; failed content
is not regenerated. `runs/measurement-v1/report.json` retains case-level results,
and `runs/measurement-v1/review/packet.md` contains only the review material.
