# RedlineBench clause evaluation

We evaluated the saved conditional and pooled adapters on 15 clause cases from
three negotiations in the [public RedlineBench dataset](https://huggingface.co/datasets/crosbylegal/RedlineBench).
The source is licensed CC BY 4.0 and pinned to revision
`eee1b6790982ed1279e86bec7616b662a61993e6`. These inputs were excluded from training.

## Method

The initial check selected three self-contained clauses covering confidentiality
injunctions, invoice terms and liability. An extension added four clauses per
negotiation, covering confidentiality, data disposal, payment, termination,
indemnities and liability caps. The extension was selected after the initial
results. Its prompts and criterion mapping were fixed before generation.

Each input contains the selected clause, a short commercial context and either
the Protect or Close profile. The adaptation omits full playbooks, other contract
provisions, tracked changes and reference redlines. Ten attorney criteria apply
to the initial clauses and 23 to the extension. Criteria are assessed separately,
with those outside each clause's scope marked unassessable.

Both policy arms use seeds 17 and 29, BF16 computation, greedy decoding, a 3,072-token
total budget and up to 768 output tokens. The initial check contains 24 outputs
and the extension 96, giving 12 and 48 matched comparisons per judge. The primary
judge is Claude Opus 5.5 and Gemini 4 Argon provides the audit.

## Results

| Clause set | Judge | Conditional wins | Ties | Pooled wins |
| --- | --- | ---: | ---: | ---: |
| Initial 3 | Primary | 6 | 2 | 4 |
| Initial 3 | Audit | 5 | 2 | 5 |
| Additional 12 | Primary | 18 | 13 | 17 |
| Additional 12 | Audit | 21 | 15 | 12 |

For the extension, counting ties as half a win gives conditional scores of 51.04%
under the primary judge and 59.38% under the audit judge. Judges agree on 9/12
initial comparisons and 38/48 extension comparisons. The extension includes eight
opposite strict preferences and two tie-versus-strict disagreements. Conditional
and pooled clause text is identical after trimming outer whitespace in 10/48
extension comparisons.

The primary extension result is nearly even, while the audit favors conditioning
more. These exploratory findings remain sensitive to the evaluator. Cases share
three underlying negotiations and use shortened contexts, so the results are
descriptive and do not constitute a full RedlineBench score.

## Reproduction

Run the saved analyses and export their tables and figures without model calls:

```bash
make reproduce
make analyze
```

The initial results are in [results.json](../data/study/results.json), and the
extension is reported separately in [external_expansion.json](../data/study/external_expansion.json).
The [reproduction guide](reproduction.md) covers setup and the evidence archive.
Extracted sources, outputs and judgments are under `runs/redlinebench-source-20261203`,
`runs/external-check-20261203` and `runs/external-expansion-20261203`.

To prepare and generate a fresh extension using the saved adapters in Modal:

```bash
uv run --locked python scripts/prepare_external_check.py \
  --source runs/redlinebench-source-20261203 \
  --selection configs/redlinebench_expansion.yaml \
  --destination runs/new-external-expansion
REDLINE_EXTERNAL_DIR=runs/new-external-expansion \
  .venv-modal/bin/modal run --profile redline-align --detach scripts/modal_external.py
```

`scripts/judge_external.py` evaluates the generated outputs against the selected
attorney criteria. See its `--help` options and the [reproduction guide](reproduction.md#modal-execution)
for execution setup.
