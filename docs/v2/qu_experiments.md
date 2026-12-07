# Experiments run by Alex Qu's machine session (v2, 2026-12-05 to 12-06)

Coordination note for anyone working on the repo in parallel. Everything below runs from branch
`v2-plan` on the Modal workspace **azq-64607** only (never cs312), with OpenRouter judges through the
request store. Results land in `docs/v2/results/<name>/` and figures in `docs/v2/figures/` as they
finish; the stage narrative is `docs/v2/STAGES.md`.

## Measure

Validation direction score (E1): for each context the policy writes a Protect draft and a Close
draft; gpt-6.1-sol (validation) or Claude Opus 5.5 (test) judges which is more protective in both
display orders; 1 if Protect wins both, 0.5 for split/tie/identical, 0 otherwise. Every comparison
is a trained conditional policy against the **profile-prompted base model** (Qwen3-4B-Instruct-2507),
paired per context, 10,000-sample bootstrap.

## Stages (scripts)

| Stage | What | Script | Result |
|---|---|---|---|
| 0 | LR sweep on v1 pairs | `scripts/v2_stage0.py` | movement grows with LR, no generalisation |
| 2 | 9 runs LR x beta on 48-context slice | pipeline CLI | below base on direction |
| 3 | data-efficiency variants, 100 contexts | `scripts/v2_stage3.py` | plain DPO strongly below base |
| 4 | axis pairs from dimension grades | `scripts/v2_stage4.py` | close to base, none above |
| 5 | purpose-written contrast pairs | `scripts/v2_stage5.py` | DPO below base; SFT lr 2e-5 = base |
| 6 | 4x more contrast pairs (set C) | `scripts/v2_stage6.py` | best (s6_dpo_lo) below base |
| 7 | self-selected base-model drafts (s7: 31 contexts; s7b: flags ignored, 88) | `scripts/v2_stage7.py` | best s7_rpo_lo = base 0.675; s7b 0.550-0.613; none above base |

## Held-out evaluation

- Confirmatory test (60 test contexts, one shot, base vs rule-selected s6_dpo_lo): s6_dpo_lo 0.492
  vs base 0.625, paired -0.133 [-0.292, +0.017], one-sided p = 0.958. `scripts/v2_confirm.py`,
  `docs/v2/results/confirmatory_test/`.
- Held-out set B (73 spare accepted contexts, Opus): base 0.623 vs s6_dpo_lo 0.521, paired -0.103
  [-0.219, +0.021]. Test + B combined (133): -0.117 [-0.211, -0.019]. `docs/v2/results/heldout_b/`.
- Set C (130 new synthetic contexts, `scripts/v2_setC.py`): collected, base drafts generated; unjudged
  because no Stage 7 run passed the validation gate (> base 0.675).

## Other

- RedlineBench turn-1 evaluation under the three regimes (7 policies incl. s6_dpo_lo: `redlinebench_scores_with_s6.md`): `scripts/v2_redlinebench_modal.py`
  (generation), `scripts/v2_redlinebench_judge.py` (three training judges),
  `src/redline_align/v2/redlinebench.py` (assemble/score). Base table in
  `docs/v2/results/redlinebench/`; s6_dpo_lo partial tables (scenarios 2, 2+3) alongside.
- Loss curves: `scripts/v2_plot_losses.py`.
- Audits: `scripts/v2_audit_direction.py` (label direction), `scripts/v2_audit_trainer_view.py`
  (trainer input = generation input; clean).

Please avoid editing the scripts above while their runs are in flight; Modal snapshots check the
launcher's hash.
