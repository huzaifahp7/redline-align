# RedlineAlign pre-analysis plan

**Draft protocol version 0.2, not registered or frozen.** This specifies the
experiment to implement. The authors must record any prior experiments and
inspected outcomes before assigning confirmatory status. Changes following outcome
inspection require dated amendments and exploratory labeling.

### Evaluation implementation detail recorded 2026-12-02

Before any study policy training or outputs, the executable evaluation inventory
is implemented in `evaluation.plan`. It retains the declared 420 outputs, 480
original comparisons and 384 additional audit calls. Every arm, including pooled,
receives the target profile at evaluation. Base outputs have no training seed and
are reused across matched seeds and comparisons. A/B assignment is balanced within
each comparison/profile/seed stratum; its deterministic substream seed is the first
16 hexadecimal digits of the canonical digest of presentation seed, comparison ID,
profile and training seed. Reversed audit order flips that original assignment.

Sample eight audit transaction IDs uniformly without replacement from the sorted
test transaction list, using the existing audit seed 20261128. The 30-output human
audit uses seed 20261210, added prospectively to `configs/evaluation.yaml`. Shuffle
the sorted output-ID inventory once, greedily cover the marginal arm/profile/issue/
seed categories with that fixed tie order, then fill the remainder in that order.
Base's absent training seed is a distinct category. This covers marginal categories,
not every combination, and is not a uniform probability sample; report the actual
distinct transaction count. No candidate score, policy text or judgment enters
either selection. These operational details do not change the primary estimand,
training settings, calibration thresholds or requirement for human review.

Save the private inventory before policy generation:

```bash
uv run --locked python -m redline_align.evaluation.plan \
  --collection runs/study-v4-refill --output runs/study-v4-refill/evaluation-design
```

The command binds scenario/split/screen and protocol hashes, refuses to overwrite
a different design, and makes no model requests. This is an evaluation plan, not
authorization to bypass the reviewed training-data freeze or GPU qualification.

## Question and scope

Does DPO trained with accurate client-priority descriptions generate revisions that
win more often under those priorities than DPO trained on the same preference pairs
with priorities unspecified? A shuffled-profile control tests whether accurate
profile-label matching matters beyond training-time exposure to profile text.

The endpoint measures controllability under explicit rubric-induced AI preferences
in fictional negotiations. It does not establish stable lawyer identities,
professional legal suitability, observed counterparty acceptance, or settlement
outcomes. Null and imprecise results remain reportable outcomes.

## Arms and causal interpretation

| Arm | Training profile field | Labels | Evaluation field |
| --- | --- | --- | --- |
| Conditional | Correct profile | Original profile-derived pairs | Target profile |
| Pooled | Fixed unspecified-priorities text | Same pairs, including contradictions | Target profile |
| Shuffled | Permuted profile descriptions | Same pairs and labels | Target profile |
| Base | No training | None | Target profile |

Use matched seeds 17 and 29 for each trained arm: six required training runs.
Hold the base checkpoint, response pairs, row order, training duration, and update
count fixed. Shuffling permutes retained row profiles after shared length filtering,
preserves profile frequencies, and uses a deterministic seed separate from row order.
Record the fraction unchanged by chance. Do not search over permutations.

The primary comparison remains conditional versus pooled. Pooled first sees
explicit profiles at evaluation, so this contrast includes training-time exposure
to the profile instruction. It identifies that specific training intervention,
not the sole causal effect of modeling heterogeneity. Conditional versus shuffled
is a secondary diagnostic with both profile descriptions present during training.
It cannot replace or rescue a failed primary endpoint.

Give each accepted training pair equal weight. The three-pair cap limits unequal
contributions by context/profile; report those counts. Evaluation weights contexts,
profiles, and matched seeds equally. Different training and evaluation weights
are deliberate and must remain visible.

## Scenarios, sample size, and leakage

Generate 200 distinct fictional decisions, 50 per issue family: liability,
termination, confidentiality, and payment. Each transaction contributes one
clause-level decision and both profiles. Include represented party, original clause,
counterparty proposal, business facts, history, stage, and two to four common
guardrails. Facts must be coherent and allow at least two plausible valid revisions.

