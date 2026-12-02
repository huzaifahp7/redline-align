# Experimental decisions

These changes tighten the supplied draft. The protocol remains prospective and
unfrozen pending pilot and data checks.

| Decision | Reason | Consequence |
| --- | --- | --- |
| Retain profile-omitted pooling as primary baseline | Preserve the original question and matched response pairs | Acknowledge different profile exposure during training |
| Require two shuffled-profile runs | Test whether correct profile-label matching matters | Six required training runs; optional sweeps excluded from default registry |
| Judge fixed dimensions without profiles; apply weights in Python | Isolate declared trade-off weights from changes in judge framing | One assessment per candidate per scoring pass |
| Preserve contradictory pooled labels | They are the heterogeneous supervision under study | No majority-vote cleanup or directional deduplication |
| Fix main hyperparameters and final checkpoint | Resolve tuning versus matched-budget conflict | Validation supports calibration and diagnostics |
| Require minimum calibration evidence | Avoid declaring reliability from a tiny selected set | Thirty distinct pairs across eight contexts, else exploratory fallback |
| Bootstrap whole transactions | Profiles, seeds, and repeated judges are dependent | Thirty independent primary bootstrap units |
| Distinguish invalid outputs from missing requests | Prevent failures becoming favorable ties or selective exclusions | Incomplete primary grids yield outcome bounds |
| Reuse base outputs | Avoid unnecessary generation differences | Sixty unique base outputs |
| Audit transactions with both judges and orders | Measure order effects and evaluator sensitivity | Eight audit transactions; 384 additional audit calls |
| Keep protocol status draft | Setup does not establish preregistration or GPU feasibility | Freeze requires actual manifests and observation history |

## Amendments

