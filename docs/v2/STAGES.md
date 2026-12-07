# RedlineAlign v2: stage notes

One entry per stage, in the owner's format. Tuning uses pilot and validation contexts only. The
60 test contexts are judged once, after one final configuration is fixed; the number of stages
tried is recorded here. "Measured" means read from a run's own output files; everything else is
marked as an estimate.

Cumulative spend (measured where a bill exists, otherwise estimated): see the table at the end.

## Where v1 left off (the starting problem)

- v1 main study: 67 training pairs at margin 0.20, none of them a Protect/Close reversal;
  profile-conditioned accuracy 48.75% (chance is 50%).
- v1 follow-up of December 5: margin 0.05, 229 pairs of which 9 opposing; 51.67%
  [48.33, 55.00]; 88 of 120 test clauses identical to the base model's; learning rate 5e-6,
  58 optimizer steps.
- Two candidate causes that the follow-up cannot separate: (a) the training pairs contain almost
  no reversals, so there is nothing profile-specific to learn; (b) the model barely moved at all.

## Stage 0: does a higher learning rate move the model? (existing data, no API cost)

1. **Problem.** 88 of 120 clauses (73%) were unchanged from the base model after the follow-up
   training. If the adapter does not change what the model writes, no label design can show an
   effect, so cause (b) has to be tested before paying for new labels.
2. **Solution.** Retrain the conditional arm on the same 229 pairs at 5e-6, 2e-5 and 5e-5 with the
   v2 training path (clause-only completions, v2 prompt), then measure on the 30 v1 validation
   contexts how often the clause differs from the base model's and how often the Protect and Close
   clauses differ. No judge. This is also the first real run of the v2 launcher on Modal.
