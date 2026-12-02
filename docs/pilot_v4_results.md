# Pilot v4 observations

Recorded 2026-12-01. This is development evidence, excluded from all study splits.
The exact observations are released under `data/release/pilot-v4`, with input and
artifact hashes. The pre-outcome plan is `docs/pilot_v4_plan.md`.

All 12 assistant-designed structured scenarios passed the automated semantic
audit. Of 48 candidate requests, 45 returned parsed revisions and three exhausted
transport retries. All 45 received both scoring passes. Those transport failures
remain missing; the original run status is incomplete.

First-pass validity was 29/45 (64.4%). Repeat validity agreed on 44/45 (97.8%).
These are rubric judgments, not professional validity. Among 24 distinct valid
candidate pairs, fifteen had identical grades, eight exhibited dominance, and
one had a feature trade-off. Nine pairs ranked strictly under both profiles;
one reversed, but its Close gap was only 0.025. No cross-profile reversal survived
the declared minimum margins under both profiles.

| Margin | Retained profile pairs | Contexts | Repeat direction agreement |
| --- | ---: | ---: | ---: |
| 0.05 | 11 | 5 | 9/11 (81.8%) |
| 0.10 | 6 | 2 | 5/6 (83.3%) |
| 0.20 | 1 | 1 | 1/1 |

The full calibration preview was not executed because the candidate grid was
incomplete. The observed available pairs also cannot meet the minimum evidence
requirement of thirty distinct pairs across eight contexts. The 1/1 repeat result
does not establish reliability. Scenario specification helped expose explicit
choices, but this comparison cannot establish a causal improvement: contexts were
redesigned using earlier failure modes, and v4 is not an independent naturalistic
sample. Most valid candidate differences still disappear under the ordinal rubric.

Provider-reported spend was USD 0.925206264. Conservative unsettled reservations
were USD 0.3634455, making accounted spend USD 1.288651764 of the USD 5 pilot cap.
There were 162 HTTP attempts. Reservations are not asserted to be actual charges.

The four-item blinded candidate packet at
`runs/pilot-v4/blinded_review/packet.md` was sampled before scoring. It is ready
for separate author review, despite the stricter full-grid readiness flag being
false. It covers all four issue families and preserves its private mapping.
It remains a diagnostic packet, not the main-study training-pair audit.

Reproduce paper table inputs and static figures without API calls:

```bash
uv run --locked python scripts/build_paper_assets.py
```

Older releases retain their original reports. New geometry and perturbation
diagnostics are recomputed from those original observations, with source hashes.
The full DPO experiment remains planned; these diagnostics do not replace it.
