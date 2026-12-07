# RedlineAlign v2: design of the `redline_align.v2` subpackage

Status: design contract for the v2 pre-analysis plan. Items tagged **[OPEN]** are
decisions the study owner has not made; the code must refuse to run past them.
Items tagged **[GUESS]** are this design's reading where the plan is silent.

## 0. Ground rules

- **No existing file changes.** v2 adds files only: `src/redline_align/v2/`,
  `configs/v2/`, `prompts/v2/`, `tests/v2/`, `docs/v2/`, `scripts/v2_*.py`.
  `make check` (ruff check, ruff format --check, pytest) must stay green; the one
  pre-existing test that needs the pinned training environment is out of scope.
- **Reuse before writing.** Use the repository's own pieces: `schemas.Record`,
  `Scenario`, `Revision`, `Assessment`, `Provenance`; `artifacts` (canonical JSON,
  `digest`, `write_json`, `write_jsonl`, `read_jsonl`); `prompts.render_prompt` and
  `context_payload`; `providers.RequestStore` / `OpenRouterClient` with
  `budget.RequestBudget`; `data.preferences.weighted_score`; `data.splits`;
  `training.runtime` (`load_base`, `make_trainer`, `adapter_digest`, `file_hashes`,
  `check_environment`) and `training.tokenization`.
- Repository style: Python 3.12, ruff line length 100, pydantic `Record` models
  (`extra="forbid"`, frozen), one-line docstrings, no model calls in tests.
- Nothing in v2 makes a paid call or needs a GPU unless a stage function is given
  a real client or runs in the training environment. Tests use fakes.

## 1. Why v2 exists (facts from this repository)

- v1 (margin 0.20): 67 pairs, 0 opposing pairs, 48.75% [44.58, 52.92], 91/120
  identical conditional/pooled clauses.
- Follow-up (margin 0.05): 229 pairs, 9 opposing pairs, 51.67% [48.33, 55.00],
  88/120 identical clauses, learning rate 5e-6, 58 steps.
- So a few opposing pairs inside a mostly non-opposing set did not help. v2 makes
  opposing ("reversal") pairs the core of supervision, checks that training moved
  the policy at all (manipulation check, learning-rate grid) and measures
  controllability directly (E1).

## 2. What differs from v1

| Topic | v1 code | v2 |
| --- | --- | --- |
| Splits | 140/30/30 | 240/40/60 new scenarios; v1's 30 test transactions kept as `v1_test` |
| Menu | 4 candidates (2 strategies x 2 generators) | 8 (4 strategies x 2 generators), profile-blind |
| Grading | one judge | two judges, combined per dimension under three regimes |
| Labels | weighted grade gap above a margin | (a) grade regimes at margin 0, stable across passes; (b) listwise rankings, 4/4 stable |
| Gate | calibration coverage | pilot gates G1 and G2 on 20 validation contexts, one repair, stop rule |
| Training rows | largest gaps, cap 3 | every reversal pair under both profiles + up to 3 non-reversal pairs per context/profile |
| Completion | JSON clause + rationale | clause text only |
| Learning rate | 5e-6 | grid {5e-6, 2e-5, 5e-5}, selected on validation loss, one escalation after a failed manipulation check |
| Runs | 6 | 21 (section 7) |
| Endpoints | paired win rate | E1 directional controllability (primary), E2 win rate, mechanism reversal accuracy |

## 3. Layout

```
configs/v2/study.yaml        all v2 constants; [OPEN] values are null
configs/v2/collection.yaml   roles, request parameters, price limits, budget
prompts/v2/candidate.jinja   four profile-blind variation instructions
prompts/v2/rank.jinja        listwise ranking of a menu under one profile
prompts/v2/policy.jinja      policy prompt; answer is the clause only
prompts/v2/direction.jinja   E1: which of two clauses protects the client more
prompts/v2/compare.jinja     E2: validity of each clause, then preference under a profile
src/redline_align/v2/
  config.py      V2Study and loaders; UndecidedError for [OPEN] values
  schemas.py     v2 records
  aggregate.py   two judges -> one grade vector per regime
  labels.py      grade pair labels, ranking stability, reversals, signal table
  gates.py       G1, G2, repair/stop decision, pilot context selection
  dataset.py     training rows, no-reversal control, arm views
  runs.py        21-run matrix, learning-rate selection and escalation
  collect.py     scenarios, menus, assessments, rankings through RequestStore
  bundle.py      frozen training bundles in the repository's bundle format
  train.py       one training job (wraps training.runtime); validation loss
  policy.py      load base/adapter, clause-only generation, implicit rewards
  endpoints.py   manipulation check, E1, E2, mechanism (pure scoring)
  stats.py       context bootstrap, Holm, missing-outcome bounds
  judge.py       E1/E2 judge requests through RequestStore
  pipeline.py    stage functions over a run directory, with gate enforcement
  cli.py, __main__.py   `python -m redline_align.v2 <stage>`
tests/v2/        one test module per source module, plus an offline end-to-end run
```

