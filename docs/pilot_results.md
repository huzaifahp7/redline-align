# Pilot results and current status

Reviewed 2026-11-29. This is a diagnostic pilot, not a trained-policy result or a
frozen study. All pilot records remain excluded from study partitions.

## What completed

Pilot v2 completed 12 fictional scenarios, 12 scenario-consistency assessments,
48 candidate revisions, and 96 candidate assessments (48 first assessments plus
48 independent repeats). All 168 logical requests succeeded, using 174 HTTP
attempts including retries. The four issue families each contain three scenarios.

The repository implements validated records, configuration and prompt handling,
OpenRouter transport and caching, persistent request/cost allowances, input
snapshots, stratified splitting, preference construction, matched training views,
blinding/statistics helpers, and an offline demonstration. These components are
not equivalent to a completed production experiment. A fresh `make check` passed
all 35 tests and Ruff checks on 2026-11-29.

The archived snapshot reproduced the existing pilot report exactly in a temporary
copy with all network sends blocked. The current `configs/pilot.yaml` differs
from that snapshot by a removed explanatory comment, so ordinary resume rejects
it under the intentional byte-exact input guard. No input or archived artifact was
changed to bypass that guard.

## Observations

Source: `runs/pilot-v2/report.json`, with raw records and request provenance in the
same run directory. "Valid" here means the automated assessor accepted all stated
constraints, factual support, and well-formedness; author verification is pending.

| Diagnostic | Observed result | Interpretation |
| --- | --- | --- |
| First-pass valid candidates | 17/48 (35.4%) | Most candidates cannot enter preference pairs |
| Qwen generator validity | 4/24 (16.7%) | Pilot-specific descriptive result |
| DeepSeek generator validity | 13/24 (54.2%) | Pilot-specific descriptive result |
| First/repeat validity agreement | 47/48 (97.9%) | Repeatability does not establish correctness |
| Distinct valid, nonduplicate unordered pairs | 11 | Very limited candidate coverage |
| Strictly ranked under both profiles | 7 | Denominator for pre-margin reversals |
| Cross-profile reversals before margin filtering | 0/7 | No reversals in AI-derived labels |
| Deal-closing grade equal to 1 | 44/48 | Inspect score anchors and candidate diversity |

| Margin | Retained profile-specific pairs | Distinct unordered pairs | Contexts | Repeat direction agreement |
| --- | ---: | ---: | ---: | ---: |
| 0.05 | 10 | 6 | 4 | 90% |
| 0.10 | 4 | 3 | 3 | 75% |
| 0.20 | 2 | 1 | 1 | 100% |

None meets the minimum evidence requirement of 30 distinct pairs across eight
contexts. The 100% agreement at margin 0.20 rests on one pair in one context;
its degenerate bootstrap interval is not strong reliability evidence. The other
two bootstrap intervals span [0, 1]. The report's fallback margin is diagnostic
only: `configs/study.yaml` still has `selected_margin: null` and `status: draft`.

All 12 automatic scenario audits accepted their inputs. Subsequent assistant
inspection nevertheless flagged payment-01: a universal 40-day payment deadline
and a 90-day disputed-payment withholding provision need explicit precedence.
The spot-check record is preserved in `runs/pilot-v2/scenario_spot_review.json`.
On 2026-12-01, Huzaifa labeled this scenario ambiguous rather than contradictory
and proposed explicit 40-day payment precedence. He also identified a profile
reversal on one selected confidentiality pair that both AI scoring passes miss.
These are single-author diagnostic observations, with second-author review still
pending; see `docs/annotation_review_01.md`. Original AI-derived counts are unchanged.

## Costs

Pilot v2 reports $0.796324032 of provider costs and retains $0.225024 in unresolved
reservations for six attempts (four HTTP 429 responses and two transport failures).
Its accounted total is $1.021348032. The earlier scenario-only v1 run reports
$0.01847469, making combined reported costs $0.814798722 and combined accounted
costs $1.039822722. Reservations are not confirmed charges; provider billing must
be reconciled before scaling.

## Comparison with the original draft

| Draft component | Status |
| --- | --- |
| Clean, reproducible research code | Working foundation and tested pilot; full experiment still incomplete |
| 200 contexts and 140/30/30 split | Planned; splitting helpers exist, study corpus not generated/frozen |
| Four candidates and profile-specific labels | Executed only on 12 separate pilot contexts |
| Reliability calibration | Computation implemented; pilot insufficient, study margin unset |
| Independent 50-pair author audit | Not done; pilot review is a separate preliminary step |
| QLoRA/DPO training | Configurations and matched dataset exports exist; GPU trainer/smoke test pending |
| Required adapters | Zero trained; revised plan requires six jobs across three arms and two seeds |
| Held-out generation and blinded evaluation | Helpers exist; no real policy outputs or study judgments |
| Independent 30-output author audit | Not possible until policy outputs exist |
| RedlineBench external rubric check | Planned; adapter and applicability review pending |
| Manuscript results/released artifacts | Pending actual experiments |

The tightened draft differs deliberately from the original proposal: six required
matched runs replace the default 12-run sweep; the shuffled-profile control has
two seeds; dimensions are assessed without a profile and then weighted in Python;
main hyperparameters and the final checkpoint are fixed; calibration requires
minimum pair/context evidence. See `docs/decisions.md` for the interpretation.

## Next decision

Do not scale the current generator/rubric configuration directly into training.
First review scenario coherence, candidate adherence, and whether acceptable
alternatives expose meaningful trade-offs under the two intended profiles.
Examine whether the closing/acceptability/commercial dimensions are distinguishable.
Better anchored grading and a transparently amended pilot are possible responses;
weakening constraints or selecting only reversing scenarios is not a valid fix.

Then simulate precision, finalize the production manifests and settings, collect
the study corpus, calibrate on its validation subset, complete the independent
training-pair audit, and implement/smoke-test the GPU trainer before full training.
The original research question remains open. A null or imprecise result is a
reportable outcome, not a reason to redesign against held-out outcomes.

For author review order and lecture connections, see `docs/review_plan.md`.
