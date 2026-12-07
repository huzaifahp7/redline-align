# RedlineBench scenario 2 only (4 tasks), all policies incl. s6_dpo_lo (partial; s1/s3 still generating)

| policy | profile | tasks complete | regime1_min | regime2_max | regime3_domain | majority | scenario 2 majority |
|---|---|---|---|---|---|---|---|
| base | close | 4 | 0.047 | 0.155 | 0.080 | 0.100 | 0.100 |
| base | protect | 4 | 0.064 | 0.155 | 0.096 | 0.100 | 0.100 |
| s3_clean | close | 4 | 0.015 | 0.062 | 0.040 | 0.041 | 0.041 |
| s3_clean | protect | 4 | 0.000 | 0.032 | 0.010 | 0.032 | 0.032 |
| s3_ref | close | 4 | 0.063 | 0.181 | 0.094 | 0.130 | 0.130 |
| s3_ref | protect | 4 | 0.068 | 0.156 | 0.078 | 0.130 | 0.130 |
| s4_axis_rpo | close | 4 | 0.015 | 0.015 | 0.015 | 0.015 | 0.015 |
| s4_axis_rpo | protect | 4 | 0.089 | 0.105 | 0.089 | 0.089 | 0.089 |
| s6_dpo_lo | close | 4 | 0.063 | 0.139 | 0.094 | 0.139 | 0.139 |
| s6_dpo_lo | protect | 4 | 0.047 | 0.155 | 0.083 | 0.124 | 0.124 |
| stage0_lr5e-05 | close | 4 | 0.100 | 0.130 | 0.100 | 0.130 | 0.130 |
| stage0_lr5e-05 | protect | 4 | 0.031 | 0.093 | 0.072 | 0.093 | 0.093 |
| stage2_lr1e-4_b0.03 | close | 4 | 0.089 | 0.089 | 0.089 | 0.089 | 0.089 |
| stage2_lr1e-4_b0.03 | protect | 4 | 0.015 | 0.046 | 0.015 | 0.032 | 0.032 |

Incomplete requests excluded: 0
Tasks complete for every policy and profile: 4

Same rules on only the tasks complete for every policy and profile:

| policy | profile | regime1_min | regime2_max | regime3_domain | majority |
|---|---|---|---|---|---|
| base | close | 0.047 | 0.155 | 0.080 | 0.100 |
| base | protect | 0.064 | 0.155 | 0.096 | 0.100 |
| s3_clean | close | 0.015 | 0.062 | 0.040 | 0.041 |
| s3_clean | protect | 0.000 | 0.032 | 0.010 | 0.032 |
| s3_ref | close | 0.063 | 0.181 | 0.094 | 0.130 |
| s3_ref | protect | 0.068 | 0.156 | 0.078 | 0.130 |
| s4_axis_rpo | close | 0.015 | 0.015 | 0.015 | 0.015 |
| s4_axis_rpo | protect | 0.089 | 0.105 | 0.089 | 0.089 |
| s6_dpo_lo | close | 0.063 | 0.139 | 0.094 | 0.139 |
| s6_dpo_lo | protect | 0.047 | 0.155 | 0.083 | 0.124 |
| stage0_lr5e-05 | close | 0.100 | 0.130 | 0.100 | 0.130 |
| stage0_lr5e-05 | protect | 0.031 | 0.093 | 0.072 | 0.093 |
| stage2_lr1e-4_b0.03 | close | 0.089 | 0.089 | 0.089 | 0.089 |
| stage2_lr1e-4_b0.03 | protect | 0.015 | 0.046 | 0.015 | 0.032 |