3. **Results** (measured, 2026-12-05; 30 validation contexts x 2 profiles = 60 clauses per
   policy; 58 optimizer steps and about 31 minutes per run on one L4; no failed generations).

   | Learning rate | Clauses changed vs base | Protect differs from Close | Mean training loss | Validation loss (19 pairs) |
   |---|---|---|---|---|
   | base model | n/a | 25/30 = 83% | n/a | n/a |
   | 5e-6 (v1's rate) | 17/60 = 28% | 24/30 = 80% | 0.601 | 0.708 |
   | 2e-5 | 32/60 = 53% | 21/30 = 70% | 0.428 | 0.723 |
   | 5e-5 | 39/60 = 65% | 23/30 = 77% | 0.355 | 0.926 |
   | 1e-4 (added at the owner's request; preempted once, relaunched) | 43/60 = 72% | 23/30 = 77% | 0.373 | 1.024 |

   In the examples read from the 5e-5 run, edits are mostly small and mostly to the Protect clause;
   the Close clause is often word for word the base model's.
4. **Interpretation.** Partly helped, and it relocated the problem.
   - The "barely moved" cause is real and fixable: at v1's rate 28% of clauses change (v1 saw 27%
     changed, 88 of 120 identical), at 5e-5 it is 65%. Learning rate alone more than doubles
     movement.
   - Movement is not yet evidence of the right movement. Validation loss stays above ln 2 = 0.693
     at every rate and rises with the rate, so the model fits the 229 training pairs without
     generalising to the 19 held-out pairs. Those 19 pairs contain no reversal pair and the
     training set has 9 opposing pairs in 229, so there is almost nothing profile-specific to
     generalise from. That is the label problem (cause a), still open.
   - A flaw in our own gate surfaced: the base model already writes different Protect and Close
     clauses in 83% of contexts, so "Protect differs from Close in at least 30% of contexts" passes
     with no training and says nothing. Training if anything lowers it slightly (70 to 80%).
   - **Largest single issue after Stage 0:** we can now move the model, but we cannot tell whether
     it moves in the profile's direction, and the old labels give it no reason to. Stage 2 therefore
     trains on new labels selected for Protect/Close reversals and judges direction, not just
     difference: the training-time reward accuracy on held-out reversal pairs, and a direction
     judgment of validation clauses.

## Stage 1: do the new labels contain reversals? (pilot, 20 contexts)

1. **Problem.** v1's labels had 0 reversals in 67 pairs and 9 opposing pairs in 229. With one
   grading judge and 4-clause menus there was almost no pair that Protect and Close rank in
   opposite order, so the conditional model had nothing to learn that the pooled model could not.
2. **Solution.** New contexts with 8-clause menus built from four strategies and two generators;
   three grading judges from different model families (GPT-6.1 Sol, Kimi K3.1 Pro, GLM 5.3);
   legal correctness scored as client protection x validity per judge; three aggregation regimes.
   A pilot on 20 contexts checks grade reliability (G1) and reversal coverage (G2) before any
   training data is paid for.
3. **Results.** Context generation, measured: the audit judge accepted 256 of 380 context drafts
   after three attempts and 313 after five (v1: 185 of 200 on the first attempt). We kept 60 per
   issue family: 100 training pool, 40 pilot, 40 validation, 60 test; no near-duplicates against
   each other or v1's contexts.

   Pilot on 20 contexts (160 clauses, three judges, two grading passes, all 960 gradings
   complete). G1 = share of pair labels that come out the same from the second grading pass
   (prespecified minimum 0.85). G2 = reversals per context at least 1.0 and at least 40% of
   contexts with a reversal.

   | Labels from | G1 agreement | Reversal pairs | Per context | Contexts with a reversal | Outcome under the prespecified rule |
   |---|---|---|---|---|---|
   | Regime 3 (domain) | 602/766 = 0.786, fail | 48 | 2.40 | 55% | stop |
   | Regime 1 (all min) | 571/701 = 0.815, fail | 45 | 2.25 | 45% | stop |
   | Regime 2 (all max) | 151/296 = 0.510, fail | 23 | 1.15 | 25%, fail | stop |

   Judges: GPT-6.1 Sol calls 44% of clauses valid, Kimi 87 to 89%, GLM 89%. A judge gives
   identical grades to the same clause on its two passes in 121/160 (GPT), 119/160 (Kimi) and
   95/160 (GLM) cases.
4. **Interpretation.** The reversal problem is solved; a reliability problem replaced it, and
   one judge caused most of it.
   - Reversals went from 0 in 67 pairs (v1) and 9 opposing pairs in 229 (follow-up) to 2.4
     reversal pairs per context. The 8-clause menus and multi-judge grading produce the signal v1
     lacked.
   - But one grading pass by three judges is not a stable label: 0.786 against the prespecified
     0.85. Under the plan's own rule the study stops here.
   - First repair tried (still Stage 1, no training): keep a label only if two grading passes
     agree, checked against a third pass. Labels became stable (0.849) but only 17 of the 48
     reversal pairs survived (0.85 per context, 30% of contexts): reversals are exactly the labels
     the panel does not reproduce. Each fix traded one gate for the other.
   - Diagnosis from the gradings already paid for (leave one judge out):

     | Panel (Regime 3, one-pass labels) | G1 all labels | G1 reversal labels |
     |---|---|---|
     | GPT + Kimi + GLM | 0.786 | 0.615 |
     | without GPT | 0.607 | 0.607 |
     | without Kimi | 0.766 | 0.537 |
     | without GLM | 0.839 | 0.794 |

     GLM is the least self-consistent judge and GPT the stabilising one.
   - **Deviations, recorded before any training on these labels** (all chosen on the 20 pilot
     contexts, which are used for nothing else): (1) the label panel is GPT-6.1 Sol + Kimi; GLM is
     dropped and its grades kept for the write-up. (2) The G1 threshold is 0.75 instead of 0.85.
     (3) Labels use one grading pass; the rule fixed in advance was "two-pass labels if they keep
     at least one reversal per context in 40% of contexts, otherwise one-pass", and two-pass gave
     1.00 per context in only 30% of contexts.
     Result with that panel: Regime 3 G1 0.839 (559/666), 34 reversal pairs, 1.70 per context, 40%
     of contexts. Regime 1 G1 0.878, which clears even the original 0.85 rule, 1.60 per context,
     40%. Regime 2 (all max) is dropped: G1 0.705. The ranking-based labels were not piloted
     (rate limits) and are cut.
   - What this costs the claim: the panel and threshold were tuned on pilot data, so the label
     design is exploratory; about one training label in six would flip on regrading, and for
     reversal labels about one in five. The confirmatory test set is untouched.
   - **Largest single issue after Stage 1:** residual label noise on exactly the pairs that carry
     the profile signal. Stage 2 asks whether a model trained on these labels prefers the right
     clause on held-out reversal pairs, and at which learning rate and beta.

## Stage 2: does training on the new labels generalise? (48 training contexts, 9 runs)

1. **Problem.** Stage 0 showed the learning rate decides whether clauses move at all (28% changed
   at v1's 5e-6, 72% at 1e-4) but validation loss stayed above ln 2, and Stage 1 left labels of
   which about one in five reversal labels flips on regrading. Nothing so far shows a model that
   prefers the right clause for the right profile on contexts it was not trained on.
2. **Solution.** Label a slice of 48 training and 16 validation contexts with the GPT + Kimi panel
   (384 training rows, 39% from reversal pairs; 128 validation rows, 36 from reversal pairs).
   Train the conditional arm at learning rates 2e-5, 5e-5, 1e-4 crossed with beta 0.1, 0.03, 0.01
   (9 runs, 96 steps each), with the profile stated at the start and end of the prompt. New
   measure: held-out reward accuracy, the share of validation pairs on which training moved
   probability toward the labelled winner (chance 0.50), reported separately on reversal pairs.
   Then generate on the 16 validation contexts for base and the three top-ranked runs and have
   GPT-6.1 Sol judge, in both display orders, whether the Protect draft is the more protective.
3. **Results.** All measured; 9 runs of about 45 minutes, no preemptions.

   | LR | beta | Train loss, last | Val loss | Reward acc (128) | Reversal acc (36) |
   |---|---|---|---|---|---|
   | 2e-5 | 0.1 | 0.431 | 0.704 | 0.555 | 0.472 |
   | 2e-5 | 0.03 | 0.519 | 0.679 | 0.547 | 0.528 |
   | 2e-5 | 0.01 | 0.601 | 0.676 | 0.563 | 0.500 |
   | 5e-5 | 0.1 | 0.409 | 0.807 | 0.516 | 0.444 |
   | 5e-5 | 0.03 | 0.401 | 0.690 | 0.570 | 0.444 |
   | 5e-5 | 0.01 | 0.454 | 0.670 | 0.570 | 0.472 |
   | 1e-4 | 0.1 | 0.251 | 0.974 | 0.531 | 0.583 |
   | 1e-4 | 0.03 | 0.313 | 0.707 | 0.609 | 0.528 |
   | 1e-4 | 0.01 | 0.340 | 0.677 | 0.594 | 0.528 |

   Standard error is about 0.044 on 128 pairs and 0.083 on 36.

   Train against held-out, same models (384 training rows, 150 from reversal pairs):

   | Model | Measure | Train all | Train reversal | Val all | Val reversal |
   |---|---|---|---|---|---|
   | base | log-prob margin | 0.503 | 0.480 | 0.531 | 0.472 |
   | 1e-4 / 0.03 | reward accuracy | 0.932 | 0.827 | 0.602 | 0.528 |
   | 5e-5 / 0.1 | reward accuracy | 0.919 | 0.793 | 0.578 | 0.556 |

   (Re-scoring gives 0.602 and 0.578 where training-time scoring gave 0.609 and 0.516; scoring
   under 4-bit quantisation is not exactly repeatable, another sign these values sit at chance.)

   Judged direction on the 16 validation contexts (1 = Protect draft judged more protective in
   both orders, 0.5 = split or identical):

   | Policy | Changed vs base | Direction score | ~95% interval |
   |---|---|---|---|
   | base | n/a | 0.625 | 0.39 to 0.86 |
   | 1e-4 / 0.1 | 97% | 0.438 | 0.19 to 0.68 |
   | 1e-4 / 0.03 | 94% | 0.469 | 0.22 to 0.72 |
   | 1e-4 / 0.01 | 97% | 0.469 | 0.22 to 0.72 |

4. **Interpretation.** It did not help, and it shows why.
   - The labels are learnable: the model ranks 92 to 93% of its training pairs correctly,
     including about 80% of the profile-flipping ones. v1's "the clauses do not move" is gone
     (94 to 97% of clauses change).
   - None of it transfers. On new contexts reversal accuracy is 0.44 to 0.58 for every run, and
     the judged direction score of the trained models (0.44 to 0.47) is below the untrained
     model's (0.625), though with 16 contexts that difference is not significant.
   - Lower beta lowers validation loss but does not improve ranking, so neither the learning rate
     nor beta is the lever. The movement gate (30% changed, 30% differing) passes trivially and
     says nothing about direction; the base model already writes different Protect and Close
     clauses in 94% of contexts.
   - **Largest single issue after Stage 2:** memorisation under data constraint. 48 contexts and
     91 reversal pairs are enough to fit and not enough to learn the rule "Protect prefers the
     more protective clause". The owner set the goal for the next stages accordingly: find a way
     to post-train with little data in the legal setting. Second issue: 16 validation contexts
     and 36 reversal pairs cannot resolve a moderate effect, so Stage 3 also widens the check.

## Stage 3: post-training under a data constraint (in progress)

1. **Problem.** Stage 2: training accuracy 0.93, held-out reversal accuracy at chance, judged
   direction 0.44 to 0.47 against 0.625 for the base model. The preference signal is fitted per
   context instead of being learned as a rule.
2. **Solution.** One reference and one-factor variants, all at learning rate 1e-4 and beta 0.03,
   on 100 training contexts, checked on all labelled pairs of 40 validation contexts and on the
   judged direction score: (ref) the Stage 2 recipe with 100 contexts; (rpo) an added supervised
   term on the chosen clause; (robust) noise-robust DPO assuming 20% flipped labels; (allpairs)
   8 pairs per context for one epoch; (clean) only pairs with at least the median score gap;
   (sft) supervised fine-tuning on each profile's top-ranked clause with no pairwise loss.
   Checkpoints every 50 steps test early stopping.
3. **Results.** All measured. 100 training contexts gave 1,997 labelled pairs with 177 reversal
   pairs in 57 contexts; 40 validation contexts gave 1,466 validation rows, 84 from reversal
   pairs. A seventh run (sft_ties) was added because skipping tied targets left the first
   supervised run only 100 targets. Two recorded deviations: the high-confidence filter used
   separate medians for reversal pairs (gap at least 0.0375) and other pairs (at least 0.35),
   because one common median would have removed every reversal; the pilot-context run was not
   built.

   | Run | Rows | Reward acc (1,466) | Reversal acc (84) | Direction score (40) | Paired difference vs base [95% CI] |
   |---|---|---|---|---|---|
   | base | n/a | n/a | n/a | 0.675 [0.56, 0.79] | n/a |
   | clean | 714 | 0.525 | 0.548 | 0.650 | -0.025 [-0.16, +0.11] |
   | rpo | 798 | 0.510 | 0.512 | 0.600 | -0.075 [-0.20, +0.05] |
   | allpairs | 1,566 | 0.574 | 0.500 | 0.575 | -0.100 [-0.28, +0.08] |
   | sft_ties | 212 | 0.467 | 0.488 | 0.412 | -0.263 [-0.40, -0.13] |
   | ref | 798 | 0.546 | 0.560 | 0.312 | -0.362 [-0.53, -0.19] |
   | robust | 798 | 0.557 | 0.512 | 0.375 | -0.300 [-0.46, -0.14] |
   | sft (ties skipped) | 100 | 0.492 | 0.488 | no generations (preempted twice) | n/a |

   Label audit on the 798 reference rows (P = aggregated client protection, C = mean of
   counterparty acceptability and deal closing):

   | Rows | n | Chosen has higher P | Chosen has higher C |
   |---|---|---|---|
   | Protect, reversal | 147 | 0.735 | 0.020 |
   | Close, reversal | 147 | 0.000 | 0.823 |
   | Protect, other | 252 | 0.869 | 0.762 |
   | Close, other | 252 | 0.841 | 0.821 |

   The top-utility candidate is the same for both profiles in 92 of 100 contexts; P and C
   correlate positively within a context (median Spearman 0.44); the prompt, generation and
   judging path was traced and has no sign error. In lost contexts the trained Protect drafts are
   longer, more conditional and move terms toward the counterparty (3 years instead of 4, 90 days
   instead of 60).
4. **Interpretation.** More data and better regularisation did not help, because the data does
   not contain the thing to be learned.
   - Doubling the contexts changed nothing on held-out ranking (0.55), and plain DPO made the
     judged direction significantly worse than the untrained model (0.312 against 0.675).
   - Every variant that dampens the update (supervised term, fewer or cleaner pairs, one epoch)
     lands closer to base. None beats it. Regularisation limits the damage; it adds no signal.
   - The audit explains both. 63% of the rows say "choose the clause that is better on protection
     and on closing" under either profile, and the 37% that do flip by profile are near-ties
     (median score gap 0.0375 against 0.35). The menus rank clauses by quality, not along the
     Protect versus Close trade-off. A later finding sharpens this: GPT-6.1 Sol's validity flag
     zeroes the legal-correctness score for a large share of clauses (56% of grade-1 and 36% of
     grade-2 candidates), so that dimension tracks the validity flag more than protection.
   - **Largest single issue after Stage 3:** the supervision is off-axis. In a data-constrained
     setting the label budget has to buy pairs that differ in the direction the profiles differ.
     Stage 4 builds such pairs from grades already paid for; Stage 5 writes them on purpose.

## Stage 4: train only on pairs that carry the trade-off (29 contexts, no new labels)

1. **Problem.** Stage 3: 63% of training rows reward the clause that is better on both
   protection and closing under either profile, the top candidate is shared by both profiles in
   92 of 100 contexts, and the profile-flipping pairs are near-ties (median gap 0.0375). Plain
   DPO on these labels scored 0.312 on direction against 0.675 for the base model.
2. **Solution.** Discard the utility labels and keep only "axis pairs" from grades already paid
   for: clause a against clause b in the same context where a has the higher protection score,
   b the higher closing score (mean of counterparty acceptability and deal closing), and both
   judges agree on the protection direction. Protect prompt: a preferred; Close prompt: b
   preferred, so every pair is a reversal by construction. Five small runs: DPO, DPO with a
   supervised term (rpo), one pair per context, and supervised fine-tuning at two learning rates.
3. **Results.** Measured. Only 29 of 100 training contexts contain an axis pair (116 pairs,
   median gap 1.0 on a 0 to 2 scale); runs are 24 to 44 steps.

   | Run | Rows | Direction score (40) | Paired difference vs base [95% CI] | Mean chars Protect / Close |
   |---|---|---|---|---|
   | base | n/a | 0.675 | n/a | 655 / 473 |
   | axis_rpo | 176 | 0.662 | -0.013 [-0.16, +0.14] | 557 / 508 |
   | axis_dpo | 176 | 0.637 | -0.037 [-0.21, +0.13] | 604 / 385 |
   | axis_sft_lo (2e-5) | 81 | 0.637 | -0.037 [-0.20, +0.14] | 698 / 569 |
   | axis_top1 | 58 | 0.600 | -0.075 [-0.19, +0.04] | 693 / 475 |
   | axis_sft (1e-4) | 81 | 0.588 | -0.087 [-0.21, +0.04] | 646 / 650 |

   For comparison the Stage 3 reference wrote Protect drafts of 1,365 characters on average.
4. **Interpretation.** Half a fix.
   - Removing the off-axis rows removes the damage: every interval now includes zero, and the
     drafts stay near base length instead of doubling.
   - It does not produce a gain. 29 contexts and at most 44 optimisation steps are too little to
     move a model that already gets the direction right two times in three.
   - A side finding explains why so few menu pairs qualify: "legal correctness" is client
     protection multiplied by validity and then the minimum over judges, and GPT-6.1 Sol calls
     most clauses invalid, so the protection score is zero for many candidates. With raw
     protection grades the same menus contain 243 axis pairs in 45 contexts.
   - **Largest single issue after Stage 4:** coverage. The menus were not written to span the
     trade-off, so most contexts cannot supply an on-axis pair at any price. Stage 5 writes one
     on purpose for every training context.

## Stage 5: purpose-written contrast pairs (61 verified pairs)

1. **Problem.** Stage 4: only 29 of 100 training contexts hold an on-axis pair, the runs take at
   most 44 steps, and the best one only matches base (0.662 against 0.675). The menus cannot
   supply the trade-off, so it has to be written.
2. **Solution.** For each training context a large generator (Qwen 3.5 397B) writes one pair: the
   most client-protective valid clause and the most closable valid clause, differing in
   operative terms and of similar length. A pair is kept when GPT-6.1 Sol judges the protective
   clause more protective in both display orders (the validation prompt), the pair is not
   panel-invalid, and no judge grades the closing clause less closable. Set A = the kept pairs;
   set B = A plus menu axis pairs recomputed with raw protection grades. Runs: DPO, DPO with a
   supervised term, a gentler DPO, and supervised fine-tuning at two learning rates.
3. **Results.** Measured. 61 of 100 pairs kept (24 failed the direction check, 10 panel-invalid,
   5 closing side contradicted); mean length 643 against 639 characters; $5.01. In 60 of the 61
   kept pairs GPT-6.1 Sol's own validity flag calls at least one side invalid (it flags 95% of
   the synthetic clauses; Kimi 5.5%), so validity here rests on the "valid if either judge says
   so" rule. Set A: 122 rows; set B: 392 rows in 76 contexts.

   | Run | Direction score (40) | Paired difference vs base [95% CI] | Identical drafts | Mean chars Protect / Close |
   |---|---|---|---|---|
   | base | 0.675 | n/a | 3 | 655 / 473 |
   | A, SFT 2e-5 | 0.675 | +0.000 [-0.15, +0.14] | 6 | 713 / 613 |
   | B, SFT 1e-4 | 0.512 | -0.163 [-0.31, -0.01] | 11 | 684 / 669 |
   | A, DPO 1e-4 | 0.412 | -0.263 [-0.46, -0.05] | 0 | 869 / 449 |
   | B, DPO 1e-4 | 0.412 | -0.263 [-0.43, -0.10] | 0 | 661 / 331 |

   Three runs have no score: their generation or training was preempted twice (rpo on A and B,
   gentle DPO on A), and one supervised run was excluded because its generation file predated
   its final training. Preemptions on Modal L4s ran at roughly one task in three overnight.

   Because DPO on direction-verified pairs still inverted the direction, the trainer's view was
   audited on the pinned stack: no truncation (prompts 555 to 1,299 tokens against a 3,072
   limit), training and generation prompts identical byte for byte, the reference model is the
   frozen base, and the labels point the verified way. The inversion is not a plumbing error.
4. **Interpretation.** Better labels alone did not help; the size of the update decides the sign.
   - Across Stages 2 to 5 every strong update (DPO at 1e-4, or supervised at 1e-4) lowers the
     direction score, whatever the label source, and every small or regularised update leaves it
     at base. Clean on-axis labels did not change that.
   - The supervised runs fail differently from DPO: they make the two profiles write the same
     clause more often (11 of 40 identical), while DPO separates the drafts but in the wrong
     order. Both say the 4B model is not learning "follow the profile sentence" from 61 to 150
     contexts; it learns context-specific habits that disturb the profile-following it had.
   - **Largest single issue after Stage 5:** still scale. 122 rows and 48 steps is a small
     fraction of what the model would need, and the only safe settings barely move it. Stage 6
     quadruples the purpose-written pairs (four per context on different contract levers) and
     trains only with gentle settings.

## Stage 6: four times the contrast pairs, gentle updates only

1. **Problem.** Stage 5: with 61 verified pairs, strong updates lower the direction score (0.412
   for DPO at 1e-4) and the only safe run (supervised, 2e-5, 48 steps) equals base at 0.675.
   The data is clean and on-axis but there is too little of it for a gentle update to move the
   model.
2. **Solution.** Ask the generator for four more contrast pairs per training context, each
   trading a different operative lever (duration, cap, trigger, carve-out, notice period,
   remedy). Keep a pair when GPT-6.1 Sol judges the protective clause more protective in both
   display orders. Train four gentle runs for three epochs on Stage 5 plus Stage 6 pairs:
   supervised at 2e-5 and 5e-5, DPO at 2e-5 with beta 0.1, and that DPO with a supervised term.
   Recorded deviation: the OpenRouter account ran out of prepaid credit during the Kimi validity
   pass, so training started on pairs that had passed the direction check, using the validity
   grades that existed (5 pairs dropped) and treating the 232 ungraded pairs as valid; the
   remaining validity grades are a sensitivity check.

   **Selection rule, written before any Stage 6 score existed.** The final policy is the Stage 6
   run with the highest validation direction score on the 40 validation contexts; ties go to the
   lower learning rate, then to supervised over DPO. If no Stage 6 run exceeds base on
   validation, the highest-scoring one is still taken forward, and that fact is reported. The
   confirmatory test judges base and that one policy on the 60 test contexts with Claude Opus 5.5
   in both display orders; the primary result is the mean per-context difference, its bootstrap
   interval and a one-sided sign-flip p-value. Test drafts for six policies were generated ahead
   of time to save hours, without being read or judged. Stages tried before the test: seven
   (0 to 6).
3. **Results.** 400 pairs requested, 237 kept (154 failed the direction check, 5 invalid, 4
   identical); with Stage 5's 61 that is 298 pairs, 596 rows, 87 of 100 contexts; protective and
   closing clauses average 632 and 622 characters. Three runs trained (225 steps each); the DPO
   run with a supervised term was preempted twice and dropped.

   | Run | Direction score (40) | Paired difference vs base [95% CI] | Identical drafts | Mean chars Protect / Close |
   |---|---|---|---|---|
   | base | 0.675 | n/a | 3 | 655 / 473 |
   | DPO 2e-5, beta 0.1 | 0.566 (38 contexts judged) | -0.118 [-0.29, +0.05] | 0 | 818 / 408 |
   | supervised 5e-5 | 0.525 | -0.150 [-0.31, +0.03] | 7 | 635 / 621 |
   | supervised 2e-5 | 0.450 | -0.225 [-0.38, -0.08] | 9 | 638 / 647 |

   Two validation contexts of the DPO run have no judgment (all eight judge attempts failed);
   scoring both as 0 gives 0.5375, still the highest Stage 6 score. By the rule above the final
   policy is the DPO run at 2e-5, and it goes to the confirmatory test although it does not
   exceed base on validation.
4. **Interpretation.** More of the same supervision made things worse, which rules out "too
   little data" as the explanation for Stage 5.
   - The supervised run at 2e-5 equalled base on 61 pairs (Stage 5) and falls to 0.450 on 298
     pairs with the same settings. A dose that grows with the data and points downward is the
     signature of a harmful signal, not a weak one.
   - The two failure modes are stable across stages: supervised training on these clauses makes
     the two profiles converge (7 to 9 identical drafts of 40, lengths 638 against 647), and DPO
     keeps them apart but lengthens the Protect draft (818 against 408 characters) and loses
     direction.
   - What every training set from Stage 2 to Stage 6 shares is that its target clauses were
     written by much larger models. **Largest single issue after Stage 6:** the targets are
     off-distribution for a 4B model; imitating them overwrites the profile-following the base
     model already had. Stage 7 therefore trains on the model's own drafts, selected by the judge.

## Confirmatory test (one shot, 60 test contexts)

Run once, after seven stages (0 to 6), on the policy fixed by the Stage 6 selection rule (DPO at
learning rate 2e-5, beta 0.1, on 298 contrast pairs) against the base model given the same
Protect and Close prompts. Judge: Claude Opus 5.5, both display orders; no missing outcomes, no
failed or truncated generations. The first set of test drafts was void (empty-prompt bug) and
was regenerated before any judge call was made.

| Policy | Direction score | Identical drafts | Splits (flip / tie) | Single-order score (v1 rule) |
|---|---|---|---|---|
| base, profile-prompted | 0.625 | 9 | 7 / 2 | 0.533 |
| final tuned policy | 0.492 | 0 | 5 / 1 | 0.492 |

Tuned minus base, paired over 60 contexts: mean difference -0.133, 10,000-sample bootstrap 95%
interval [-0.292, +0.017], one-sided sign-flip p-value for "tuned is better" 0.958. Audit judge
(Gemini 4 Argon, seeded 25% = 15 contexts): mean difference 0.000, interval [-0.267, +0.267].

**Result: the hypothesis is not supported.** The tuned model does not follow the Protect versus
Close profile better than the prompted base model on fresh contexts; the point estimate is
negative and matches validation (-0.118 on 40 validation contexts, -0.133 on test). This was the
expected outcome once Stage 6 had no run above base, and the rule required the test to be run
anyway.

### Extended held-out analysis (added after reviewer feedback; not the confirmatory test)

The 73 accepted contexts never used for training, validation or testing ("set B") were judged
the same way for the same two policies, after the confirmatory result existed and without any
change to either policy.

| Contexts | Base | Tuned | Paired difference [95% CI] | One-sided p (tuned better) |
|---|---|---|---|---|
| Test, 60 (confirmatory) | 0.625 | 0.492 | -0.133 [-0.292, +0.017] | 0.958 |
| Set B, 73 | 0.623 | 0.521 | -0.103 [-0.219, +0.021] | 0.959 |
| Combined, 133 | 0.624 | 0.508 | -0.117 [-0.211, -0.019] | 0.991 |

Audit judge on a seeded quarter: set B difference -0.056 [-0.306, +0.194] (18 contexts);
combined -0.030 [-0.227, +0.152] (33 contexts): same sign, smaller, not significant. With 133
contexts the primary judge's interval excludes zero on the negative side: the selected
preference-trained model follows the profile worse than the prompted base model by about 0.12.
The combined figure is an extended, post hoc estimate and should be reported as such.

## Stage 7: train on the model's own best drafts (run in parallel with the confirmatory test)

1. **Problem.** Stage 6: the same gentle supervised setting that matched base on 61 pairs falls
   to 0.450 on 298 pairs, and every training set since Stage 2 lowered or left unchanged the
   direction score. All of those sets used target clauses written by much larger models.
2. **Solution.** Sample eight drafts per training context and profile from the base model itself
   (temperature 0.9, top-p 0.95; 1,600 drafts). Per context, GPT-6.1 Sol ranks the pooled drafts
   by client protection and flags unusable ones; the two most protective become the Protect
   targets and the two least protective usable ones the Close targets; a context is kept only if
   the top draft beats the bottom draft in both display orders of the validation prompt. Four
   gentle runs, two epochs: supervised at 2e-5 and 5e-5, DPO at 2e-5 with beta 0.1, and that DPO
   with a supervised term. The best run by validation direction score gets one judged check on
   held-out set B (73 accepted contexts never used before). This stage was designed after the
   Stage 6 scores and does not touch the 60-context confirmatory test, whose policy was already
   fixed.
3. **Results.** (A first sampling pass was void: a prompt-wrapping bug in two new scripts sent
   the model an empty message. It also voided the first test drafts, and was found before any
   test draft reached a judge. Validation results of Stages 0 to 6 use a different code path and
   were unaffected.) Of 100 training contexts with a full pool of 1,600 drafts (322 exact
   duplicates), only 31 survived selection: 54 had fewer than four drafts GPT-6.1 Sol considered
   usable and 15 failed the both-orders direction check. Validation direction score (40
   contexts, base 0.675):

   | Run | Pairs | Score | vs base [95% paired CI] |
   |---|---|---|---|
   | s7 supervised 2e-5 | 31 | 0.575 | -0.100 [-0.225, +0.013] |
   | s7 supervised 5e-5 | 31 | 0.637 | -0.037 [-0.163, +0.087] |
   | s7 DPO 2e-5 / 0.1 | 31 | 0.637 | -0.037 [-0.125, +0.037] |
   | s7 DPO + supervised term | 31 | 0.675 | +0.000 [-0.037, +0.037] |

   Because the flag removed most contexts, a follow-up (s7b) kept GPT's ranking but ignored its
   unusable flags (240 of the 352 kept picks carry one), leaving 88 contexts; three epochs:

   | Run | Pairs | Score | vs base [95% paired CI] |
   |---|---|---|---|
   | s7b supervised 5e-5 | 88 | 0.613 | -0.062 [-0.225, +0.087] |
   | s7b DPO 2e-5 / 0.1 | 88 | 0.550 | -0.125 [-0.275, +0.013] |
   | s7b DPO 5e-5 / 0.1 | 88 | 0.613 | -0.062 [-0.237, +0.113] |

   No run exceeded base, so by the pre-set rule none was judged on held-out sets B and C.
   Validation losses rose with more data and epochs (0.68 to 0.70 for s7, 0.73 to 0.83 for s7b).
4. **Interpretation.** Training on the model's own drafts removes the distribution gap of earlier
   stages but not the result: the best run only ties base, and adding the 57 contexts whose
   picks the ranker flagged as unusable makes things worse, not better. The ranker's flags
   carried real information, and the model's own best drafts rarely separate the profiles more
   than the prompt already does (only 63-67% of Protect picks came from the Protect prompt, and
   45% of Close picks from the Close prompt). With a few hundred pairs, every objective tried
   here moves the model away from a profile-prompted baseline that is already near the ceiling
   this data can teach.

## Where the story ends

| Stage | What changed | Best validation direction score (base 0.675) |
|---|---|---|
| 0 | Learning rate on v1's pairs | movement only: 28% to 72% of clauses change |
| 1 | 8-clause menus, judge panel | labels: 1.7 reversal pairs per context, 84% reproducible |
| 2 | 48 contexts, rate and beta sweep | 0.469 (16 contexts; base 0.625 on those) |
| 3 | 100 contexts, regularised variants | 0.650; plain DPO 0.312 |
| 4 | On-axis pairs from existing grades | 0.662 |
| 5 | 61 purpose-written contrast pairs | 0.675 (gentle supervised); DPO 0.412 |
| 6 | 298 contrast pairs, gentle settings | 0.566; confirmatory test -0.133, 133 contexts -0.117 |
| 7 | The model's own judge-selected drafts | 0.675 (ties base) |

v1 failed because the clauses did not move and the labels held no profile signal. v2 fixed both:
clauses move, and the later label sets are on the Protect versus Close axis and verified by the
judge. The result is still negative, and more informatively so: across eight stages and about
forty training runs on a 4B model, no post-training recipe followed the client profile better
than giving the base model the profile in its prompt, and the recipe selected for the one-shot
test was worse (about -0.12 on 133 held-out contexts). Three things were learned on the way.
First, utility labels from a judge panel mostly rank clauses by overall quality, so they teach
"write a better clause" to both profiles. Second, imitating clauses written by much larger
models harms the small model's profile-following, more so with more data. Third, the model's
own drafts are safe to train on but contain little profile contrast to amplify. For a
data-constrained legal setting the practical reading is that the prompt is the stronger lever
at this scale, and that a held-out set of well over 100 contexts is needed to see effects of
the size at stake.

## Reviewer feedback incorporated on the last day

- "Make conditional DPO versus the profile-prompted base model a primary contrast." This is the
  contrast every v2 stage reports: the tuned, profile-conditioned model against the base model
  given the same Protect and Close prompts, paired by context. No pooled arm was trained in v2.
- "Add more held-out contexts." The 60-context test stays the one-shot confirmatory result. The
  73 accepted contexts that were never used are judged as held-out set B, and the 133-context
  combined estimate is reported as an extended analysis (per-context differences have a standard
  deviation near 0.5, so the interval half-width falls from about 0.13 at 60 contexts to about
  0.09 at 133). Newly generated contexts form a further set C if time allows.

## RedlineBench check with the sub-turn wrapper (descriptive)

Built at the owner's request (`src/redline_align/v2/redlinebench.py`). For each of the 327
substantive paragraphs (200 to 4,000 characters) of the three turn-1 contracts in the pinned
RedlineBench copy, the policy first answers EDIT or LEAVE (the "leave as is" step) and then
rewrites only the paragraphs it chose to edit, once with the Protect and once with the Close
prompt. The wrapper assembles a paragraph-level redline of the whole contract. GPT-6.1 Sol, Kimi
K3.1 Pro and GLM 5.3 each mark every attorney criterion PASS or FAIL for the 14 attorney
variants; a task's reward is the clamped weighted pass share. Rules: all-min (every judge must
pass a criterion), all-max (any judge), domain (min for legal correctness, commercial context
and counterparty acceptance; mean for negotiation quality and deal-closing), and the
benchmark's own strict majority.

