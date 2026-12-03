# GPU execution

Six QLoRA DPO jobs completed on Modal L4 on December 3, 2026, using the same 67
training pairs, BF16 precision, seeds 17/29 and final-checkpoint selection.
Each job completed 18 optimizer steps in approximately ten minutes. The recorded
training artifacts are verified by `make verify-training` against
`data/study/training.json`. Actual provider billing remains unreconciled.

## Environment and inputs

`configs/training.yaml` fixes the model revision and training settings.
`training/requirements.txt` pins Python dependencies. The executed image uses
Python 3.12.10 on Bookworm, CUDA 12.8 and the image digest recorded in the source
snapshot. The workload-sized smoke verifies adapter updates, frozen reference,
precision and save/reload agreement before study training.

`scripts/package_modal.py` stages an explicit allowlist: source, configurations,
prompts, requirements and the frozen training/validation bundle. It excludes
credentials, environment files, human submissions, private mappings and Git data.
It refuses to overwrite a dispatched snapshot. The original payload is
`dist/modal-input-20261203`; its manifest hashes every staged file.

## Reproduction entry points

After preparing a new execution record and its spending allowance:

```bash
uv run --locked python scripts/package_modal.py
.venv-modal/bin/modal run --profile redline-align --detach scripts/modal_study.py --stage smoke
.venv-modal/bin/modal run --profile redline-align --detach scripts/modal_study.py --stage train
```

The training stage requires a passed smoke for the same input identity. Inspect
existing jobs before dispatch. Automatic retries are disabled. The historical
launcher is retained in `dist/modal-executed-source-20261203` and Git commit
`e810d66`; use it with the original snapshot to replay the recorded cloud execution.
The active launcher records any new execution separately.

A detached CPU controller owns the six child jobs and persists their call IDs.
The Modal Volume stores downloads, adapters and logs in paths keyed by the input
manifest. Local reservations remain under `runs/modal-execution-20261203`.
Incomplete or disconnected calls retain their reservations until billing is known.
The completed experiment has no active GPU jobs.

The original authorization, image-build correction, smoke report and execution
receipts are preserved in the [development archive](../archive/README.md).
The initial GPU allowance was USD 22 inside the USD 200 overall ceiling;
generation used a separate USD 15 allowance. Reservations are conservative
accounting and do not assert the final billed cost. Check current provider pricing
before any new rental.
