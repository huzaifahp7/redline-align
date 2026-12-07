# Learning-rate check

This check trains clause-only conditional policies on the existing 229 pairs and
measures their outputs on 30 validation contexts. It compares changes from the
base model and differences between Protect and Close clauses. Textual change is
a diagnostic, not a quality score.

The main study's conditional/base clause overlap is 94/120. Its 88/120 overlap
compares conditional and pooled policies. V2 uses different prompts and a
clause-only response format, so the two measurements are not directly comparable.

## Reproduction

Use the pinned training environment and a local copy of the base tokenizer:

```bash
.venv-training/bin/python scripts/v2_stage0.py prepare \
  --root . --output runs/v2-stage0 --tokenizer /path/to/tokenizer
```

The command rebuilds the 229 training and 19 validation pairs, checks sequence
lengths, and exports one bundle per configured learning rate. Output directories
must be empty. Use the [Modal launcher](MODAL.md) to train, generate validation
clauses and fetch results, then compute the diagnostics:

```bash
uv run --locked python scripts/v2_stage0.py measure --output runs/v2-stage0
```

The report records changes from base, profile differences, training loss and
validation loss. The current learning-rate grid is in `configs/v2/study.yaml`;
[run summaries](figures/run_summary.csv) record the executed runs.
