# Pilot v3 results after credit recovery

Completed eligible processing on 2026-12-01 (America/Los_Angeles). This is a
development diagnostic, excluded from all study partitions. The run remains
`incomplete` because scenario flags and a schema failure prevent the planned grid.
No policy model has been trained and no study endpoint has been evaluated.

## Execution and recovery

The user replenished OpenRouter credits and authorized continuation. The new
recovery script verified the frozen inputs and raw HTTP 402 evidence, archived
the old task state/report/budget, and requeued only the 12 credit-rejected audit
requests. All 12 succeeded on attempt 2. Their original rejection files and
request payloads remain byte-identical, as do the 12 successful scenario records.
Prompts, models, parameters, seeds, and the $3.90/180-attempt allowance did not change.

The inference snapshot references clean commit `00348ff`; operational recovery is
implemented in `24079de`. All 48 offline tests and Ruff checks pass. A temporary
copy of the finished run reproduced `report.json` exactly with HTTP sends blocked.
Recovery history is under `runs/pilot-v3/recoveries/`.

## Counts and denominators

| Stage | Result |
| --- | --- |
| Scenarios | 12 generated, three per issue family |
| Scenario audit requests | 12 completed after recovery |
| Scenario audit decisions | 3 accepted, 9 flagged |
| Flag types | 8 ambiguous but judged feasible; 1 flagged as incoherent and infeasible |
| Candidate attempts | 12, restricted to the three accepted contexts |
| Schema-valid candidate records | 11; one response had an extra forbidden `type` field |
| Candidate assessments | 11 first-pass + 11 separate repeat calls = 22 |
| Logical task statuses | 57 successful, 1 schema error, 110 skipped for missing/rejected parents |
| Total HTTP attempts | 70, including the original 12 credit rejections |

Accepted contexts are confidentiality-03, liability-01, and payment-03. All three
termination scenarios were flagged. The 110 skipped tasks comprise 36 candidates
and 72 assessments dependent on rejected scenarios, plus two assessments dependent
on the schema-invalid candidate. Schema failure is not a substantive invalidity
label, and audit rejection is not a transport failure.

Audit flags concern unresolved actors, payment/exception precedence, cap scope,
and timing anchors. The nine flags do not establish nine logical contradictions;
eight were judged feasible but ambiguous. They require human adjudication, including scrutiny of
whether the audit treats ordinary drafting flexibility too strictly.

No near-duplicate flags involving v3 were found against the 24 earlier pilot
scenarios with the existing 0.92 lexical screen. This does not establish semantic
independence. See `cross_pilot_duplicate_screen.json` in the run directory.

## Candidate validity and preference diagnostics

First-pass validity is 7/11 (63.6%) among schema-valid candidates from accepted
contexts; repeat validity is 6/11. Validity decisions agree on 8/11 (72.7%).
The observed generator counts are Qwen 4/6 valid and DeepSeek 3/5 valid, with one
additional DeepSeek response excluded at schema validation. These tiny selected
denominators do not establish generator superiority or improvement over v2.

There are six distinct valid unordered pairs, all strictly ranked under both
profiles before margins. Four have a dominated feature vector and two show
opposing feature differences. Those two pairs reverse across profiles before
margin filtering. In each case, one profile's absolute gap is only 0.025, so
neither reversal is eligible under both profiles at any declared margin.

| Margin | Retained profile pairs | Contexts | Repeat direction agreement | Reversals eligible under both profiles |
| --- | ---: | ---: | ---: | ---: |
| 0.05 | 7 | 2 | 0/7 | 0/1 jointly eligible unordered pair |
| 0.10 | 3 | 2 | 0/3 | None jointly eligible |
| 0.20 | 0 | 0 | Undefined | None jointly eligible |

At 0.05 the seven profile-specific pairs represent six distinct unordered pairs.
On repeat, two retained directions reverse, three tie, and two have an invalid or
uncertain candidate. Ties and repeat invalidity remain disagreements under the
declared rule. The [0, 0] bootstrap intervals at 0.05/0.10 are degenerate summaries
of tiny samples with no observed agreement, not precise population bounds.

Exact per-dimension repeat agreement is protection 8/11, commercial alignment 9/11,
negotiation quality 6/11, counterparty acceptability 10/11, and closing 7/11.
These are descriptive category matches, not validated human agreement measures.
Detailed pair outcomes are in `repeat_disagreement_diagnostics.json`.

The automatic full-grid calibration preview is absent because expected candidate
coverage is incomplete. Even on observed records, the pilot cannot meet the
minimum of 30 distinct pairs across eight contexts. The study margin remains null.
Do not interpret the two pre-margin reversals as reliable DPO supervision or fit
weights to make them pass. No main-study threshold or hypothesis changed.

## What can be reviewed now

The prespecified four-pair blinded review sampler correctly refused to produce a
complete packet: termination has no accepted context, and confidentiality has no
context with all four schema-valid candidates. Its `selection_status.json` names
both missing strata. Other contexts were not substituted to manufacture coverage.

A separate development packet now presents all 12 scenarios without AI verdicts:
`runs/pilot-v3/scenario_review/packet.md`. Its order was randomized after the
assistant inspected audit outcomes; this is disclosed and it is not an independent
validation set. Each author should label coherence (C/A/X), feasibility of two
compliant revisions (yes/no/uncertain), evidence, and confidence. The private
mapping contains the AI findings and should be consulted after original labels.
No fresh human labels had been received at the time of this run report. Huzaifa
subsequently reviewed all 12 scenarios; Alex's later full response and the two-author
comparison are recorded in [author review 03](annotation_review_03.md).
The original run and tracked `pilot_v3_summary.json` remain snapshots from before
that response. Scenario adjudication and candidate preference review remain pending.

## Implications for the next implementation

The resumed pipeline is operational, but the current data/measurement process is
not ready for production scaling. A descriptive 7/11 versus v2's 17/48 validity
comparison mixes different scenarios, stricter scenario selection, and changed
prompts; it does not identify a causal improvement.

Prioritize a structured scenario specification with one source of truth for actor
roles, mandatory terms, timing triggers, exception precedence, and negotiable
options. Generate prose from that specification instead of independently restating
binding rules in facts/history/guardrails. Human review must check that the
resulting choices are plausible and substantively different. Preserve original
v3 failures as development evidence rather than repairing them into held-out data.

Separately adjudicate cases where validity or direction changed on repeat, then
test grading anchors on fresh cases. More elaborate prompting alone has not yet
established reliable labels. Keep the five weights and primary comparison fixed
unless a dated prospective amendment explicitly changes the research design.

## Costs and artifacts

Full v3 provider-reported cost is $0.36773071; $0.34158238 was added after the
top-up. The ledger still retains $0.900771 for the original 12 rejected attempts,
making the v3 accounted total $1.26850171. Reservations are not confirmed charges.
Across v1-v3, reported cost is $1.182529432 and accounted cost is $2.308324432.

Primary sources are `runs/pilot-v3/report.json`, `tasks.json`, the typed JSONL
records, raw request logs, budget ledger, and recovery archive. A compact tracked
summary with input hashes is saved alongside this document as `pilot_v3_summary.json`.
No billing-limit change, reservation release, silent model fallback, or additional
pilot variant was used. No API requests remain running.