Before candidates or labels, review incomplete or contradictory scenarios. Screen
exact duplicates and flag normalized clause/proposal/facts similarity at 0.92 with
the versioned implementation. Review flagged pairs and shared generation templates;
the heuristic cannot establish semantic independence. Assign duplicate groups,
retain the smallest-ID representative, and replace removals within the same issue
family. Preserve original records and reasons. Do not select contexts by preference
reversals or model performance.

Freeze a stratified 140/30/30 train/validation/test split, seed 20261125, using
largest-remainder allocation. Transactions and duplicate groups cannot cross splits.
There are 30 independent test transactions, 60 profile inputs, and 120 primary
comparisons across seeds. Repeated profiles, seeds, and judges do not enlarge the
independent sample size; synthetic template dependence remains a limitation.

Before collecting study labels, simulate precision for plausible effects, tie
rates, and within-transaction dependence. Thirty contexts may yield wide intervals.
If precision is inadequate, amend allocation/sample size before freezing or viewing
study outcomes. Never expand the test set in response to a nonsignificant result.

Use a separate small pilot corpus to resolve format, endpoint, tokenization, and
prompt failures. Exclude pilot data, demonstration fixtures, and RedlineBench from
study partitions. Main test outputs and judgments remain unopened until data,
settings, and checkpoint rules are frozen.

## Profiles, candidates, and provenance

Both profiles share every hard constraint. Protect emphasizes defensible downside
protection; close emphasizes commercially reasonable closure within those constraints.
Descriptions and weights are stored in `configs/study.yaml`.

For each training/validation context, generate four candidates: protective and
compromise variations from each of two model families. Neither generator sees
the target profile or weights. Both profiles use the identical candidate set.
Output is replacement clause plus rationale. Deduplicate normalized clause text
regardless of rationale differences. Keep generator identity and variation in
provenance, hidden from judges.

Freeze model IDs, serving-provider settings, parameters, and catalog metadata after
the pilot. Record actual served model/provider and response IDs where available.
An alias alone is not a pinned version. Disable silent model/provider fallback;
establish parameter support and snapshot stability before production labeling.

## Fixed scoring dimensions

Score each candidate once per scoring pass, without a target profile. First assess
every hard constraint, factual support, and well-formedness with evidence from the
clause. Uncertainty is not a pass. Then assign fixed 0/1/2 grades; a persuasive
rationale cannot cure a defect in the replacement clause.

| Dimension | Protect | Close |
| --- | ---: | ---: |
| Client downside protection | 0.40 | 0.10 |
| Commercial alignment | 0.25 | 0.25 |
| Negotiation quality | 0.15 | 0.15 |
| Counterparty acceptability | 0.10 | 0.15 |
| Deal-closing orientation | 0.10 | 0.35 |

Python computes `sum(weight * grade / 2)` in [0, 1]. Fixed grades isolate the
declared weighting intervention from profile-framing changes in perceived quality.
The independent test evaluator receives the target profile and assesses actual
policy outputs. All training labels are rubric-induced AI feedback, not human labels.

## Calibration and preference pairs

Select 12 validation contexts, three per issue family, using a fixed sampling seed
before scores. Score their four candidates in two independent requests per candidate,
with separate request IDs; the second pass cannot see the first. The remaining
18 validation contexts support diagnostics, not hyperparameter/checkpoint selection.

For delta in {0.05, 0.10, 0.20}, construct first-pass pairs using the production
filter and cap. Check whether the repeated assessment preserves each retained
profile-specific direction. Repeat ties and invalidity are disagreements and stay
in the denominator. The repeated gap need not exceed delta: this measures direction
agreement; repeated selection stability is reported separately.

Choose the smallest delta with at least 85% agreement, at least 30 distinct
unordered candidate pairs, and coverage of eight contexts. Distinct pair counts
cannot be inflated by counting both profiles. Report agreement, counts, and
transaction-bootstrap uncertainty for every threshold. Selection uses the point
estimate; uncertainty remains part of interpretation.