## 4. Configuration (`configs/v2/study.yaml`, `v2/config.py`)

```yaml
schema_version: 2
study_id: redline-align-v2
split_seed: 20261207
issue_families: [liability, termination, confidentiality, payment]
split_counts: {train: 240, validation: 40, test: 60}
profiles:                      # weights identical to configs/study.yaml
  protect: {description: ..., sharpened_description: ..., weights: {...}}
  close:   {description: ..., sharpened_description: ..., weights: {...}}
menu:
  strategies: [protective, compromise, risk_allocation, speed_to_signature]   # [GUESS] last two
  generators: [candidate_generator_a, candidate_generator_b]
judges:
  training: [training_judge, training_judge_b]   # roles in collection.yaml; second model id is [OPEN] (null there)
  ranking: training_judge                        # [GUESS]
regimes:
  regime1_min: all dimensions min, validity min
  regime2_max: all dimensions max, validity max
  regime3_domain:
    commercial_alignment: min
    counterparty_acceptability: min
    negotiation_quality: mean
    deal_closing: mean
    client_protection: null    # [OPEN] depends on what "legal correctness" maps to
    validity: min              # [GUESS]
  legal_correctness_maps_to: null   # [OPEN] "validity" or "client_protection"
labels:
  grade_passes: 1              # passes that must agree for a grade label
  ranking_repeats: 2           # x2 display orders = 4 rankings; a pair label needs 4/4
  listwise_validity_regime: regime1_min   # [GUESS] which validity gates the ranked menu
  max_nonreversal_pairs_per_context_profile: 3
gates:
  pilot_contexts: 20
  g1_min_agreement: 0.85
  g2_min_reversals_per_context: 1.0
  g2_min_share_contexts: 0.40
training:
  lr_grid: [0.000005, 0.00002, 0.00005]
  lr_selection_seed: 17
  seeds: [17, 29]
  min_changed_vs_base: 0.30
  min_profile_diff: 0.30
evaluation:
  order_combination: null      # [OPEN] "mean" or "categorical"
  audit_fraction: 0.25
  bootstrap_replicates: 10000
  bootstrap_seed: 20261208
  confidence_level: 0.95
```

`V2Study` validates everything; accessors `resolved_regime(name)`,
`training_judge_roles()`, `order_combination()` raise `UndecidedError` (a
`ValueError` subclass) naming the config key while the value is null. A test
helper `decided(study)` fills placeholders for tests only.

Model ids, request parameters and price limits live in `configs/v2/collection.yaml`
in the same shape as `configs/collection.yaml` + `configs/collection_models.yaml`
(merged into one file: `roles`, `parameters`, `price_limits`, `budget_usd`,
`max_http_attempts`, `seed`, `collection_id: study-v5`), with
`roles.training_judge_b: null` **[OPEN]** and roles `evaluation_judge`,
`audit_judge` as in `configs/models.yaml`.

## 5. Records (`v2/schemas.py`), all `Record` subclasses

- `MenuCandidate`: `id`, `scenario_id`, `revision: Revision`, `strategy`
  (one of the four), `generator` (role name), `provenance`.
- `JudgeAssessment`: `judge` (role), `pass_index`, `assessment: Assessment`.
  Validity of one judge = `assessment.valid`.
- `Aggregated`: `candidate_id`, `scenario_id`, `regime`, `pass_index`, `valid: bool`,
  `scores: dict[str, float]` (five dimensions, 0..2).
- `Ranking`: `id`, `scenario_id`, `profile`, `variant` ("base"|"sharpened"),
  `order` ("forward"|"reversed"), `repeat`, `judge`, `ranked_ids: list[str]`
  (best first, a permutation of the shown ids).
- `PairLabel`: `pair_id` (digest of scenario id and the two sorted candidate ids),
  `scenario_id`, `profile`, `source` (a regime name or "listwise"), `variant`,
  `winner_id`, `loser_id`, `strength: float`.
- `Reversal`: `pair_id`, `scenario_id`, `source`, `protect_winner_id`, `close_winner_id`.
- `TrainingRow`: `id`, `pair_id`, `scenario_id`, `profile`, `source`, `chosen_id`,
  `rejected_id`, `is_reversal: bool`.
