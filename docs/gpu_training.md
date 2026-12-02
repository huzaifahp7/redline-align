# L4 execution and full DPO study

The full experiment remains three DPO arms × seeds 17 and 29, plus the unchanged
base policy. Colab Pro L4 access was confirmed by the user. The USD 100 remaining
budget includes GPU usage; its allocation is in `configs/execution_budget.yaml`.

## Run now: GPU engineering check

Open `notebooks/RedlineAlign_L4_smoke.ipynb` in Colab, select L4, and run its three
code cells. Upload `dist/redline-align-colab-source.zip` when prompted. The notebook
checks the ZIP hash, installs an isolated Python 3.12.10 environment, and downloads
the exact Qwen checkpoint. No API key is needed. It downloads `smoke_report.json`
on success or a log on failure. Return that file before changing settings.

If the first cell cannot find `nvidia-smi`, confirm the currently connected Colab
runtime is the hosted L4 runtime, then reconnect and rerun the first cell. The
notebook also checks standard executable locations in case only PATH is missing.
Installing NVIDIA utilities does not attach a GPU. This check occurs before
source upload, dependency installation, or training. The notebook kernel's Python
version is separate from the pinned Python 3.12 training environment installed next.

The setup cell is safe to rerun: it uses `uv venv --allow-existing` to preserve the
existing environment directory and then synchronizes the pinned requirements.
With the pinned uv 0.11.29, rerunning plain `uv venv` against an existing environment
exits with code 2. The setup helper now streams stdout and stderr into the cell so
the underlying error is visible, rather than only a `CalledProcessError` traceback.
The runtime/environment validation still runs after setup; this does not bypass
the GPU requirement or change training settings.

`python scripts/package_colab.py` rebuilds the matching notebook and source ZIP.
The archive contains only explicit source/config/dependency files. It excludes
credentials, API caches, private annotation mappings, and study/test data.

The local CPU smoke test uses a randomly initialized tiny GPT-2 model, not Qwen.
It has passed actual optimizer steps, adapter-change detection, reference-output
invariance, exact agreement between the length checker and trainer tokenization,
and saved-adapter reload. That verifies the code path; it does not establish CUDA
compatibility or 4B memory fit. The L4 check uses twenty near-budget fixtures and
two optimizer steps with the planned quantization, LoRA, and accumulation settings.
Neither smoke test supplies paper outcomes.

## Frozen implementation choices

`configs/training.yaml` pins Qwen3-4B-Instruct-2507 revision
`cdbee75f17c01a7cc42f958dc650907174af0554`, NF4 double quantization with bfloat16
computation, rank-16 LoRA over all linear layers, sigmoid DPO beta 0.1, learning
rate 5e-6, two epochs, batch size one, and eight-step accumulation. AdamW, linear
decay, 10% warmup, zero weight decay, gradient clipping 1.0, SDPA, disabled dropout,
and final-checkpoint selection are explicit. The base reference disables the
adapter; only LoRA weights are trainable. No validation-based checkpoint selection.

The requirements lock pins TRL 0.24.0, Transformers 4.56.2, PEFT 0.17.1, Torch
2.8.0, and Linux bitsandbytes 0.48.1. The base environment remains separate.
TRL's actual chat rendering and EOS handling define sequence lengths. A pair that
exceeds 3072 tokens in either completion under either profile or unspecified
priorities is removed from every arm before row shuffling. Training checks the
resulting lengths again. Training never silently repairs or shortens a frozen pair.

## Study jobs after review and freeze

`training.bundle.export_bundle` verifies the reviewed freeze, applies the common
length filter, and writes hashed matched datasets for all six jobs. The runner
requires a successful GPU smoke report with matching settings and environment.

```bash
PYTHONPATH=src .venv-training/bin/python -m redline_align.training.train \
  --bundle runs/frozen-training --run-id conditional-seed-17 \
  --output runs/training/conditional-seed-17 \
  --smoke-report runs/l4-smoke/smoke_report.json
```

Repeat for pooled/shuffled and both seeds only after the actual bundle exists.
Every job archives input hashes, environment, training state, final adapter, metrics,
and artifact hashes. Interrupted jobs require an explicit checkpoint from that same
run; completed jobs verify their artifacts before skipping. Copy checkpoints and
adapters to persistent storage between Colab sessions. Do not select a favorable
seed or change memory settings for just one arm; any required shared change needs
a documented amendment and a fresh matched set before test inspection.

GPU training, 420 policy generations, the planned judge grid, and the human audits
remain outstanding until their actual artifacts are present. The runner is not
evidence that those experiments have happened.
