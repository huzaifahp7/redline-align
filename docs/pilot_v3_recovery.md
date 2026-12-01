# Pilot v3 credit-rejection recovery

Authorized 2026-12-01 after Huzaifa reported replenishing OpenRouter credits and
requested continuation. The read-only key check confirmed sufficient remaining
allowance. This is an operational recovery, not a change to the study or prompts.

OpenRouter documents HTTP 402 as an account/key credit failure and distinguishes
credit limits from temporary in-flight spending limits in its
[limits reference](https://github.com/OpenRouterTeam/docs/blob/main/api_reference/limits.mdx).
The previous run produced 12 successful scenarios and 12 raw HTTP 402 responses;
no audit response content was generated. Account-specific error links are kept
only in ignored raw logs and must not be copied into published documentation.

## Recovery rules

The standalone `scripts/recover_pilot_402.py` script runs outside the frozen
inference source tree. It verifies every original manifest input against current
files, validates each cached request hash, and requires exclusively raw HTTP 402
attempts for an eligible task. Completed responses, active locks, exhausted
attempts, schema failures, and other HTTP outcomes cannot be requeued by it.

Applying recovery acquires the same run lock as the pilot. It first archives the
full task state, existing report, a SQLite budget backup, the recovery script,
and a recovery manifest with file hashes and an explicit reason. It then removes
only eligible failures from the active task map, which represents pending work
in the unchanged runner. The original failed records remain in the archive;
the original request payloads and attempt files remain in place. The next call
uses the same request ID and appends attempt 2 rather than replacing attempt 1.

The original $3.90 monetary allowance, 180-attempt limit, and three-attempt maximum
per request remain enforced. Unknown-cost reservations from rejected calls are
retained conservatively, not declared spent or refunded. At recovery planning,
24 HTTP attempts were recorded, leaving 156. If every scenario passes, this
exactly covers the remaining 12 audits, 48 candidates, and 96 assessments with no
extra transport attempts; a cap-induced shortfall must be reported explicitly.

The script itself makes zero model calls. Applying it again after a successful
transition is a no-op when no eligible failures remain. It cannot retry a content
judgment because it is unfavorable. The ordinary pilot command retains its
unchanged-input guard and can run normally after recovery.

## Commands

```bash
# Read-only eligibility and budget plan.
uv run --locked python scripts/recover_pilot_402.py --run runs/pilot-v3

# Explicit transition with immutable archival evidence.
uv run --locked python scripts/recover_pilot_402.py --run runs/pilot-v3 \
  --apply --reason 'User confirmed credit top-up and authorized continuation'

# Retry only the audits first, then inspect their findings.
uv run --locked redline-align pilot --stop-after scenario_audits

# Continue accepted contexts using the original settings.
uv run --locked redline-align pilot
```

Completed scenarios must remain byte-identical. After accepted contexts are
scored, verify archived attempt preservation, cumulative accounting, and an
unchanged-input replay with network calls blocked. Continue to report v2/v3
comparisons descriptively: v3 has different fresh scenarios as well as revised
prompts. Human annotations on the fresh blinded packet remain separate work.
