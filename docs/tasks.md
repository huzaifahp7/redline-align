# Implementation backlog

Work in this order. A task is complete when it produces a reproducible artifact
and passes the relevant checks.

## Current execution status — 2026-12-03

The detailed early-pilot checklist below is retained as development history.
The active collection and gate rules are in `docs/study_collection_plan.md`.

- [x] Complete the v4 author packet and the predeclared fresh measurement diagnostic.
- [x] Pass the actual T4 FP16 engineering smoke with reference, frozen-state and reload checks.
- [x] Implement verified-snapshot collection, blind author packets and offline calibration reports.
- [x] Verify pinned-tokenizer bundle export and matched inputs across all six jobs.
- [x] Finish the bounded 200-slot scenario construction and record all shortfalls.
- [x] Preserve 200 cases with the approved bounded clock-direction refill; pass the combined screen.
- [x] Collect 680 candidate requests and preserve 679 parsed outputs plus one schema failure.
- [x] Complete all 96 calibration assessments; retain the 0.20 exploratory fallback.
- [x] Finish remaining first-pass labels in the bounded transport recovery; preserve all six unusable assessments.
- [x] Reproduce calibration/pair selection and prepare the blinded 50-pair packet.
- [x] Predeclare the 420 policy outputs, 864 judge calls, eight-transaction audit and 30-output human sample.
- [x] Measure all candidate/profile token lengths and prepare matching workload smoke notebooks.
- [x] Implement readable blind-review batches and original-review summaries with explicit denominators.
- [x] Preserve both complete 50-item author submissions and describe human agreement without AI comparisons.
- [x] Record wording-only assistance, preserve judgment-blinding declarations and flag all possibly affected candidates.
- [x] Record Huzaifa's conservative exclusions for all three clause concerns without inventing consensus.
- [x] Freeze 67 training pairs across 38 contexts and export all six matched datasets without length exclusions.
- [x] Pass the actual-workload BF16 smoke on Modal L4 (all reference, update, reload and token checks; 7.44 GiB peak).
- [ ] Execute the six bounded DPO jobs (cloud controller dispatched after the passing smoke).
- [x] Prepare the 420-output generation inventory and strict raw-output-preserving inference path; verify all 60 test prompts fit without truncation.
- [ ] Verify live policy generation and complete judge orchestration from the fixed inventory.
- [ ] Run six DPO jobs, followed by the fixed policy-evaluation and human-audit grids.

The user requested an evidence-grounded draft by tonight on 2026-12-03. Prior pilot labels do not replace
the main-study audits, and a passing engineering smoke is not a policy result.

The original v4 batch accepted 192/200 slots. The separately recorded refill
accepted all eight missing slots on its first attempts, retained the other 192
records unchanged, and passed exact/0.92 near-duplicate screening. Coverage and
140/30/30 splitting match the original target. Construction cost USD 4.3512791;
see `docs/collection/study_v4_construction.json`. The completed candidate and
calibration results are preserved in `runs/study-v4-refill`; remaining scoring
resumes in `runs/study-v4-recovery`. The infrastructure amendment retains every
received response and unknown-charge reservation, adds a bounded USD 8 allowance
inside the authorized USD 100 total, and stops dispatch on transport interruption.
Neither the calibration margin nor candidate content is changed by this recovery.
Recovery completed all 584 requests for USD 7.249699 with no new transport failures.
The [final collection results](study_v4_results.md) record 76 training pairs from
40 contexts, 19 validation pairs, and no opposing profile labels surviving jointly
in the training set. The 50-pair audit covers 32 contexts. Both authors have now
submitted T01–T50 with original wording and per-message exposure disclosures
preserved; both review dates are 2026-12-02. The complete receipt is
`collection/study_v4_audit_complete_submissions.json`; earlier receipts remain
unchanged. Huzaifa identified T19, T27, T41 and T50 as containing clauses previously
reviewed with AI; exact text also links to T01, T09 and T20 as possible overlaps.
The user clarified wording-only assistance without validity/preference judgments;
all candidates in those seven items are conservatively flagged. The judgment-blinding
check passes with the assistance disclosed, not as fully unassisted review.
[The descriptive review findings](annotation_review_06.md)
record 99/100 candidate-validity agreements, one validity disagreement, and three
preference disagreements among the 44 jointly rankable pairs. A three-case
objective adjudication packet is preserved. Huzaifa approved all three conservative
exclusions, removing nine pairs before constructing every arm. The data freeze and
six 67-row training datasets are complete. The descriptive author/AI comparison
retains ties and nonrankable cases; subjective disagreements are preserved. GPU
execution is underway. Modal authentication and explicit payload approval are
recorded; the corrected image passed the actual-workload L4 BF16 smoke after a
base-image tag failure before GPU dispatch. The remote controller now owns the six
matched training jobs, preserving them across laptop disconnects.

## Completed foundation

- [x] Create `feat-setup` from `main`.
- [x] Package layout, Python environment, CLI, configuration, and prompt files.
- [x] Validated records, stable serialization, IDs, hashes, manifests.
- [x] Stratified splits and cross-partition leakage checks.
- [x] Fixed-dimension weighting, strict margins, deterministic pair caps.
- [x] Calibration calculation with minimum evidence requirements.
- [x] Matched conditional, pooled, and shuffled training views.
- [x] Shared tokenizer-length filter interface.
- [x] OpenRouter transport, diagnostics, caching, raw attempts, bounded retries.
- [x] Blinding maps, validity precedence, context bootstrap, missingness bounds.
- [x] Registry-derived generation and audit counts.
- [x] Offline pipeline, CSV/JSON reports, plots, tests, CI, documentation.
- [x] Typed live pilot orchestration with two independent scoring passes.
- [x] Durable per-run cost/request allowances and provider price ceilings.
- [x] Pilot input snapshots, unchanged-input resume, and study-export exclusion.
- [x] Pilot pair yield, profile reversals, validity, and agreement intervals.
- [x] Complete pilot v2: 12 contexts, 48 candidates, 96 assessments; archive diagnostics.
- [x] Verify frozen-snapshot report replay with all network calls blocked.