- `RunSpec`: `run_id`, `source`, `arm` ("conditional"|"pooled"|"shuffled"|
  "conditional_no_reversal"), `seed`, `learning_rate: float | None`, `purpose`
  ("lr_selection"|"main"|"shuffled_control"|"no_reversal_control").
- `ClauseOutput`: `id`, `scenario_id`, `profile`, `policy_id`, `seed`, `clause: str | None`,
  `raw_text`, `status` ("ok"|"empty"|"truncated").
- `DirectionJudgment` (E1) and `PreferenceJudgment` (E2): ids of the two outputs,
  `judge`, `order`, `status` ("ok"|"missing"), verdict fields; E2 also `left_valid`,
  `right_valid` with v1's precedence rule (valid beats invalid, two invalid tie).

## 6. Labels and gates

- `aggregate.combine(assessments, rule, judges, pass_index)`: a candidate missing
  any required judge is reported incomplete, never silently dropped. Validity under
  `min` = valid for all judges, under `max` = valid for any.
- Grade labels: for every pair of valid, distinct-clause candidates in a scenario
  and each profile, the winner has the higher `sum(w * score) / 2`; exact ties give
  no label; with several passes the winner must agree in all.
- Listwise labels: a pair gets a label under a profile only if all four rankings
  (2 repeats x 2 display orders) of the current variant order the pair the same way.
  Only candidates valid under `listwise_validity_regime` are shown.
- Reversal: a pair labelled under both profiles with different winners.
- G1 (reliability): share of labels that an independent extra measurement
  reproduces (a fifth ranking for listwise; an extra grading pass, index
  `grade_passes`, for regimes) >= 0.85.
- G2 (coverage): reversals per pilot context >= 1.0 and share of pilot contexts
  with a reversal >= 0.40.
- Decision: G1 fail -> stop. G2 pass -> train. G2 fail -> one repair (sharpened
  profile descriptions, 20 *other* validation contexts), then train or stop.
  The repair rewrites profile text, which cannot change grade-regime labels, so
  regimes get no repair **[GUESS]**.
- Incomplete judge data must block a gate decision and labels (raise, rerun).

## 7. Training set, runs, bundles

- Rows per source: every reversal pair as two rows (one per profile, opposite
  winners) + up to 3 non-reversal labelled pairs per context/profile by strength.
  Rows only from the train split; validation rows built the same way from
  non-pilot validation contexts.
- No-reversal control: same number of rows, drawn only from non-reversal pairs;
  the shortfall, if any, is reported, never padded.
- Arm views (same rows, same order): conditional = row's profile description;
  pooled = "Client priorities are unspecified."; shuffled = profile labels
  permuted across rows with a seeded shuffle. Completion = clause text only.
- Run matrix (21): 6 learning-rate selection runs (regime3, conditional and pooled,
  3 rates, seed 17); 12 main (3 regimes x conditional/pooled x 2 seeds);
  2 shuffled (regime3); 1 no-reversal control (regime3, seed 17). Optional 4
  listwise reference runs. Controls reuse the conditional arm's selected rate **[GUESS]**.
- `bundle.export(...)` writes one directory per run in the repository's
  `frozen_training_bundle` shape (`manifest.json` with `jobs`, `files_sha256`,
  tokenizer and template hashes; `training.json` = `configs/training.yaml` with the
  run's learning rate; `{run_id}-train.jsonl`, `{run_id}-validation.jsonl`), so
  `training.bundle.load_bundle` verifies it.
- `train.train_run(root, bundle, run_id, output, smoke_report)` mirrors
  `training.train.train_job` but accepts a smoke report whose settings differ from
  the bundle's only in `learning_rate` (the existing function demands equality, so
  it cannot run a grid). It records the final validation DPO loss.

## 8. Evaluation

- Generation: greedy, `max_new_tokens` 768, per (policy, scenario, profile).
- Manipulation check (validation split, before any test judging): the conditional
  policy must differ from the base policy on >= 30% of inputs and from itself
  across profiles on >= 30% of contexts. One failure -> the same run at the next
  rate up, once. Test judging is refused until every conditional run passes
  (possibly via its escalation) **[GUESS]**.
- E1: for each policy and test context, a judge sees the policy's Protect-prompted
  and Close-prompted clauses (both display orders) and says which protects the
  client more. Score 1 / 0.5 / 0 per order; identical or unparsed drafts score 0
  without a call. H1: conditional minus pooled > 0.
- E2: v1's paired win score (validity precedence, ties half credit), conditional vs
  pooled (primary), vs shuffled, vs base, vs no-reversal.