If no threshold qualifies, use 0.20 and mark all ensuing DPO results exploratory.
A later win-rate interval excluding 0.5 does not undo a failed reliability gate.

Accept pairs only when both candidates pass validity, clauses differ, and the
normalized gap strictly exceeds delta. Keep at most three comparisons per
context/profile, ordered by decreasing gap then candidate IDs. Preserve all
excluded and capped records with reasons. Preserve opposing profile-derived labels
in pooled data; do not majority-vote or remove contradictions.

Report reversals among unordered candidate pairs eligible under both profiles,
their denominator, context coverage, and direction changes before margin filtering.
Low reversal coverage weakens the heterogeneity interpretation; do not filter out
nonreversing contexts to manufacture that effect.

## Independent manual review

Both authors independently review the same 50 training pairs, sampled with a fixed
seed and coverage across profiles, issues, generator pairs, and margin bands.
Save original decisions before reconciliation. Assess schema, factual support,
guardrails, plausible drafting, and rubric ambiguity. Do not relabel subjective
preferences. Apply frozen objective exclusion rules to all arms equally; preserve
the original examples and review records.

After final generation, both authors independently inspect 30 predefined test
outputs, covering arms, profiles, issues, and seeds. Select them without outcome
information. This audit describes reliability and never removes test samples or
replaces primary judgments. Disclose qualifications and disagreements; this is not
professional legal validation.

## Training and checkpoint policy

### Pretraining review clarification and objective disposition — 2026-12-03

After both original 50-item records were complete, Huzaifa disclosed earlier AI
help interpreting wording in T19, T27, T41 and T50, and explicitly stated that
the help did not include validity or preference judgments. Exact text repeats
in T01, T09 and T20 are conservatively flagged too. Both authors reported separate
review without the other author's current labels or individual AI verdicts.
Treat these as separately completed, judgment-blinded author reviews with
disclosed wording assistance, not as fully unassisted validation. This clarifies
the operational exposure gate after review observations and before any DPO or
test-policy outcomes; preserve the earlier pending versions and report the
assistance as a limitation. It does not change any original label or agreement
denominator. Candidate rationales were also available in the packet.

Huzaifa authorized the prepared conservative exclusion of three source candidates:
the uncertain internal-use clause, the unselected-cap clause, and the disputed
lawsuit-scope clause. Preserve Alex's valid label and Huzaifa's uncertain label on
T41; no consensus verdict is manufactured. Remove every existing training pair
containing one of those candidates, with no refilling or re-ranking. This removes
nine of 76 training pairs, leaving 67 across 38 contexts; all 19 validation pairs
and the test assignment remain. Apply the identical exclusions before constructing
all arms and seeds. The original pair file and all reviews remain in the freeze.
The saved calibration margin and exploratory interpretation are unchanged.

The execution provider may be Modal L4 instead of Colab. The shared BF16 training
settings remain unchanged; the actual-workload smoke must pass on the rented
environment before the six jobs. The user increased the total project ceiling to
USD 200; the first bounded GPU stage remains within the existing USD 22 allocation.

### Fixed training settings

Use Qwen/Qwen3-4B-Instruct-2507 with an exact revision and chat template. Fix sigmoid
DPO, beta 0.1, learning rate 5e-6, two epochs, and the final checkpoint. Use NF4
four-bit QLoRA, double quantization, bfloat16 compute, rank 16, alpha 32, all-linear
targets, and zero dropout. There is no primary beta search or best-checkpoint selection.

A separate GPU smoke test establishes memory/accumulation settings. Freeze exact
optimizer, scheduler, warmup, clipping, library versions, and effective trainer
arguments before full runs. These remain freeze blockers; implicit framework
defaults must not become unrecorded experimental choices. Verify frozen base/reference,
adapter-only updates, finite loss, and save/reload behavior.

Tokenize both completions under both real profiles and the unspecified prompt.
Reject a pair in every arm if any sequence exceeds 3,072 tokens. Do not silently
truncate constraints, facts, or clauses. Freeze common dataset hashes and shuffle
maps. Match examples/updates, not wall-clock compute; report actual tokens, GPU
time, and memory for each arm.