## Immediate review gate

- [x] Record Huzaifa's three diagnostic reviews and explicit R2 clarification (2026-12-01).
- [x] Record Alex's agreement as reported by Huzaifa; distinguish it from independent labels.
- [x] Record Huzaifa's 12 v3 scenario labels, explicit reviewer correction, and source hashes.
- [x] Record Alex's full v3 scenario response and reported lack of AI-verdict/private-map exposure.
- [x] Compare both authors' original labels and trace S11's punctuation to the raw response.
- [ ] Review all pilot scenarios for coherent constraints and feasible alternatives.
- [x] Implement explicit validity checks and grading anchors in the dated v3 amendment.
- [x] Resolve v3's allowance failure using verified HTTP 402 recovery with preserved attempts.
- [x] Complete eligible v3 processing and report data quality/repeatability diagnostics.
- [ ] Adjudicate author differences on S02/S06/S08/S09/S11 using the prepared worksheet.
- [ ] Resolve shared-human-versus-AI coherence differences on S05/S07/S10; preserve all first labels.
- [ ] Collect and adjudicate candidate validity/profile-ranking reviews; scenario labels do not resolve scoring disagreements.
- [ ] Implement a structured scenario specification before another prospectively amended pilot.
- [ ] Decide which lecture-inspired diagnostics to adopt from `docs/review_plan.md`.

See `docs/pilot_results.md`: 17/48 candidates pass automated validity, only seven
pairs are strictly ranked under both profiles, and none reverse. The pilot does
not meet calibration evidence requirements. Study generation/training is pending.

Huzaifa identifies a Protect/Close reversal in R3 that both AI passes miss; see
`docs/annotation_review_01.md`. This selected human diagnostic does not replace
the original AI-derived counts or establish population-level agreement.

V3 accepted only 3/12 scenarios. Its 11 schema-valid candidates produced 22
assessments, but retained preference agreement was 0/7 at margin 0.05. Two
pre-margin reversals fail joint eligibility. See `docs/pilot_v3_results.md`;
production scaling and training remain inappropriate until these issues are resolved.

Huzaifa's complete v3 scenario review records 7 coherent, 4 ambiguous, and 1
contradictory case. Binary coherence agrees with the saved audit on 8/12; feasibility
has ten definite matches and two uncertainties. See `docs/annotation_review_02.md`.
These are descriptive development comparisons, not adjudicated accuracy estimates.

Alex's v3 review is now recorded. The authors match on 9/12 scenario labels and
9/12 feasibility labels; both fields match on 7/12. See `docs/annotation_review_03.md`
and `runs/pilot-v3/scenario_review/adjudication/packet.md`. No consensus decisions
have yet been supplied, and neither scenario review resolves candidate rankings.

## Before study data collection

1. Record previous experiments and inspected outcomes; preserve the original plan.
2. Simulate expected precision under plausible effects, ties, and context dependence.
   Amend sample size before outcome inspection if necessary.
3. Pilot model/provider support, reasoning/decoding settings, exact base revision,
   token usage, and cost. Freeze versions and disable silent fallback.
4. Extend the implemented pilot orchestration to production stages after pilot review.
   Preserve local IDs/provenance and typed response validation.
5. Reconcile live pilot cost/reservations with provider records; set production budgets.
6. Extend pilot input snapshots and isolation to a study freeze manifest enforced
   by every production command.
7. Finalize scenario coverage and human review forms. Log duplicate adjudication
   and replacement generation before splitting.

## Dataset and training

8. Generate and audit scenarios; freeze partitions; exclude pilot/fixture IDs.
9. Generate four candidates per training/validation context. Freeze 12 calibration
   IDs, run independent repeated assessments, and report every margin with
   context-bootstrap agreement uncertainty.
10. Freeze margin and reliability status, label the remaining corpus, and report
    exclusions, score gaps, counts, and cross-profile reversals.
11. Complete the independent 50-pair manual audit. Apply objective exclusions to
    all arms, preserve original reviews, and hash the training corpus.
12. Implement and pin a Linux/CUDA TRL/PEFT trainer. Verify frozen reference,
    adapter-only updates, finite loss, save/reload, and actual token-budget filtering.
13. Run the GPU smoke test; freeze optimizer/scheduler arguments and memory settings;
    execute six matched training jobs from the registry.

## Evaluation and analysis

14. Implement policy generation with common prompts, tokenizer, decoding, precision,
    raw output/status records, and base-output reuse.
15. Implement evaluation manifests, blinding within comparison/profile/seed strata,
    typed judge parsing, and separate raw versus canonical judgments.
16. Freeze eight audit transaction IDs; execute both judges/orders; report agreement,
    order flips, and constraint-validity disagreements.
17. Complete the primary grid, secondary controls, and independent 30-output human audit.
18. Add paired validity-difference intervals, per-issue summaries, profile-switch
    evaluation, and predefined example selection. Map every table to its source manifest.
19. Implement the RedlineBench clause/rubric adapter with an applicability log.
20. Add optional ablations through a versioned registry amendment before outcomes
    are inspected; predefine size matching for margin experiments.

## Release

21. Reproduce all reported outputs from a fresh checkout and released artifacts.
22. Select code/data/model terms, prepare attribution and cards, and package code,
    locked environments, manifests, adapters, judgments, and regeneration commands.
23. Convert the frozen plan into the course submission format. Write the manuscript
    around actual findings, uncertainty, null results, and deviations.
