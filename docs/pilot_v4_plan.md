# Structured-scenario development pilot v4

Recorded 2026-12-01 before v4 audits, candidates, or assessments. The user authorized
continuing the project and a total USD 100 ceiling for remaining API/GPU work.
This pilot has a separate USD 5 ceiling and at most 180 HTTP attempts. It is
development data and remains excluded from study training and test partitions.

## Available evidence and change

V2 and v3 results, both authors' v3 scenario labels, and the reported separate
review are available. Their coherence/feasibility disagreements remain unresolved;
the assistant does not assign human consensus labels. V3's retained preference
repeat agreement was 0/7 at margin 0.05. There are no trained-policy outcomes.

The next diagnostic changes scenario construction. Twelve assistant-authored
specifications (three per issue family) name actors, triggering events, bounded
quantities, negotiable alternatives, and rule scopes. A deterministic renderer
substitutes those definitions into the brief. Structural validation rejects
unknown actors/events/placeholders, reversed bounds, repeated alternatives, and
cycles in exception precedence. It does not establish semantic coherence or
professional validity. The same independent AI scenario audit still applies.

The designed cases draw on observed failure modes; they are not an independent
naturalistic sample. Some decision structures intentionally recur (for example,
reciprocal confidentiality duration). They may diagnose an implementation, but
cannot establish generalization or a causal improvement over earlier pilots.
Original v3 examples and human labels are preserved. Development can proceed
with explicit new terms while the earlier interpretation disputes stay open.

## Fixed choices

- Source: `data/specs/pilot_v4.json`; configuration: `configs/pilot_v4.yaml`.
- Same two candidate generators, scorer, candidate/scoring/audit prompts, fixed
  feature weights, and margins as v3. No scenario-generator API calls are used.
- Four candidate requests per accepted brief and two separate scoring calls per
  schema-valid candidate. Planned maximum: 12 audits + 48 candidates + 96 scores
  = 156 logical API requests; all failures and omitted descendants remain visible.
- No retry because of an unfavorable judgment, no repair of malformed content,
  no scenario selection by reversal yield, and no weights fitted to pilot results.
- Report all stages, validity, repeat validity/direction agreement, paired utility
  gaps, feature dominance/trade-offs, margin exclusions, context counts, and costs.
- Calibration remains diagnostic: v4 cannot freeze the main-study margin.

The minimum evidence and 85% direction-agreement rule remain unchanged. If this
pilot also fails, report the measurement failure and its consequences; do not
manufacture reliable training labels by voting away disagreements. Any alternate
elicitation or model change must be recorded before its outcomes are collected.

## Run and replay

```bash
uv run --locked redline-align pilot --config configs/pilot_v4.yaml --dry-run
uv run --locked redline-align pilot --config configs/pilot_v4.yaml --stop-after scenarios
uv run --locked python scripts/resume_pilot_snapshot.py --run runs/pilot-v4
```

The first stage records all inference inputs and the specification in the run's
snapshot. The resume script verifies that snapshot and executes its saved source
in a fresh process, allowing unrelated implementation work in the current checkout.
Credentials are loaded only into the process and never copied into the snapshot.
Earlier pilots can likewise be replayed from their original snapshots. Raw model
responses are cached for offline reproduction; stochastic API re-execution is not
claimed to reproduce an exact historical response.
