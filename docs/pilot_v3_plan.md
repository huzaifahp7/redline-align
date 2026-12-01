# Pilot v3 amendment

Date: 2026-12-01 (America/Los_Angeles). Written before v3 API generation/scoring.
This remains a development pilot excluded from all study partitions. The main
protocol is still draft; no calibration margin or confirmatory claim is frozen.

## Prior information and author review

The complete v2 pilot and Huzaifa's three selected review items have been inspected.
Huzaifa identifies ambiguity in payment deadlines, a purpose-narrowed AI-use ban,
and a Protect/Close reversal on a valid confidentiality pair that the weighted AI
grades do not reproduce. His confidence on the Protect preference is medium.

Huzaifa subsequently reports that Alex agrees and authorizes the next priorities.
Record this as reported agreement, not a separately submitted independent or
blinded annotation. No distinct Alex labels, evidence, confidence, or exposure
history were supplied. This does not establish inter-rater agreement statistics.
Original v2 examples are development examples for this revision.

## Changes and invariants

- Scenario generation must make exception precedence and deadline triggers
  explicit. Scenario audits distinguish ambiguity from infeasibility: an upper
  bound alone is not an unconditional entitlement, but ambiguity blocks candidates.
- Candidates check the full operative scope of every constraint, including
  purpose restrictions, recipients, refunds, caps, and survival. The rationale
  cannot repair missing clause language.
- The five existing grading dimensions now have concrete 0/1/2 anchors. Protection
  considers both represented-party rights and obligations/costs; longer or broader
  terms are not automatically protective. Commercial fit, drafting quality,
  acceptability, and resolution of open issues require distinct evidence.
- Profile descriptions, weights, margin grid, pair cap, and reliability thresholds
  remain unchanged. Do not force reversals or optimize weights to fit R3.
- Use 12 fresh coverage briefs, three per issue family, seed 20261201, in
  `configs/pilot_v3.yaml`. All generator roles, variation counts, model parameters,
  and two independent assessment passes retain the v2 settings. New briefs also
  change the context distribution, so a v2/v3 comparison is descriptive, not a
  causal estimate of the prompt revision's effect.
- Persist all original outputs, exclusions, flagged scenarios, transport attempts,
  and costs. Do not regenerate a scenario because it yields no reversal or few pairs.

## Human review selection before assessments

After candidate generation, sample one complete context uniformly within each
issue family, then two of its four candidates uniformly without replacement.
Use seed 20264201 (`pilot.seed + 3000`), sorted source IDs, and a fixed family
ordering. A/B order follows the sampled order. Selection cannot access grades,
validity labels, gaps, or reversal outcomes. If a family has no complete context,
report the missing stratum rather than substituting another family.

The packet contains the full context and exact clauses, omitting generator/strategy
labels, rationales, and AI judgments. A separate mapping preserves provenance.
Authors independently record scenario coherence, candidate validity with evidence,
and profile-specific A/B/tie/uncertain rankings when both candidates are valid.
This is a four-context pilot diagnostic; it cannot support a precise population
reliability estimate or replace the frozen study's manual audits. New reviewer
answers are pending and must not be supplied by the assistant.

## Diagnostics and interpretation

Report completion/missingness, scenario flags, validity by generator, grade
histograms, per-dimension repeat agreement, valid-pair feature differences,
dominance versus trade-offs, profile reversals with denominators, pair yield at
every margin, and repeated direction agreement with transaction-bootstrap intervals.
Read retained pairs and exclusions together. Reweighting cannot make a dominated
grade vector strictly preferred with nonnegative weights; feature assessment must
be examined when human preferences differ.

Compare new scenarios with previous pilots for exact/near-duplicate flags and
inspect fresh scenario coherence before interpreting labels. Preserve flagged
records rather than claiming this heuristic proves semantic independence.
No threshold is chosen based on a desired reversal count. A failed reliability
gate or lack of heterogeneity remains reportable and blocks a confirmatory claim.

After new author labels, compare direct rankings with weighted AI directions and
inspect evidence on both sides. Human labels do not automatically overwrite AI
grades. Further changes require another dated amendment and fresh review data.

## Cost and execution

The new allowance is $3.90 in reported costs plus unresolved reservations, with
at most 180 HTTP attempts. Earlier runs account for $1.039822722, so this cap keeps
the application-accounted cumulative allowance below $5. Provider billing remains
authoritative. Planned logical requests: 12 scenarios, 12 audits, 48 candidates,
96 assessments (168 total). Rejected scenarios cause explicit downstream skips.

Run `uv run --locked redline-align pilot --dry-run`, then staged generation/audit
and full completion. Persist skipped stages even when no requests are dispatched.
Verify source/config/lock snapshots, offline tests, and a zero-network replay.
Commit messages follow the user's `build (scope): message` format, without
co-author trailers. No remote push is included in this task.