- Mechanism: for each reversal pair and profile, does the policy's implicit reward
  `beta * (log p_theta - log p_ref)` rank that profile's winner higher. H3:
  conditional > pooled.
- Statistics: percentile bootstrap over contexts (10,000), Holm over H1-H3,
  missing-outcome bounds; no complete-case estimate when outcomes are missing.
- Audit judge on 25% of contexts; agreement reported.

## 9. RedlineBench and what it means for v2

Read from the dataset card and documentation of `crosbylegal/RedlineBench` and from
the pinned copy this repository stores (revision `eee1b679`, the 14 turn-1 tasks).
Not read: the published report and the benchmark's judge code.

- The benchmark is document-level: 140 tasks, three fictional MSA negotiations, four
  turns each. An agent with document tools returns a Word file with tracked changes.
  Attorneys wrote weighted PASS/FAIL criteria (weights 1 to 10, some penalties); a
  three-model panel passes a criterion by strict majority; task reward is the clamped
  weighted pass share. Variants a to e of a task share inputs and differ only in which
  attorney's criteria grade them.
- Its five criterion categories are commercial context, legal correctness, negotiation
  quality, deal-closing orientation and counterparty-acceptance prediction. These are
  the names used in the plan's Regime 3. Four correspond one-to-one to this
  repository's grading dimensions; "legal correctness" has no same-named dimension
  (`client_protection` is the one left over, while its meaning, enforceable and
  internally consistent language, is closer to the validity check). **[OPEN]**
- A 4B clause-only policy cannot produce a RedlineBench score. v1's check is a clause
  adaptation (15 clauses from three turn-1 contracts, pairwise judged with localized
  criteria) and v2 can only do the same kind of descriptive check. With three
  negotiations there is no basis for a significance test.
- For v2, the adaptation should score each clause against its applicable attorney
  criteria as weighted PASS/FAIL, per attorney variant, in addition to the pairwise
  comparison: that reports an absolute, attorney-anchored quantity and keeps the
  variants' disagreement visible. **[GUESS]**, not yet built.
- RedlineBench text must never enter training or validation data.

## 10. Not in this design

Human review tooling. The existing `scripts/modal_*.py` and `scripts/judge_external.py`
are the templates for the Modal launcher and the RedlineBench check.

## 11. Owner decisions of 2026-12-06 (these override anything earlier in this file)

Each item names the code that carries it. `[OPEN]` items stay null and raise `UndecidedError`.

1. **Legal correctness = client protection x validity check.** Per judge, the client-protection
   grade (0-2) is multiplied by that judge's validity (1 or 0) before the judges are combined;
   the product replaces `client_protection` in the aggregated scores of every regime
   (`regimes.legal_correctness: client_protection_x_validity`, `aggregate.combine`). Regime 3
   combines it with `min`. Invalid clauses (owner rule, same day): a clause is dropped only when
   every training judge calls it invalid; otherwise it stays in the menu and an invalid verdict
   zeroes that judge's legal correctness. In config this is validity `max` in every regime plus
   `regimes.invalid_clauses: exclude`, read by `labels.distinct_valid`.
2. **Training judges from unused model families.** `judges.training` lists two or more distinct
   roles; the study file names `training_judge` (GPT-6.1 Sol), `training_judge_b`,
   `training_judge_c`. The owner chose moonshotai/kimi-k3.1-pro and z-ai/glm-5.3
   (`collection.yaml`); with three judges, `mean` and the median diagnostic are well defined.
3. **Display orders.** `evaluation.order_combination: categorical`: a side wins an item only if
   the judge picks it in both display orders; a split scores 0.5. The share of items with a split
   is reported for E1 and E2 as a judge-reliability figure. v1 showed one randomly balanced order,
   so v2 also reports a single-order score (order chosen per item by a seeded hash) as a
   sensitivity figure for comparison with v1.
4. **Identical drafts.** `evaluation.e1_identical_score: 0.5`. The identical-draft rate and E1 on
   differing drafts only are reported beside it.
5. **Separate pilot pool.** `split_counts: {train: 240, pilot: 40, validation: 40, test: 60}`,
   380 scenarios, 95 per issue family. `collect.screen_and_split` calls v1's `assign_splits` with
   validation = 80, then moves 40 of those (10 per family, seeded) to `pilot`.
   `gates.select_pilot_contexts` draws only from `pilot`: 20 for the pilot, the other 20 for the
   one repair. Pilot contexts never produce training or validation rows.
6. **Row cap.** `labels.max_pairs_per_context_profile: 4`: per context and profile at most four
   pairs, reversal pairs first (strongest first), then non-reversal pairs. Two epochs. At most
   240 x 2 x 4 = 1,920 training rows.
