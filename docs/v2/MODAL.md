# V2 GPU execution

The launcher uses Modal 1.7.0, NVIDIA L4 GPUs and the pinned training environment.
`configs/v2/modal.yaml` specifies the workspace, volume, concurrency and budget.
Set these for your account before dispatch. The launcher checks the server's
workspace identity and rejects the configured forbidden workspaces.

## Setup

```bash
uv venv .venv-modal --python 3.12
uv pip install --python .venv-modal/bin/python modal==1.7.0 PyYAML
export MODAL_PROFILE=your-profile
export REDLINE_V2_STAGING=runs/v2-modal-input
```

Prepare training bundles with the v2 CLI or the relevant stage script. Set
`V2_BUNDLES` to their comma-separated directories and `V2_RUNS` to the selected
run IDs from those bundles.

```bash
.venv-modal/bin/modal run scripts/v2_modal.py --stage stage --bundles "$V2_BUNDLES"
.venv-modal/bin/modal run --detach scripts/v2_modal.py --stage smoke
.venv-modal/bin/modal run --detach scripts/v2_modal.py --stage train --runs "$V2_RUNS"
```

The smoke report must pass before training. Use a separate staging directory for
each input snapshot. The launcher limits concurrent jobs and reserves their
configured runtime costs before dispatch.

## Generation and results

Set `V2_SCENARIOS` to the scenario JSONL for the chosen validation set:

```bash
.venv-modal/bin/modal run --detach scripts/v2_modal.py --stage generate \
  --runs "base,$V2_RUNS" --split validation --scenarios "$V2_SCENARIOS"
.venv-modal/bin/modal run scripts/v2_modal.py --stage fetch \
  --runs "base,$V2_RUNS" --split validation --output runs/v2
```

Fetch copies training summaries, logs and generations from the saved snapshot.
The stage scripts specify their scoring inputs and held-out generation commands.
`--retry` resumes eligible interrupted training or generation jobs while retaining
prior attempts and their cost reservations.

```bash
.venv-modal/bin/modal app list
.venv-modal/bin/modal app stop <app-id>
```

Stop only the application associated with the selected experiment. Model calls
for collection and judging use the separate OpenRouter configuration.
