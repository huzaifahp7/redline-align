# Bounded Modal L4 execution

The user requested rented compute on 2026-12-03 and increased the overall project
ceiling to USD 200. The additional USD 100 remains reserve. The initial cloud stage
uses the existing USD 22 GPU allocation: seven USD 3 reservations (one workload
smoke plus six jobs), with USD 1 left for image/setup overhead. Reservations are
conservative accounting, not an assertion of actual charges or a provider billing cap.

The official Modal price page checked on 2026-12-03 lists L4 at USD 0.000206/second,
CPU at USD 0.0000131/core-second and memory at USD 0.00000222/GiB-second. At the
configured maximum four physical CPU cores and 32 GiB RAM, those compute rates
total USD 1.185984/hour per L4 worker, excluding taxes, storage, transfer and setup.
Each GPU call has a two-hour execution timeout and ten-minute startup timeout.
Measure actual billed usage before increasing the allocation. Do not assume free
credits remain available. Sources: [pricing](https://modal.com/pricing),
[resource limits](https://modal.com/docs/guide/resources),
[timeouts](https://modal.com/docs/guide/timeouts).

The reviewed freeze is `runs/study-frozen-20261203`; the tokenizer-verified bundle
is `runs/frozen-training-20261203`. Every job has 67 rows, with the same pair IDs.
The three source candidates excluded by author disposition are absent from every
arm. Validation retains 19 pairs. The shared precision remains BF16.

All six jobs completed 18 optimizer steps on 2026-12-03. The downloaded artifacts
are verified by `make verify-training`, using the tracked receipt at
`collection/modal_training_results.json`. Each training run took 10.1 to 10.3
minutes. Actual provider charges remain unreconciled.

`scripts/package_modal.py` stages an explicit allowlist in `dist/modal-input-20261203`:
Python source, configuration, prompts, pinned requirements and the frozen bundle
(training and validation). It does not copy `.env`, credentials, raw reviewer
submissions, the private audit map, or the repository metadata. The input manifest
hashes every staged file and the launcher. The Modal image receives only this
directory and the launcher; automatic source inclusion is disabled.

The official Modal CLI 1.7.0 is installed in `.venv-modal`. A user-authorized token
with a 24-hour lifetime is stored by the CLI outside the repository under profile
`redline-align`. Never copy it into a source image or ask the user to paste it.

```bash
.venv/bin/python scripts/package_modal.py
.venv-modal/bin/modal run --profile redline-align --detach scripts/modal_study.py --stage smoke
# Only after the actual workload report passes:
.venv-modal/bin/modal run --profile redline-align --detach scripts/modal_study.py --stage train
```

Do not repackage a dispatched snapshot. The packager refuses to overwrite an input
manifest already present in the reservation ledger; later evaluation code runs
from a separate snapshot while training inputs remain immutable.

The first invocation must pass the 1,536-prompt/512-per-completion synthetic workload
with the actual pinned Qwen 4B model. Training retains the existing reference,
adapter-update, precision, environment and source verification gates. Six independent
jobs may execute concurrently, each with its own output directory and GPU. Neither
hyperparameters nor examples change for concurrency. Scaling returns to zero after
two idle seconds. Automatic retries are disabled; an existing incomplete attempt
requires explicit inspection before the protocol's one allowed identical restart.

The named `redline-align-study-20261203` Volume stores model downloads, reports,
logs and adapters. Each job commits to its own path keyed by the input manifest
hash. Local reservations and returned reports are in `runs/modal-execution-20261203`.
Failed or disconnected calls retain their reservation until billing is reconciled.
Training dispatch uses one remote CPU controller that owns all six GPU child
calls and persists their call IDs and results. This is necessary because a detached
local entrypoint retains only its last triggered function after a disconnect.
The controller is capped at 0.25 CPU cores, 512 MiB and 9,000 seconds; its small
compute allowance is included in the setup reserve. Persistent artifacts allow a
laptop disconnect without relying on a Colab browser session. See
[Modal Volumes](https://modal.com/docs/guide/volumes).

At preparation time, automatic approval review rejected the first launch because
unpublished source and training data would be uploaded to Modal. No cloud job
started. Explicit approval for that destination and payload was requested; a
successful authenticated login alone does not record that approval. The user then
explicitly approved the code and frozen synthetic training/validation bundle upload
to workspace `huzaifa-39456`, the smoke and six jobs, and the bounded allowance.
The approval is recorded in `collection/modal_payload_authorization.json`.

The first authorized image build failed before GPU dispatch because Modal selected
the nonexistent `python:3.12.10-slim-trixie` tag. The failure and original snapshot
are retained under `runs/modal-execution-20261203` and `dist/archive`. The corrected
launcher pins the official Python 3.12.10 Bookworm image by digest. This changes
the execution image, not model, data, training settings, or study outcomes.
