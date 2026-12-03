# Adapted external clause check

This small check uses three first-turn input states from the
[official RedlineBench dataset](https://huggingface.co/datasets/crosbylegal/RedlineBench),
revision `eee1b6790982ed1279e86bec7616b662a61993e6`, licensed CC-BY-4.0.
The source files remain separate from study training, validation and test inputs.

Selection uses clause applicability: one clean input state per underlying scenario,
with a self-contained clause and at least one localized attorney criterion.
The selected clauses address confidentiality injunctions, invoice terms and liability.
All attorney variants are preserved. Ten of 199 criteria apply to these selected
clauses; the remaining criteria are marked unassessable. This is a purposive sample
of three input groups and three underlying scenarios.

The adaptation supplies the selected clause and the short commercial context.
Full playbooks, other provisions, tracked changes and reference redlines are omitted.
The study Protect and Close instructions are added to each input. Original commercial
priorities remain visible and may limit the distinction between those instructions.
This is a clause-level diagnostic with no full benchmark score.

Both conditional and pooled adapters use seeds 17 and 29, giving 24 outputs.
The unchanged generation settings use BF16, greedy decoding, a 3,072-token total
budget and 768 output tokens. The longest prompt uses 1,473 tokens. The four L4
calls have 15-minute execution limits and no automatic retries. USD 5 covers GPU
calls and setup. USD 3 covers local judging, within the USD 200 project ceiling.

The inference upload contains the approved frozen source/bundle plus a versioned
generation extension and 24 external prompt records. Attorney rubrics, reference
redlines, credentials, human reviews and private review mappings stay outside it.
The original 420-output generation source remains preserved in its executed snapshot.

Local records:

- `runs/redlinebench-source-20261203`: downloaded sources, hashes and applicability map.
- `runs/external-check-20261203`: fixed prompts, adaptation plan and tokenizer checks.
- `archive/development.zip`: original pre-execution and judging receipts.

```bash
.venv-modal/bin/modal run --profile redline-align --detach scripts/modal_external.py
```

The source preparation command is `scripts/prepare_external_check.py`. It verifies
every downloaded source hash and refuses to overwrite an existing freeze. The
external generation grid has a distinct kind and cannot replace the main study grid.

## Completed results

All four jobs completed, with 24 parsed outputs and verified artifact hashes.
All 24 judge requests returned usable responses, costing USD 0.610836 as reported
by OpenRouter. Actual GPU billing remains unreconciled.

| Judge | Conditional wins | Pooled wins | Ties |
| --- | ---: | ---: | ---: |
| Primary | 6 | 4 | 2 |
| Audit | 5 | 5 | 2 |

The judges agree on nine of twelve matched comparisons. One comparison has
opposite strict preferences, and two have a tie versus a strict preference.
These are descriptive results across three source scenarios, two profiles and
two seeds. They provide mixed evidence and do not establish a general advantage.
All ten attorney criteria remain separate in the detailed report.

Recompute the report without API calls:

```bash
.venv/bin/python scripts/judge_external.py \
  --source runs/external-check-20261203 \
  --generations runs/external-check-20261203/outputs \
  --output runs/external-check-20261203/judging --report-only
```

The executed judging source is preserved in that judging directory and Git commit
`55cbf8b`. The later offline report adds cross-judge agreement without changing
any individual verdict. Current numerical results are in `data/study/results.json`; the original receipt remains in the development archive.
