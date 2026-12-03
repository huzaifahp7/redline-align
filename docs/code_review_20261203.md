# Code and result review: 2026-12-03

The reviewed critical paths and saved artifacts support an exploratory null result.
No result-changing implementation defect was found. The completed supplemental
primary comparison has 8 conditional wins, 101 ties and 11 pooled wins. Its score
is 0.4875, with a 95% transaction-bootstrap interval of [0.4458, 0.5292]. This does
not demonstrate an advantage for profile conditioning under this study setup.
It also does not establish equivalence or a general failure of conditional DPO.

The original strict analysis remains separate: 116 usable primary judgments and
four missing judgments. Completing those four used one prior valid retry and
three terminal JSON verdicts extracted from preserved first responses. This is
a post hoc sensitivity analysis. Calibration coverage failed before training, so
both analyses retain exploratory status.

## What helps explain the result

The final training freeze contains 67 preferences across 38 contexts: 24 Protect
and 43 Close. No unordered clause pair occurs under both profiles, so there are
zero retained examples teaching opposite winners for the same pair. Earlier
pre-margin diagnostics found 43 such reversals among 183 pairs with strict
preferences under both profiles. Margin filtering and subsequent exclusions
removed that direct contrastive signal. These counts describe rubric-derived
preferences. They do not establish human utility differences.

The six jobs each completed 18 optimizer steps. Their adapters contain finite,
nonzero updates, and training losses decreased. The saved generation path loads
the corresponding adapters and supplies the same target priorities to every arm.
These checks support an executed training comparison. They do not show that its
training budget was sufficient for useful generalization.

| Comparison | Identical clauses / 120 | Identical clause and rationale / 120 |
| --- | ---: | ---: |
| Conditional vs. pooled | 91 | 14 |
| Conditional vs. shuffled | 89 | 15 |
| Conditional vs. base | 96 | 16 |
| Pooled vs. base | 98 | 18 |

Most conditional-versus-pooled comparisons therefore offer the evaluator exactly
the same operative text. Among those 91 comparisons, four nevertheless receive
a strict preference, while their rationales differ. The evaluator sees both the
clause and rationale. This is a measurement sensitivity to disclose and examine
in the human review. The saved verdicts remain unchanged.

Of the 101 primary ties, 34 have both clauses judged invalid and 67 have both
judged valid. Ties therefore combine equivalent preferences with shared constraint
failures. Conditional clauses were judged invalid in 39/120 pairwise judgments,
and pooled clauses in 37/120. These are paired assessments, not independent
unique-output error rates.

The shuffled control preserves the profile counts by random permutation. It
retains the original profile on 37/67 examples for seed 17 and 27/67 for seed 29.
This follows the specified control, but limits how sharply it separates correct
from incorrect conditioning.

Limited training signal, the small update budget, and greedy decoding are possible
contributors. This experiment does not isolate their causal effects. Increasing
training or changing the margin after observing these outcomes would constitute
a new exploratory experiment.

## Verification performed

- Reviewed pair construction, objective exclusions, split isolation, matched arm
  exports, tokenization, DPO/reference handling, adapter saving and loading,
  generation, judge ordering, recovery parsing, budget reservations and
  transaction-level analysis. The core training, runtime, dataset and tokenization
  modules are byte-identical to the dispatched training snapshot.
- Verified all six adapter artifacts against bundle and result hashes. All 252
  LoRA B tensors in each adapter are finite and nonzero.
- Reconstructed the 847 usable original A/B mappings directly from their saved
  verdicts and display orders. All matched the canonical records.
- Independently recomputed the completed primary counts, transaction means and
  bootstrap interval. They matched the saved report.
- Ran the ordinary suite: 156 passed, two training-dependent skips. Then ran both
  skipped tests in the pinned training environment: both passed. They exercise
  loss/log-probability/gradient equivalence, reference isolation and reload checks
  with small CPU models. The historical L4 workload smoke remains the GPU evidence.
- Ruff lint and formatting passed. Quickstart and plan generation passed from a
  fresh copy of tracked source using the existing locked environment. A fresh
  dependency install and complete public artifact replay remain release work.

The only presentation fix expands win-score display to four decimals, preserving
0.4875 in the Markdown and LaTeX tables. Numerical reports, original responses,
training artifacts and the rendered figure are unchanged. No model calls or GPU
jobs were made during this review. This review covers the critical study paths,
and does not certify every possible input or provider behavior.

## Reproduce the descriptive checks

```bash
uv run --locked python scripts/audit_policy_signal.py \
  --bundle runs/frozen-training-20261203 \
  --collection runs/study-v4-recovery \
  --design runs/study-v4-recovery/evaluation-design/plan.private.json \
  --generations runs/policy-outputs-20261203 \
  --destination runs/code-review-20261203/policy_signal_review.json
```

The aggregate [signal receipt](collection/policy_signal_review.json) records the
script and input hashes. The [verification receipt](collection/code_review_20261203.json)
records the other checks. Original historical analysis receipts are preserved.

## Remaining draft work, in priority order

1. Collect both authors' independent H01-H30 output reviews and preserve exposure
   disclosures and disagreements. The earlier T01-T50 training-pair audit is done.
2. Update the manuscript around the completed six-run exploratory study. Include
   the strict analysis, supplemental primary result, shared-invalid ties, label
   attrition and limited external check. Keep the 13 remaining judgment/audit gaps
   visible. Additional paid attempts are unnecessary for an honest draft.
3. Align the abstract, methods, tables and limitations. Remove stale pending-run
   claims and distinguish completed work from unexecuted proposed ablations.
4. Verify references and course connections, then compile within the required
   eight-page limit excluding references.
5. Supply the course code ZIP and GitHub link with frozen redistributable inputs,
   outputs, dependency pins, compute requirements, licenses and exact commands.
   Verify the full artifact replay from a clean environment before submission.

The automated experiment is complete. The human audit, manuscript synthesis and
submission package are the remaining deliverables.
