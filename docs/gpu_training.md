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

The local CPU smoke test now uses a randomly initialized tiny Qwen3 architecture,
not the pretrained 4B checkpoint (earlier smoke versions used tiny GPT-2).
It has passed actual optimizer steps, adapter-change detection, reference-output
invariance, exact agreement between the length checker and trainer tokenization,
and saved-adapter reload. That verifies the code path; it does not establish CUDA
compatibility or 4B memory fit. The L4 check uses twenty near-budget fixtures and
two optimizer steps with the planned quantization, LoRA, and accumulation settings.
Neither smoke test supplies paper outcomes.

### T4 fallback engineering trial

On 2026-12-02, the user authorized trying T4 if L4 allocation remains unavailable.
The study configuration stays BF16. An A100 also supports that configuration;
T4 requires an explicit FP16 trial. `python scripts/package_colab.py --t4` writes
`notebooks/RedlineAlign_T4_smoke.ipynb` and a separately named source ZIP without
overwriting the L4 packet. It passes `--compute-dtype float16` to the smoke runner
and validates the environment for that precision. The model load, quantized
compute, and Trainer mixed precision all use the same requested dtype.

The T4 trial keeps the pinned model, 3,072-token limit, twenty long fixtures,
batch size one, and eight-step accumulation. It must establish memory fit,
finite loss, an actual adapter update, an unchanged reference, and reload agreement.
FP16 can overflow with BF16-pretrained models; success is not assumed. The BF16
guard explicitly rejects emulation as a substitute for native hardware support.

A T4 report records FP16 settings and cannot satisfy the frozen BF16 study runner.
Only after the engineering result is reviewed can a prospective shared precision
amendment and a fresh matched bundle make it the six-run study configuration.
Measure runtime and the actual Colab compute-unit rate before projecting whether
the remaining credits cover all jobs and policy generation. Do not silently
shorten examples or change one arm's settings to make a device fit.

The 2026-12-02 browser attempt ended with Colab reporting "No backend with GPU
available" after requests for L4, A100, and finally T4. No Qwen GPU smoke or study
training completed during that browser attempt. The local tiny-CPU regression
passed; it does not establish FP16 stability or T4 memory fit. The original BF16
source ZIP is preserved.

### T4 allocation succeeded; first smoke ran out of memory

The subsequently returned `t4-smoke.log` shows successful checkpoint loading and
fixture tokenization, then a CUDA out-of-memory failure at the Qwen output head
during the first reference forward: 1.64 GiB requested, 1.38 GiB free on a device
with 14.56 GiB total memory. No optimizer step completed. The dtype deprecation
warning was not the cause. The unmodified log is archived locally in
`runs/t4-smoke-oom-20261202/`, SHA-256
`1d49a30c79e0e26ed82f24318b510c065922af8331fd12c493728c612063c69c`.
The most recently delivered source packet is retained under `dist/archive/` with
hash prefix `7e96a6da42d0`; the returned log itself did not record the packet hash.

