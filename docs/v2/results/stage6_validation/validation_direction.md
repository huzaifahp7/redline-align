# stage6_validation (paired vs base, 10,000-sample bootstrap)

policy | n | score | 95% CI | identical | splits(flip/tie) | vs base [95% paired CI]
base | 40 | 0.675 | [0.562, 0.787] | 3 | 2/3 | +0.000 [+0.000, +0.000]
s6_sft_lo | 40 | 0.450 | [0.362, 0.537] | 9 | 0/2 | -0.225 [-0.375, -0.075]
s6_dpo_lo | 38 | 0.566 | [0.408, 0.711] | 0 | 2/1 | -0.118 [-0.289, +0.053]
s6_sft_mid | 40 | 0.525 | [0.425, 0.625] | 7 | 1/2 | -0.150 [-0.312, +0.025]