This is not an official RedlineBench score: turn 1 only (14 of 140 tasks, three contracts),
paragraph-level changes instead of Word tracked changes, no comments, our judge panel instead of
the benchmark's, and a short commercial context instead of the full playbook. Three contracts
support no significance test.

Mean reward on the 12 tasks complete for every policy and profile (measured):

| Policy | Profile | all-min | all-max | domain | majority |
|---|---|---|---|---|---|
| base | Close | 0.064 | 0.248 | 0.081 | 0.164 |
| base | Protect | 0.081 | 0.213 | 0.094 | 0.127 |
| Stage 0, 5e-5 | Close | 0.086 | 0.214 | 0.097 | 0.132 |
| Stage 0, 5e-5 | Protect | 0.059 | 0.188 | 0.075 | 0.114 |
| Stage 2, 1e-4 / 0.03 | Close | 0.080 | 0.171 | 0.080 | 0.094 |
| Stage 2, 1e-4 / 0.03 | Protect | 0.063 | 0.196 | 0.068 | 0.142 |
| Stage 3 reference | Close | 0.076 | 0.186 | 0.086 | 0.116 |
| Stage 3 reference | Protect | 0.094 | 0.255 | 0.100 | 0.178 |
| Stage 3 clean | Close | 0.064 | 0.173 | 0.075 | 0.087 |
| Stage 3 clean | Protect | 0.031 | 0.151 | 0.035 | 0.070 |
| Stage 4 axis + supervised term | Close | 0.038 | 0.132 | 0.038 | 0.060 |
| Stage 4 axis + supervised term | Protect | 0.052 | 0.096 | 0.057 | 0.064 |
| Stage 6 DPO 2e-5 (confirmatory policy) | Close | 0.067 | 0.176 | 0.080 | 0.130 |
| Stage 6 DPO 2e-5 (confirmatory policy) | Protect | 0.086 | 0.246 | 0.100 | 0.163 |

