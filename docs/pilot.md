# Running and interpreting the live pilot

The pilot is a separate data-quality experiment. It generates 12 fictional
scenarios, one consistency audit per scenario, four candidate revisions each, and
two independent assessments per candidate: 168 logical requests before transport retries. Both generator families
receive protective and compromise instructions, without the target profile.

## Commands

```bash
uv run --locked redline-align pilot --dry-run
uv run --locked redline-align pilot --stop-after scenarios
uv run --locked redline-align pilot --stop-after candidates
uv run --locked redline-align pilot
```

The default configuration is `configs/pilot_v3.yaml`, with output `runs/pilot-v3`.
The older `configs/pilot.yaml` describes v2; its exact inputs remain in the v2
snapshot. Up to three requests run concurrently by
default; use `--workers 1` for serial execution (maximum four). Request IDs and
seeds are fixed independently of worker order. Assessment pass two begins only
after pass one completes and receives no first-pass scores or evidence.

Scenarios flagged by the consistency audit produce no candidates; dependent
requests are explicitly skipped and the run is marked incomplete. Audit findings
are diagnostic AI feedback and still require author review.

The generation/assessment schemas are included in prompts and validated after
receipt. IDs, source links, provenance, and candidate strategies are assigned by
code. Unexpected metadata, wrong issue families, missing guardrails, invalid
grades, and malformed completions are recorded as failures, not repaired labels.

## Outputs

| Artifact | Meaning |
| --- | --- |
| `manifest.json` | Frozen input fingerprint, initial Git state, configuration, plan |
| `snapshot/` | Exact source/config/prompt copies used by this pilot |
| `catalog.json` | Model metadata observed at initial preflight |
| `tasks.json` | Every completed/failed/skipped logical request and provenance |
| `api_cache/` | Request payloads and raw HTTP attempts; credentials excluded |
| `budget.sqlite3` | Durable reservations and provider-reported costs |
| `scenarios.jsonl` | Validated generated scenarios |
| `scenario_audits.jsonl` | Coherence, software scope, and feasible-trade-off checks |
| `candidates.jsonl` | Validated revisions linked to scenarios and generators |
| `assessments.jsonl` | Both scoring passes, each with distinct request IDs |
| `preferences/` | Diagnostic pairs and exclusions for every declared margin |
| `report.json` | Counts, missingness, costs, validity, reversals, and agreement |
| `report.md` | Short entry point to the diagnostic outputs |
| `human_review.csv` | Blank author review fields alongside candidate text |
| `blinded_review/packet.md` | Four pairs sampled before scoring; no model identities, rationales, or AI labels |
| `blinded_review/mapping.private.json` | Separate provenance for the sampled pairs; keep hidden during annotation |

Generated artifacts remain ignored by Git. Keep the directory for audit and share
only after reviewing redistribution terms. The pilot prefix is rejected by the
study training exporter. Pilot calibration results are diagnostic and never update
`configs/study.yaml` or replace calibration on the frozen validation subset.

## Resume and failures

Re-run the same command to resume unchanged code, prompts, and configuration.
Successful tasks are replayed without additional completions. Recorded schema and
request failures remain failures; content is not repeatedly regenerated until it
looks desirable. Missing parents produce explicitly skipped downstream tasks.
The command returns a nonzero exit status if requests are incomplete.

For explicitly authorized recovery after a credit top-up, use the narrowly scoped
[HTTP 402 recovery procedure](pilot_v3_recovery.md). It archives failures and the
budget before requeuing verified credit rejections, retaining all previous attempts
and reservations. Ordinary resume still does not retry stored failures.

Changed source/config/prompt inputs are rejected for the same output directory.
Create an explicit new pilot ID/config and output directory for a changed design;
retain the previous run and document the change. A new pilot also has a new budget,
so authorize and track cumulative spending when intentionally running variants.

`pilot.lock` prevents overlapping runs in one directory, and per-request locks
prevent duplicate cache writes. After a killed process, verify that it is stopped
and reconcile any dispatched-but-unrecorded provider requests before removing a
stale lock. An ambiguous request can have been billed; its cost reservation stays
in the ledger. There is no automatic promise of exactly-once remote execution.

The monetary guard reserves before each HTTP attempt using UTF-8 input bytes plus
framing slack and the requested output limit plus slack, at declared price ceilings.
On a response with valid `usage.cost`, it replaces the reservation with reported
cost. Unknown costs retain reservations. SQLite serializes concurrent reservations;
cost and request allowances persist across restarts. Model token-price ceilings
are also enforced in OpenRouter routing, with no per-request fee or silent fallback.
Reasoning tokens can consume output budget. Provider billing is authoritative, so
reconcile the local report with provider usage before larger experiments.

## What to inspect

Review scenario coherence, plausibility of hard constraints, and duplicate flags.
For revisions, inspect substantive changes and whether the rubric evidence actually
supports validity and grades. Compare failures and valid-candidate rates by generator.
Do not treat schema validity as legal validity.

For every margin, inspect retained profile pairs, context coverage, cross-profile
reversals among pairs eligible under both profiles, and repeated direction agreement.
Repeat ties and invalidity count as disagreement. Confidence intervals resample
whole scenario/transaction groups. Low pair yield or few reversals can make the
proposed training comparison uninformative even when request execution succeeds.

Copy `human_review.csv` for each reviewer so their original decisions remain
independent. Resume never overwrites an existing review sheet. Complete the review
before deciding to scale data generation; an automatically completed pilot is not
evidence of improved policy behavior or a frozen study.

For independent annotations, start with `blinded_review/packet.md`: the legacy CSV
contains AI validity and rationales and is suitable for reconciliation only. The
blinded packet samples one complete context per issue and two candidates per
context without using assessments, then preserves any reviewer edits on resume.
If an issue has no complete context, selection reports that gap rather than
changing the sampling rule. Store each author's answers separately.

Completed reports also include grade differences for every distinct valid pair,
their dominance/trade-off classification, and per-dimension repeat agreement.
Dominance means nonnegative reweighting alone cannot reverse the pair. These are
feature diagnostics, not evidence that the grades measure human preferences.

Provider behavior follows [routing price ceilings](https://openrouter.ai/docs/guides/routing/provider-selection),
[reasoning-token accounting](https://openrouter.ai/docs/guides/best-practices/reasoning-tokens),
and the [usage schema](https://openrouter.ai/docs/api/reference/overview).

## Pilot revisions

On 2026-11-29, the initial scenario-only run cost $0.01847469. Assistant inspection
flagged an out-of-scope apparel transaction, conflicting invoice instructions, and
ambiguous acceptance/cap wording. No candidates or preference labels had been
created. That run and its review remain archived in `runs/pilot-v1/`.

Pilot v2 makes software scope explicit, asks the generator to check joint
consistency, and adds an independent scenario-audit request before candidate
generation. Its $4.95 allowance keeps both runs within the initial $5 application
allowance. These changes respond to scenario quality, not policy outcomes.

On 2026-12-01, v3 adopts explicit scoring anchors and validity-scope checks after
author review, with fresh coverage and unchanged profile weights. See
`docs/pilot_v3_plan.md` for the dated amendment and review design. Code/config/prompt
snapshots now also include the project metadata and dependency lock when present.