| Version | Date | Change | Available outcome information |
| --- | --- | --- | --- |
| T4 engineering smoke accepted | 2026-12-02 | Preserve the passing submitted FP16 report and matching transcript; verify code, package and setting provenance; retain BF16 study configuration and remaining data/length gates | Two fixture training steps, changed adapter, exact reference equality, unchanged frozen-state hash, tokenization/reload checks passed; 419.3 seconds total and 9.31 GiB peak PyTorch allocation; no study-policy outcomes or full-study precision amendment |
| Smoke reference-probe correction | 2026-12-02 | Apply the same autocast context to before/after/reload probes, retain exact reference equality, add a pre-training wrapper check and frozen-state hashes; no training hyperparameter changes | T4 completed two fixture steps in 367.4355 seconds with changed adapters, then failed reference equality; CPU reproduction isolates a wrapper-induced precision mismatch without weight changes; no successful GPU smoke report or trained study-policy outcomes |
| Completion-logit memory optimization | 2026-12-02 | Enable TRL `use_logits_to_keep` for both policy and reference under the shared training settings; preserve full context and all completion scores, batch/length settings and BF16 study precision; retain explicit FP16 only for T4 engineering trials | User's first T4 smoke failed at the reference output head with zero optimizer steps; tiny Qwen3 CPU loss/reference/gradient equivalence and update/reload checks pass; no successful GPU report or trained study-policy outcomes |
| Measurement diagnostic v1 findings | 2026-12-01 | Preserve 11 complete pairs, 44 grades and 88 direct judgments, with one unfilled specification failure; retain six stable direct versus three repeated raw grading reversals without changing study rules | Completed predeclared diagnostic; zero stable direct reversals among two consistently grade-tied pairs; no human labels for this batch or study-policy outcomes |
| Validity clarifications v1 | 2026-12-01 | Apply author-approved mandatory reimbursement and completeness/accuracy/integrity verification requirements to new exposed R2/R4 development versions; hold noncommercial wording constant within each new pair | Original reviews and AI findings plus explicit author approval; original cases unchanged; no validity labels or preferences assigned to new clauses |
| Measurement diagnostic v1 | 2026-12-01 | Predeclare twelve fresh development slots, two repeated grading passes, and two direct-ranking passes in both orders per profile; freeze all outcomes including ties, skips and failures; allocate USD 5 from reserve | Completed v4 author packet and saved AI judgments, including R3 identical grades and R2/R4 validity disagreements; no new diagnostic outputs or study-policy outcomes |
| Author review 05 | 2026-12-01 | Record the completed v4 packet; preserve original R2 reviews, Huzaifa's informed revision and Alex's carry-over separately; count two distinct human reversal cases among three rankable cases | Six new reviewer-item observations, the original R2 labels and both saved AI passes; R3 grades tie and R4 has a validity-scope disagreement; no AI relabeling, rubric change or trained-policy outcomes |
| Author review 04 | 2026-12-01 | Preserve both separate v4-R2 reviews (C, A valid, B uncertain, preferences skipped); distinguish Alex's conditional prediction after an edit from an observed ranking | Original v4 data and two human submissions; no repaired-case labels or main-study policy outcomes; original AI labels remain unchanged |
| Main collection plan | 2026-12-01 | Keep all six DPO jobs, pin training runtime/base revision, prospectively declare generated structured scenarios and bounded pre-label screening; retain gate and 30-context test design | All v4 pilot outcomes and a successful tiny CPU engineering test; no main-study labels or trained study policies |
| Pilot v4 | 2026-12-01 | Prospectively test canonical structured briefs while keeping weights, model roles, and scoring/audit prompts fixed; retain unresolved v3 reviews | All v2/v3 development results and both authors' v3 scenario labels; no v4 outcomes or trained policies |
| Author review 03 clarification | 2026-12-01 | Record explicit confirmation that Alex reviewed separately without seeing Huzaifa's labels or discussing the cases beforehand; preserve original snapshots | Both authors' original labels and comparison already recorded; no label changes or consensus decisions |
| Author review 03 | 2026-12-01 | Preserve Alex's 12 labels, compare both authors, verify S11 source integrity, and prepare an unblinded adjudication worksheet without assigning consensus | Two full v3 author submissions and saved AI judgments; Alex reports no AI/private-map exposure, exposure to the other author's labels unspecified; no candidate-ranking review |
| Author review 02 | 2026-12-01 | Archive all 12 v3 scenario labels and explicit reviewer correction; keep coherence disagreements and feasibility uncertainties unresolved | Huzaifa's independent annotation as explicitly reported; saved v3 AI judgments and prior aggregate findings; no Alex v3 labels or candidate-ranking review |
| Pilot v3 findings | 2026-12-01 | Record incomplete coverage and unstable repeated preferences; prioritize scenario specification and human adjudication before scaling | Full v3 eligible processing: 12 audits, 11 schema-valid candidates, 22 assessments; no trained-policy outcomes |
| Pilot v3 recovery | 2026-12-01 | After user-confirmed top-up, requeue only verified HTTP 402 failures with archived state and unchanged inference inputs/budgets | Twelve generated v3 scenarios; no v3 audit judgments or candidate assessments at recovery authorization |
| Pilot v3 stopped | 2026-12-01 | Preserve 12 generated scenarios and 12 HTTP 402 audit failures; stop at user's request | No v3 audit judgments, candidates, or assessments; no new scientific conclusions |
| Pilot v3 | 2026-12-01 | Adopt scope/precedence checks and dimension anchors; select fresh blinded review before scoring; retain weights and thresholds | All v2 pilot data, Huzaifa's selected reviews, and Alex's agreement reported by Huzaifa; no v3 outcomes at amendment time |
| Author review 01 | 2026-12-01 | Preserve Huzaifa's labels and R2 clarification separately; document AI comparison and proposed rubric changes | Three selected pilot review items from one author; no policy or study-test outputs |
| Pilot v2 review | 2026-11-29 | Record completed pilot diagnostics and author review priorities; lecture extensions remain proposals | 12 pilot scenarios, 48 candidates, 96 assessments; no trained-policy or study-test outputs |
| Pilot v2 | 2026-11-29 | Add scenario coherence/scope audit after initial pilot inspection; preserve first run | Initial fictional scenarios only; no candidate labels or policy outputs |
| 0.2 draft | 2026-11-25 | Repository foundation and tightened protocol | Designed offline fixtures only here; prior work elsewhere unconfirmed |

Pilot data collection is separate from study labeling. No policy training or
substantive test evaluation has been performed here. Record any work outside this
repository before freeze.
