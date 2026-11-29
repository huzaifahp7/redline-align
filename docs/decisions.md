# Experimental decisions

These changes tighten the supplied draft. The protocol remains prospective and
unfrozen pending pilot and data checks.

| Decision | Reason | Consequence |
| --- | --- | --- |
| Retain profile-omitted pooling as primary baseline | Preserve the original question and matched response pairs | Acknowledge different profile exposure during training |
| Require two shuffled-profile runs | Test whether correct profile-label matching matters | Six required training runs; optional sweeps excluded from default registry |
| Judge fixed dimensions without profiles; apply weights in Python | Isolate declared trade-off weights from changes in judge framing | One assessment per candidate per scoring pass |
| Preserve contradictory pooled labels | They are the heterogeneous supervision under study | No majority-vote cleanup or directional deduplication |
| Fix main hyperparameters and final checkpoint | Resolve tuning versus matched-budget conflict | Validation supports calibration and diagnostics |
| Require minimum calibration evidence | Avoid declaring reliability from a tiny selected set | Thirty distinct pairs across eight contexts, else exploratory fallback |
| Bootstrap whole transactions | Profiles, seeds, and repeated judges are dependent | Thirty independent primary bootstrap units |
| Distinguish invalid outputs from missing requests | Prevent failures becoming favorable ties or selective exclusions | Incomplete primary grids yield outcome bounds |
| Reuse base outputs | Avoid unnecessary generation differences | Sixty unique base outputs |
| Audit transactions with both judges and orders | Measure order effects and evaluator sensitivity | Eight audit transactions; 384 additional audit calls |
| Keep protocol status draft | Setup does not establish preregistration or GPU feasibility | Freeze requires actual manifests and observation history |

## Amendments

| Version | Date | Change | Available outcome information |
| --- | --- | --- | --- |
| 0.2 draft | 2026-11-25 | Repository foundation and tightened protocol | Designed offline fixtures only here; prior work elsewhere unconfirmed |

No study labeling, model training, or substantive test evaluation was performed
as part of this setup. Record any work outside this repository before freeze.
