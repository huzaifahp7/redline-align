# RedlineBench turn 1, seven policies incl. s6_dpo_lo (all three scenarios, 12 common tasks)

| policy | profile | tasks complete | regime1_min | regime2_max | regime3_domain | majority | scenario 1 majority | scenario 2 majority | scenario 3 majority |
|---|---|---|---|---|---|---|---|---|---|
| base | close | 13 | 0.081 | 0.251 | 0.097 | 0.173 | 0.252 | 0.100 | 0.170 |
| base | protect | 14 | 0.104 | 0.252 | 0.117 | 0.151 | 0.221 | 0.100 | 0.123 |
| s3_clean | close | 14 | 0.077 | 0.221 | 0.087 | 0.118 | 0.251 | 0.041 | 0.045 |
| s3_clean | protect | 14 | 0.056 | 0.196 | 0.061 | 0.116 | 0.258 | 0.032 | 0.042 |
| s3_ref | close | 14 | 0.097 | 0.224 | 0.106 | 0.145 | 0.228 | 0.130 | 0.075 |
| s3_ref | protect | 14 | 0.111 | 0.281 | 0.117 | 0.195 | 0.238 | 0.130 | 0.203 |
| s4_axis_rpo | close | 14 | 0.054 | 0.152 | 0.057 | 0.077 | 0.128 | 0.015 | 0.075 |
| s4_axis_rpo | protect | 14 | 0.057 | 0.113 | 0.064 | 0.078 | 0.123 | 0.089 | 0.023 |
| s6_dpo_lo | close | 14 | 0.093 | 0.199 | 0.104 | 0.156 | 0.223 | 0.139 | 0.101 |
| s6_dpo_lo | protect | 14 | 0.112 | 0.263 | 0.124 | 0.186 | 0.231 | 0.124 | 0.191 |
| stage0_lr5e-05 | close | 14 | 0.108 | 0.244 | 0.119 | 0.162 | 0.301 | 0.130 | 0.049 |
| stage0_lr5e-05 | protect | 14 | 0.088 | 0.230 | 0.104 | 0.151 | 0.230 | 0.093 | 0.117 |
| stage2_lr1e-4_b0.03 | close | 13 | 0.086 | 0.184 | 0.086 | 0.104 | 0.207 | 0.089 | 0.033 |
| stage2_lr1e-4_b0.03 | protect | 14 | 0.081 | 0.227 | 0.087 | 0.153 | 0.203 | 0.032 | 0.200 |

Incomplete requests excluded: 2
Tasks complete for every policy and profile: 12

Same rules on only the tasks complete for every policy and profile:

| policy | profile | regime1_min | regime2_max | regime3_domain | majority |
|---|---|---|---|---|---|
| base | close | 0.064 | 0.248 | 0.081 | 0.164 |
| base | protect | 0.081 | 0.213 | 0.094 | 0.127 |
| s3_clean | close | 0.064 | 0.173 | 0.075 | 0.087 |
| s3_clean | protect | 0.031 | 0.151 | 0.035 | 0.070 |
| s3_ref | close | 0.076 | 0.186 | 0.086 | 0.116 |
| s3_ref | protect | 0.094 | 0.255 | 0.100 | 0.178 |
| s4_axis_rpo | close | 0.038 | 0.132 | 0.038 | 0.060 |
| s4_axis_rpo | protect | 0.052 | 0.096 | 0.057 | 0.064 |
| s6_dpo_lo | close | 0.067 | 0.176 | 0.080 | 0.130 |
| s6_dpo_lo | protect | 0.086 | 0.246 | 0.100 | 0.163 |
| stage0_lr5e-05 | close | 0.086 | 0.214 | 0.097 | 0.132 |
| stage0_lr5e-05 | protect | 0.059 | 0.188 | 0.075 | 0.114 |
| stage2_lr1e-4_b0.03 | close | 0.080 | 0.171 | 0.080 | 0.094 |
| stage2_lr1e-4_b0.03 | protect | 0.063 | 0.196 | 0.068 | 0.142 |