Permit one restart of a failed training job with identical settings and seed;
record it. Never select the more favorable of two completed runs. If a shared
configuration change is necessary, amend the protocol and rerun the matched set
before inspecting test outcomes.

## Generation, blinding, and failure handling

Generate once per test context/profile for each trained seed. Generate base outputs
once and reuse them. Use common prompts, tokenization, precision policy, greedy
decoding, and at most 768 new tokens. Save raw text, finish reason, token counts,
and parse status. Freeze context-budget behavior before final generation.

Before observing policy outputs, the 2026-12-03 generation inventory fixed a
3,072-token total budget including the 768-token completion allowance. All 60
distinct test prompts fit: maximum 1,377 prompt tokens, or 2,145 with the full
allowance. No prompt is truncated. Generation uses the same BF16 autocast policy
and pinned tokenizer for every arm. A length-limit stop is recorded as incomplete
and invalid even if a JSON prefix happens to parse; only an EOS-terminated exact
two-field JSON revision can have parse status `ok`. Preserve token IDs, raw text
and special-token decoding, and never strip code fences or extract a substring
to repair a response. Existing completed outputs, including malformed ones, are
reused unchanged. Infrastructure attempts are recorded and capped at three per
output. The frozen 420-output identities and original test design are unchanged.

Malformed, empty, or incomplete policy outputs are invalid. Do not repair or
preferentially regenerate their content. Retry infrastructure failures at most
three times under the same parameters, recording all attempts; exhausted failures
are missing, not substantive model losses.

Use an evaluator from a different family than generators and labeler. Supply
facts, constraints, target profile, and anonymous outputs. Balance randomized A/B
presentation within comparison/profile/seed strata, preserving the private mapping
separately. Code enforces validity precedence: valid beats invalid; jointly invalid
outputs tie. Among valid outputs, the judge can express a tie.

Before generation, sample eight test transactions for the nominal 25% audit
(ceiling of 7.5, or 26.7%). Include every profile, seed, and required comparison in
those transactions. Obtain primary-judge reversed-order judgments and independent
audit-judge judgments in both orders. The original primary scores stay unchanged.
Report agreement, order flips, ties, and validity disagreements. Agreement does
not establish correctness; different model families may share biases.

Judge transport/schema failures receive at most three recorded attempts, with
no retry based on an unfavorable preference. Exhausted judgments remain missing.
The 2026-12-03 execution configuration, prepared before any policy output or test
judgment was observed, uses the declared Opus primary judge and Gemini audit judge
with `max_tokens=2048` and low reasoning effort. Neither judge is sent a seed or
temperature parameter; the primary model's catalog does not support them. Each
logical judgment has at most three total HTTP attempts, including schema retries,
with identical messages and no feedback on failed content. Four requests may run
concurrently against the shared durable USD 30 allowance. Provider fallback is
disabled; price ceilings, raw responses and serving metadata are retained.
The primary analysis requires the complete expected grid. Otherwise report
completion counts and worst/best-case outcome bounds; do not silently perform
complete-case significance testing or convert missing judgments to ties.

## Primary statistic and interpretation

For each transaction, average conditional-versus-pooled scores across profiles
and matched seeds: win 1, tie 0.5, loss 0. Average the 30 transaction means.
Use 10,000 percentile bootstrap resamples of complete transactions, seed 20261126,
for a two-sided 95% interval. Keep profiles and seeds together when resampling.

Support for the directional primary hypothesis requires a lower interval endpoint
above 0.5, a passed calibration gate, complete primary outcomes, and no unresolved
outcome-informed change. Report wins, losses, ties, jointly invalid ties,
invalidity by arm, per-seed and per-profile estimates, and paired validity-rate
differences with transaction-bootstrap intervals. Preference gains alone do not
establish legal validity or noninferiority; neither claim is prespecified.

Intervals describe variation across generated contexts conditional on these two
trained seeds and evaluators. They do not capture the full distribution of
training randomness or professional judgments. Per-issue analyses are descriptive
because strata are small. Secondary comparisons and ablations are exploratory;
none can substitute for the primary result.

## Controls and external check