The prospective shared implementation now sets `use_logits_to_keep: true`.
[TRL 0.24.0](https://huggingface.co/docs/trl/v0.24.0/en/dpo_trainer#trl.DPOConfig)
supports this optimization; pinned Transformers Qwen3 slices hidden states only
at the vocabulary projection. The model still attends to every prompt token, and
the trainer scores every completion token with the same sigmoid DPO objective.
Both policy and reference use it. This removes unnecessary prompt vocabulary
logits while leaving the sequence limit, fixtures, quantization, batch size,
accumulation, reference method and all six matched jobs unchanged. BF16 remains
the study precision; the T4 trial remains explicitly FP16.

A pinned CPU integration check uses tiny Qwen3 with nonzero LoRA weights,
non-reentrant gradient checkpointing, short/long prompts, unequal completions and
padding. Full and suffix logits agree on completion log probabilities, reference
scores, DPO loss, metrics and every trainable gradient within numerical tolerances.
Forward hooks verify identical complete inputs and smaller logit tensors for both
policy and reference. Run it with:

```bash
PYTHONPATH=src TOKENIZERS_PARALLELISM=false .venv-training/bin/python \
  -m unittest discover -s tests -p test_training_logits.py -v
```

The updated CPU smoke also passes actual updates, reference invariance and reload.
These CPU checks do not establish FP16 stability, CUDA numerical equivalence or
T4 fit; a new GPU report is required. The fixtures stress long prompts with short
completions, not every possible prompt/completion allocation below 3,072 tokens.
Longer real completions still need a memory check before study execution.

For a retry, copy all three code cells from the updated matching notebook into the
existing connected notebook, run them in order, and upload the rebuilt matching
ZIP. No runtime reset is needed solely for this code change: setup preserves the
environment and reuses the model cache. New logs have unique attempt names and
record the source ZIP hash, runtime settings, code hashes and fixture lengths.
Return `smoke_report.json` on success or the downloaded log on failure.

### T4 training completed; reference probe precision mismatch

The next user-returned log, `t4-smoke-20261202T093850Z.log`, verifies packet
`318ec9429cfb8ef1b4fa1abfcce44cc7e6f34b13019fb93bcd2ba32be530e22f` and matching
code hashes on an actual Tesla T4. Both Trainer steps completed in 367.4355 seconds
with finite loss and gradient norms; the adapter-change check passed. Each fixture
had 2,889 prompt tokens and 14/9 chosen/rejected tokens. This establishes that the
tested training workload fit after the logits optimization. It does not establish
fit for longer completions or successful reference/reload validation.

The run then failed exact reference-output equality, with maximum absolute
difference 0.0232825. Its original log is preserved under
`runs/t4-smoke-reference-failure-20261202T093850Z/`, SHA-256
`80f2ddc52f2e590e70defa2c6707795e318876ffdf3e24d4e61186c497c499ab`.
No successful GPU smoke report was produced; adapter reload was not reached.

Inspection of [pinned Accelerate 1.10.1](https://github.com/huggingface/accelerate/blob/v1.10.1/src/accelerate/accelerator.py)
identified a probe bug: `Trainer.train()` installs a mixed-precision forward
wrapper after the original baseline probe. The original probe was outside
autocast, whereas the post-training probe was inside the wrapper. A tiny Qwen3
CPU BF16 reproduction produced unequal outputs merely by preparing the model,
with no weight updates. Applying the same `accelerator.autocast()` context before
and after preparation restored exact equality. This explains a real test defect;
confirmation that it explains the T4 failure awaits the corrected GPU run.

All smoke reference/policy/reload probes now use that shared context and restore
the model's previous train/eval mode. Exact reference equality is retained. A
callback checks it immediately after preparation and before the first training
step. The smoke also hashes non-LoRA serialized state, including saved quantization
metadata, before/after training in bounded CPU chunks. A mismatch fails the check.
Post-training diagnostics record steps, timings, adapter/base hashes and peak GPU
allocation before validation. Adapter files are saved before output comparisons;
they remain unvalidated fixtures unless every check passes and a success report
is written. Training settings and the BF16 study gate are unchanged.

The subsequent `t4-smoke-20261202T100538Z.log` repeated the old reference failure
after 367.4408 seconds. Its recorded ZIP and code hashes still match `318ec942...`,
so it did not execute the corrected `bb5bc6c9...` source. Preserve it as a separate
stale-source attempt, not a test of the correction. Packets now include filenames
with their source hash prefix under `dist/`, and the launch cell verifies both
the upload hash and installed training/config file hashes before loading Qwen.
Both protections require the updated notebook cells; old cells cannot detect a
newer packet they have never been told to expect.

The separate CPU precision regression reproduces the old failure, verifies exact
reference and saved-adapter reload agreement under the common context, and checks
that the state digest detects weight and persistent-buffer corruption. Run it with:

```bash
PYTHONPATH=src TOKENIZERS_PARALLELISM=false .venv-training/bin/python \
  -m unittest discover -s tests -p test_training_probes.py -v
```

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
