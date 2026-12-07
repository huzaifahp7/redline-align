# V2 experiments

These experiments test whether stronger training, alternative preference labels
and clause-only responses improve profile following. They use the same Qwen3-4B
base checkpoint as the main study and a separate evaluation measure.

The direction score measures whether a policy's Protect clause is more protective
than its Close clause. It does not measure overall legal validity or the win score
reported in the main study.

- [Results](STAGES.md): validation comparisons, held-out evaluation and external check.
- [Methods](DESIGN.md): data, labels, training and scoring.
- [GPU execution](MODAL.md): configuration and Modal commands.
- [Learning-rate check](STAGE0.md): reproduction on the existing 229 pairs.

## Local checks

```bash
uv sync --locked
uv run --locked pytest tests/v2
uv run --locked python -m redline_align.v2 --help
```

`make check` covers both implementations. Training-library tests use the pinned
training environment described in the main [reproduction guide](../reproduction.md).

## Run an experiment

The CLI reads `configs/v2/study.yaml` and `configs/v2/collection.yaml`:

```bash
uv run --locked python -m redline_align.v2 <step> --root . --output runs/v2
```

Collection and judging require `--paid` and an OpenRouter key. Each step's `--help`
lists its inputs. Training bundles and saved judgments belong under `runs/`.
Stage-specific scripts in `scripts/v2_*.py` reproduce the documented variants.

Summary tables and loss curves are included under `results/` and `figures/`.
Recomputing v2 scores requires the original run folders, including generations
and judgments. The main `make reproduce` command replays the separately packaged
67-pair, 229-pair and 100-context evaluations.

Alex conducted the v2 experiments with Claude assistance. The implementation and
saved numerical reports are preserved. The [results](STAGES.md#scoring-scope)
describe the outstanding scoring checks.