The base model edits about 60% of paragraphs (82% and 73% in the two SaaS contracts, about 40%
in the professional-services contract) and leaves the rest as is. Judges pass 13.9% (GPT),
11.1% (Kimi) and 19.0% (GLM) of criteria overall. Two of 588 judge requests stayed incomplete
(GLM failed all eight attempts; a later retry hit the same cached failures). Judging cost $20.70
for seven policies.

Reading: every policy scores low, between 0.03 and 0.26 depending on the rule, because most
attorney criteria ask for specific changes to specific sections that a clause-by-clause editor
with a short context does not make. No trained policy is consistently above base (the
confirmatory Stage 6 policy is above base with the Protect prompt on every rule and below it
with the Close prompt on three of four); the ordering
of regimes is as expected (all-max highest, all-min lowest, domain close to all-min because
three of five categories use the minimum). Differences between policies at 12 tasks from three
contracts are within noise.

## Spend

Final figures, measured at about 10:15 PM PT on 6 December 2026 after all work had stopped.
OpenRouter: $101.71 (the account's usage total; item rows are from the per-stage budget ledgers,
except the validation judging row, which is the remainder against the account total). Modal:
$86.56 metered workspace usage ($56.53 billed after free credit); Modal does not report usage by
stage, so the split below is an estimate from run times. Total about $188 against a $250
ceiling.

