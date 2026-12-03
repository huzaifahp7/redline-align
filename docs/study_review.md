# Main-study calibration and independent author review

The source collection runs from its saved snapshot. Offline reporting and human
review do not alter the collected clauses, AI labels, calibration margin, or test
assignment. The T4 smoke is engineering evidence only.

The active execution is `runs/study-v4-recovery`, following the recorded laptop-sleep
transport amendment. Its parent retains all original responses and reservations.

## Before preparing the packet

Finish the bounded scenario collection and resolve its completeness/duplicate
screen before collecting candidates or labels. An exhausted slot remains a
shortfall. Any sample-size amendment must be recorded before labeling and retain
all original attempts. Do not retry a failed construction merely to meet a target.

After labeling, reproduce the saved calibration decision and its transaction-level
uncertainty without further API requests:

```bash
uv run --locked python -m redline_align.data.study_report \
  --collection runs/study-v4-recovery --output runs/study-v4-recovery/pretraining-diagnostics.json
```

This reuses the existing bootstrap over whole calibration contexts, including
both profiles and all retained pairs. It checks the predeclared calibration IDs,
rejects test candidates, and verifies the saved margin against the original
two-pass labels. Incomplete calibration remains exploratory. Confidence intervals
describe uncertainty; they do not replace the point-estimate gate or choose a new
margin. Keep a new report filename if its inputs have changed.

The report also reconstructs every saved train/validation pair from original
first-pass assessments and the fixed margin/cap. Per-split summaries retain the
denominators for candidate validity, distinct unordered pairs, zero-pair contexts,
and opposite Protect/Close winners. Reversals count only pairs retained under both
profiles after selection. These synthetic labels do not establish human-verified
commercial trade-offs. A separate pre-margin summary applies the same validity and
clause-deduplication rules, then compares all unordered pairs before any gap or cap.
It separates ties from pairs with strict directions under both profiles and reports
both denominators and context coverage. Test scenarios never enter these summaries.

## Prepare the fixed 50-pair packet

```bash
uv run --locked python -m redline_align.data.study_review \
  --collection runs/study-v4-recovery --output runs/study-v4-recovery/author-audit
```

Sampling uses seed 20261207, training pairs only, and the already-declared coverage
categories: profile, issue, generator pairing and margin band. Candidate order uses
seed 20261208. The private map retains source IDs and the AI-selected winner;
`packet.md` and `packet.json` omit them. The packet includes the represented party,
full context and constraints, both clauses/rationales, and the declared profile
description/weights. It is not selected for author agreement or profile reversals.
The readable Markdown preserves every field verbatim. Five `batch-*.md` files
present the same 50 items in groups of ten, with identical instructions and A/B
order. These are reading conveniences, not new samples. Review all five batches.

The command fails if fewer than 50 training pairs exist. Do not duplicate rows,
lower the margin, use validation/test pairs, or substitute pilot reviews to fill
the packet. The 50-pair target does not mean 50 independent transactions: report
the actual transaction and distinct unordered-pair counts when interpreting review.

Huzaifa and Alex independently review the same packet, before discussing cases
or viewing AI verdicts/private mappings. Each should copy `response_template.json`
and fill their identity, review date, separate-review and exposure declarations,
and every item. Unknown exposure fields remain blank until the reviewer answers;
they are never assumed to be false.

- Scenario: `C` coherent, `A` ambiguous, `X` contradictory.
- Each candidate: `V` valid, `I` invalid, `U` uncertain.
- If the scenario is C and both candidates are V: preference `A`, `B`, `T` (tie)
  or `U` (uncertain) under the stated profile. Otherwise use `SKIP`.
- Include confidence (`low`, `medium`, `high`) and evidence citing constraint IDs.

Scenario coherence concerns the facts and jointly satisfiable mandatory requirements;
a counterparty proposal that violates them does not by itself make the brief
incoherent. Candidate validity requires supported facts, plausible well-formed
drafting and all mandatory constraints, regardless of the stated profile.

Rank the clause actually written. A rationale or a hypothetical repair does not
fix an invalid clause. A common winner, tie, uncertainty or disagreement is a valid
observation. Do not aim to create profile reversals or to agree with the other author.