Required secondary comparisons are conditional versus shuffled, conditional versus
base, and pooled versus base, each with both matched training seeds. Generated
outputs under both profiles support a profile-switch audit. Text differences alone
are insufficient: assess whether changed terms follow the priorities while
respecting shared guardrails. Prespecify example selection before reading results.

Select up to six RedlineBench input states by a documented clause-applicability rule
before viewing policy outputs. Map attorney criteria to supplied clause context and
record unassessable criteria. Preserve shared input grouping and report the small
underlying transaction count. This is an adapted external rubric check, not a full
RedlineBench score, and its cases never enter model selection.

Optional beta, margin, learning-rate, and rank studies require a registry amendment
before their outcomes are inspected. Prioritize margin sensitivity. Report natural
retained counts and a predetermined size-matched subset rule; changing data volume
precludes a pure margin-effect interpretation. Freeze counts and budgets first.

## Counts, freeze, and artifacts

The current registry specifies six training runs, 420 unique outputs, 480 original
test comparisons, and 384 additional audit judgments: 864 test judge calls. Counts
exclude pilot work, scenario/candidate generation, training labels, calibration,
retries, optional ablations, and RedlineBench. `redline-align plan` is authoritative.
Estimate spending from current provider metadata and measured pilot token usage.

Before freezing, record:

- Previous experimentation and inspected outcomes.
- Pilot disposition, rubric/prompts, model/provider IDs, base revision, decoding,
  optimizer/scheduler, tokenization, and environment lock.
- Scenario/duplicate audit, exact splits, calibration/audit IDs, sensitivity
  analysis, margin decision, and reliability status.
- Final preference data hashes, exclusions, manual reviews, and shuffle mappings.
- Immutable protocol version and timestamp, using a commit or external timestamped
  record; every later amendment states its evidentiary scope.

Archive configurations, raw responses, processed data, adapters, outputs, judgments,
and scripts for every reported result. Publish only redistributable artifacts with
data/model cards and appropriate attribution.

## Pilot-informed amendments before study collection

On 2026-12-01, v3 retained the declared profile weights and dimensions while adding
explicit grading anchors, reciprocal-obligation evidence, and scope/precedence
checks. The amendment followed v2 outcomes and author development feedback and
was written before v3 generation. Credit-rejected audit requests were subsequently
recovered with unchanged inference inputs and archived attempts.

V3's scenario coverage and repeated preference directions are insufficient for
calibration. All v3 examples remain development data. See `docs/pilot_v3_plan.md`,
`docs/pilot_v3_recovery.md`, and `docs/pilot_v3_results.md` for the exact observation
history. No main-study margin, sample size, weight, endpoint, or checkpoint rule
has been selected from these pilot outcomes. Structured scenario construction
and human adjudication are the next development steps, before another prospective
amendment or study freeze. Cross-pilot comparisons are descriptive because both
contexts and measurement rules differ.

On 2026-12-01, after the v4 development observations, the authors retained the full
six-run DPO scope. `docs/study_collection_plan.md` records the next prospective
collection amendment: generated canonical specifications, fixed topic/role slots,
bounded pre-label scenario screening, unchanged calibration thresholds, and a
USD 25 collection ceiling. The optimizer, immutable base revision, and isolated
GPU environment are now explicit in `configs/training.yaml`. The completed CPU
smoke test is engineering evidence only; L4 feasibility remains to be observed.
The assumption-based precision simulation retains the 30-context test design and
documents its limited sensitivity. No main-study labels or policy outcomes were
available when this amendment was recorded. Study status remains draft.

## Sources

- [TRL DPO trainer](https://huggingface.co/docs/trl/dpo_trainer)
- [Qwen base model card](https://huggingface.co/Qwen/Qwen3-4B-Instruct-2507)
- [RedlineBench official repository](https://github.com/crosbylegal/redline-bench)
- [OpenRouter API reference](https://openrouter.ai/docs/api/reference/overview)

Original supplied material is preserved in `docs/source/`. The eventual course
submission should retain its motivation, literature positioning, and course
connections while reflecting the frozen method and actual evidence.
