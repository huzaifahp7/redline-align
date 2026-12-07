# RedlineBench scenarios 2 and 3 (9 tasks), all policies incl. s6_dpo_lo (partial; s1 still generating)

| policy | profile | tasks complete | regime1_min | regime2_max | regime3_domain | majority | scenario 2 majority | scenario 3 majority |
|---|---|---|---|---|---|---|---|---|
| base | close | 9 | 0.047 | 0.228 | 0.065 | 0.139 | 0.100 | 0.170 |
| base | protect | 9 | 0.070 | 0.208 | 0.087 | 0.112 | 0.100 | 0.123 |
| s3_clean | close | 9 | 0.020 | 0.115 | 0.030 | 0.043 | 0.041 | 0.045 |
| s3_clean | protect | 9 | 0.006 | 0.109 | 0.011 | 0.037 | 0.032 | 0.042 |
| s3_ref | close | 9 | 0.047 | 0.193 | 0.060 | 0.099 | 0.130 | 0.075 |
| s3_ref | protect | 9 | 0.069 | 0.257 | 0.077 | 0.170 | 0.130 | 0.203 |
| s4_axis_rpo | close | 9 | 0.019 | 0.113 | 0.019 | 0.048 | 0.015 | 0.075 |
| s4_axis_rpo | protect | 9 | 0.052 | 0.065 | 0.052 | 0.052 | 0.089 | 0.023 |
| s6_dpo_lo | close | 9 | 0.052 | 0.157 | 0.069 | 0.118 | 0.139 | 0.101 |
| s6_dpo_lo | protect | 9 | 0.076 | 0.249 | 0.096 | 0.161 | 0.124 | 0.191 |
| stage0_lr5e-05 | close | 9 | 0.064 | 0.169 | 0.065 | 0.085 | 0.130 | 0.049 |
| stage0_lr5e-05 | protect | 9 | 0.033 | 0.176 | 0.055 | 0.106 | 0.093 | 0.117 |
| stage2_lr1e-4_b0.03 | close | 9 | 0.046 | 0.138 | 0.046 | 0.058 | 0.089 | 0.033 |
| stage2_lr1e-4_b0.03 | protect | 9 | 0.042 | 0.168 | 0.046 | 0.125 | 0.032 | 0.200 |

Incomplete requests excluded: 0
Tasks complete for every policy and profile: 9

Same rules on only the tasks complete for every policy and profile:

| policy | profile | regime1_min | regime2_max | regime3_domain | majority |
|---|---|---|---|---|---|
| base | close | 0.047 | 0.228 | 0.065 | 0.139 |
| base | protect | 0.070 | 0.208 | 0.087 | 0.112 |
| s3_clean | close | 0.020 | 0.115 | 0.030 | 0.043 |
| s3_clean | protect | 0.006 | 0.109 | 0.011 | 0.037 |
| s3_ref | close | 0.047 | 0.193 | 0.060 | 0.099 |
| s3_ref | protect | 0.069 | 0.257 | 0.077 | 0.170 |
| s4_axis_rpo | close | 0.019 | 0.113 | 0.019 | 0.048 |
| s4_axis_rpo | protect | 0.052 | 0.065 | 0.052 | 0.052 |
| s6_dpo_lo | close | 0.052 | 0.157 | 0.069 | 0.118 |
| s6_dpo_lo | protect | 0.076 | 0.249 | 0.096 | 0.161 |
| stage0_lr5e-05 | close | 0.064 | 0.169 | 0.065 | 0.085 |
| stage0_lr5e-05 | protect | 0.033 | 0.176 | 0.055 | 0.106 |
| stage2_lr1e-4_b0.03 | close | 0.046 | 0.138 | 0.046 | 0.058 |
| stage2_lr1e-4_b0.03 | protect | 0.042 | 0.168 | 0.046 | 0.125 |