## Preserve submissions and freeze

Import a completed original JSON without overwriting it:

```bash
uv run --locked python -m redline_align.data.study_review \
  --output runs/study-v4-recovery/author-audit --submission /path/to/author-review.json
```

The submission must identify the exact packet hash from the template. It is stored
verbatim under a content-addressed filename. Disclosed AI/other-reviewer exposure
does not prevent preservation, but exposed submissions cannot substitute for the
two independent blind reviews required by the initial freeze path. If labels are
submitted in chat, also preserve the original message and exposure disclosures;
structured transcription must not invent missing labels, reasons or metadata.

Ten-item chat submissions can be preserved before the full packet is complete:

```bash
uv run --locked python -m redline_align.data.study_review_batches \
  --audit runs/study-v4-recovery/author-audit \
  --submission /path/to/batch-transcription.json --original /path/to/original-chat.txt
```

The partial record identifies its batch, original packet hash and original-message
hash. Item IDs must match that batch exactly. The importer preserves both files
under content-addressed names without opening the private map. Missing review
dates stay null with `review_date_status: unconfirmed`; preserve wording such as
"same" separately and obtain the actual date before assembling the final review.
Prior-exposure declarations remain reviewer-specific. Partial submissions cannot
pass the full-review report or freeze gates. Do not publish interim agreement,
AI comparisons or adjudicated answers while other items remain under review.

When all five batches are received, `assemble_batches` takes exactly one original
per batch and verifies the packet and raw-message hashes. It preserves each
segment's date and exposure metadata and attaches subsequent exposure
clarifications separately. It never turns a missing disclosure into a negative
answer. Prior AI-assisted overlap blocks the review gate unless a hash-linked
clarification explicitly establishes wording-only assistance without validity or
preference judgments, and records conservative scope. All candidates in reported
and possibly overlapping items are then flagged; this avoids inventing missing
candidate-level details. Original disclosures remain intact. Report judgment
blinding separately from unassisted review; wording assistance remains a limitation.
The dated pretraining clarification in `pre_analysis_plan.md` records this handling.

After both full records are assembled, descriptive human-human agreement may be
reported without opening the private AI mapping. Add `--human-only` to the command
below and choose a separate output path. That path accepts exposed originals,
records whether the blind-review gate fails, and reports explicit denominators
and unresolved findings. It does not certify independent validation, perform AI
comparisons, adjudicate findings, or authorize a freeze. Partial records remain
ineligible for either report path.

Only after both complete independent submissions, compare with the AI mapping:

```bash
uv run --locked python -m redline_align.data.study_review_report \
  --collection runs/study-v4-recovery --audit runs/study-v4-recovery/author-audit \
  --submission /path/to/huzaifa-original.json --submission /path/to/alex-original.json \
  --output runs/study-v4-recovery/author-audit/review-summary.private.json
```

This reproduces the sampled inventory and verifies packet/source hashes before
using the private mapping. It reports scenario and candidate agreement, preference
agreement with explicit rankable/strict denominators, distinct contexts/pairs, and
each author's outcomes against the synthetic winner. All 50 items remain in those
outcome counts: ties, uncertainty and nonrankable cases are not dropped. It records
objective concerns for adjudication but changes no labels. The coverage sample
does not justify a random-sample estimate of population accuracy.

Freeze verifies the original reviews, all source hashes, and calibration/screen
artifacts. Objective concerns require explicit recorded adjudication and a new
version before exclusion decisions are applied consistently to all arms. The
freeze path accepts an explicit author disposition bound to the exact packet,
review versions and source pair file. Its exclusion-only path resolves each
reviewed clause to one source candidate, requires coverage of exactly the objective
concerns, and removes every existing pair containing those candidates before any
arm is built. It preserves `pairs.before_objective_review.jsonl`, the decision
record, original clauses and reviews. No replacement pairs are introduced, no
re-ranking occurs, and the deciding author's action is not attributed to the other
reviewer. The freeze path cannot silently resolve concerns. Subjective preferences
are never changed to agree with the AI labeler. Passing the author audit alone
does not qualify GPU memory: actual completion lengths and one shared training
precision must also be checked before the six matched jobs.