7. **A failing regime is dropped, not rescued.** After the pilot (and its one repair) every source
   whose action is not `train` is dropped: no bundles, no runs, and it is reported as a finding.
   The study proceeds only if `gates.required_source` (`regime3_domain`) passes; otherwise the
   stop rule applies. `gates.study_action`, `runs.run_matrix(..., sources=)`.
8. **Staged start.** Stage one trains only the three `regime3_domain` conditional
   learning-rate-selection runs. The rest of the matrix is released only if the selected run
   passes the manipulation check on the validation contexts
   (`training.min_changed_vs_base`, `training.min_profile_diff`; 0.30 each, approved).
   [GUESS] if the selected rate fails, one step up the grid is tried (that run is already
   trained); if that fails too the study stops. This is the only escalation: main runs are not
   escalated. `runs.stage_one`, `evaluate.stage_gate`.
9. **Per-attorney RedlineBench criteria scoring: deferred.** Not built. An option for the
   write-up only. Caveats: the criteria were written for whole-document redlines, so which
   criteria apply to a single clause must be fixed before any model output is seen; 15 clauses
   from 3 negotiations cannot support significance tests.

Two causes of the v1 null, both addressed: the margin removed reversal pairs (item 6 and the
reversal gate), and the model barely moved (88/120 identical clauses at LR 5e-6 over 58 steps;
item 8 and the learning-rate grid). The Dec 5 follow-up had 9 opposing pairs in 229, too few to
separate the two causes.

Added the same day:

10. **Law assumed for validity.** `prompts/v2/score.jinja` is v1's scoring prompt plus one
    instruction: where a constraint check or well-formedness turns on legal enforceability, assume
    the governing law stated in the context, otherwise ask whether the clause would be generally
    enforceable across US states. v1's validity is constraint checks, factual support and
    well-formedness, not a general enforceability verdict, so the instruction only bites where
    those depend on enforceability. This differs from v1's prompt.
11. **Median-judge diagnostic.** `pipeline.median_diagnostic` reports how often combining the three
    judges' scores by their median (RedlineBench's majority rule) would flip a training label
    relative to each regime's rule. No extra training runs. Cautions for the write-up: `min` departs
    from the benchmark's majority rule, and the case for `min` on counterparty acceptability is the
    weakest of the three `min` dimensions.
12. **Test-set discipline.** Stages of experiments are tuned on pilot and validation contexts only.
    The test contexts are judged once, after a final configuration is fixed; `pipeline.grade`,
    `rank` and `label_split` refuse test contexts before the stage gate. Stage notes:
    `docs/v2/STAGES.md`.
13. **Deferred: RedlineBench sub-turn wrapper.** Wrap the clause model to edit each clause of a
    contract (with a "leave as is" option) and emit a full tracked-changes turn. Later turns use the
    task's own supplied document, not our earlier output, because the benchmark's criteria are
    written against those documents. Not built; design first.

Added 2026-12-06 for the tonight GPU runs:

14. **DPO beta is a swept setting.** `training.beta_grid: [0.1, 0.03, 0.01]` (first value equals
    `configs/training.yaml`'s beta, which stays unchanged), swept with the learning rate in stage one:
    `runs.stage_one` is the 9 conditional (learning rate x beta) runs, and `run_matrix` now has 27
    runs (31 with the listwise reference). A run with a non-default beta has `__beta{beta:g}` in its
    id; default-beta ids are unchanged. `runs.with_rates(..., beta)` applies the gate's beta to the
    pooled sweep and to main, shuffled and control runs [GUESS]. `bundle.export` writes the run's
    beta into `training.json` and the job; `train.train_run` asserts it against the job and
    `train.smoke_matches` ignores it, so one smoke covers every beta. **Caveat:** validation DPO loss
    is NOT comparable across beta (the loss scale depends on beta). Selection across beta uses
    `runs.stage_one_ranking` (reward accuracy, part 15), and the conditional loss pick in
    `runs.select_rates` uses only the default-beta runs.
15. **Training-time reward gate (no judge calls).** `policy.reward_accuracy` returns, for the
    validation rows, the share with a positive implicit-reward margin (overall, on reversal rows, and
    by label profile). The margin is the unscaled log-probability gap, so the accuracy does not depend
    on beta. `train.train_run` computes it with the validation loss in one pass and writes both to
    `result.json` (`validation_reward`). Validation rows carry `is_reversal` (added by
    `pipeline.export_bundles`); `label_profile` was already present. `runs.stage_one_ranking` orders
    the stage-one runs by reversal accuracy, then accuracy, then lower rate, then higher beta.
