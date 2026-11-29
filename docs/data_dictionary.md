# Data contracts

JSONL contains one UTF-8 JSON object per line. IDs are unique within a record file.
Readers reject unknown fields and invalid cross-field combinations. Raw provider
responses are retained separately from validated records.

| Record | Essential fields | Relationship |
| --- | --- | --- |
| `Scenario` | id, transaction_id, duplicate_group, issue_family, represented_party, clause, proposal, facts, history, stage, hard_constraints | One decision per distinct study transaction |
| `Candidate` | id, scenario_id, revision, strategy, provenance | Candidate generation is profile-blind |
| `Assessment` | id, candidate_id, constraint_checks, factual_support, well_formed, scores, evidence, provenance | One fixed-dimensional assessment per scoring pass |
| `PreferencePair` | id, scenario_id, transaction_id, profile, chosen_id, rejected_id, assessment_ids, score_gap, margin | Both candidates belong to one scenario and pass validity |
| `PolicyOutput` | id, scenario_id, profile, arm, seed, run_id, raw_text, revision, status | Status distinguishes valid parsing, malformed content, and transport failure |
| `Judgment` | id, comparison_id, transaction_id, profile, seed, output IDs, judge, order, status, winner, validity, evidence | Winner is mapped back to canonical left/right |

`Revision` contains nonempty `replacement_clause` and `rationale` strings.
Constraint checks name every scenario guardrail and return pass/fail/uncertain
with evidence. Passing the schema is not a substantive finding of legal validity.

Each dimension is an integer 0, 1, or 2: client_protection, commercial_alignment,
negotiation_quality, counterparty_acceptability, and deal_closing. Every dimension
needs evidence. Profile weights sum to one. Decimal arithmetic avoids ambiguous
floating-point behavior at strict score-gap thresholds.

Split membership is stored in a separate manifest keyed by scenario ID. The
training exporter requires train or validation membership and rejects test rows.
Provenance names model, request ID, prompt hash, and seed when supported. Model
and generator identities never enter blinded judge-facing content.

Training exports retain metadata columns for traceability. A future TRL adapter
must explicitly select `prompt`, `chosen`, and `rejected`, preserve the recorded
chat template, and run actual tokenizer length validation before training.

`Judgment.order` identifies original or reversed presentation passes; the actual
A/B swap mapping is stored separately. Analyze each comparison/judge/pass separately
to prevent audit repeats from inflating the primary sample. Missing judgments have
no winner or validity values. The expected evaluation grid supplies denominators.
