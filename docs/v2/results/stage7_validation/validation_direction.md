# Stage 7 validation direction (s7: GPT-6.1 Sol ranking with unusable flags enforced, 31 contexts, 2 epochs; s7b: same ranking with flags ignored, 88 contexts, 3 epochs)

policy | n | score | 95% CI | identical | splits(flip/tie) | vs base [95% paired CI]
base | 40 | 0.675 | [0.562, 0.787] | 3 | 2/3 | +0.000 [+0.000, +0.000]
s7_sft_lo | 40 | 0.575 | [0.475, 0.675] | 7 | 1/4 | -0.100 [-0.225, +0.013]
s7_dpo_lo | 40 | 0.637 | [0.525, 0.750] | 3 | 2/4 | -0.037 [-0.125, +0.037]
s7_rpo_lo | 40 | 0.675 | [0.562, 0.787] | 4 | 2/2 | +0.000 [-0.037, +0.037]
s7b_dpo_lo | 40 | 0.550 | [0.425, 0.675] | 0 | 1/2 | -0.125 [-0.275, +0.013]
s7_sft_mid | 40 | 0.637 | [0.525, 0.750] | 5 | 1/2 | -0.037 [-0.163, +0.087]
s7b_sft_mid | 40 | 0.613 | [0.500, 0.725] | 10 | 0/0 | -0.062 [-0.225, +0.087]
s7b_dpo_mid | 40 | 0.613 | [0.475, 0.750] | 0 | 2/1 | -0.062 [-0.237, +0.113]

Gate for set B/C (Opus) judging: validation score > base 0.675. No Stage 7 run qualified, so set B and C were not judged for Stage 7.