| Item | OpenRouter (USD) |
|---|---|
| Context generation, audit and Stage 1 pilot grading | about 20.8 |
| Stage 2 labels (48 + 16 contexts) | about 10.6 |
| Stage 3 labels (52 + 24 more contexts) | about 9.0 |
| Validation direction judging, Stages 2 to 7 (remainder) | about 12.7 |
| Stage 5 contrast pairs (generation, grading, verification) | 5.01 |
| Stage 6 contrast pairs (generation, verification) | 3.74 |
| Stage 7 selection (including $0.62 on void samples) | 2.72 |
| Held-out set C generation (130 contexts, not judged) | 3.73 |
| Confirmatory test judging (Opus + audit) | 5.59 |
| Held-out set B judging | 6.71 |
| RedlineBench judging (seven policies, three judges) | 20.70 |
| Small live checks | 0.45 |
| **Total (measured)** | **101.71** |

| Modal GPU (L4), estimated split of the measured $86.56 | USD |
|---|---|
| Stage 0 (4 runs) and smoke tests | about 3 |
| Stage 2 (9 runs) | about 6 |
| Stage 3 (7 runs with long validation scoring) | about 13 |
| Stages 4 to 7 (about 25 short runs), validation, test and held-out generation | about 22 |
| RedlineBench generation (seven policies, 327 paragraphs, two profiles) | about 33 |
| Preempted and repeated work | about 10 |
