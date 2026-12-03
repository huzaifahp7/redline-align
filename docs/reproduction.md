# Reproduction guide

## Environment and offline checks

Use Python 3.12 from the repository root:

```bash
uv sync --locked
make check
make quickstart
make plan
```

`uv.lock` pins the local dependencies. The quickstart uses committed fictional
fixtures and needs no account, GPU or model download. It writes deterministic
splits, matched datasets and simulated results under `runs/quickstart/`.
Manifest timestamps can differ between runs.

The GPU environment is separate. `training/requirements.txt` pins Python-side
training packages. The executed Modal image used Python 3.12.10, CUDA 12.8,
BF16, an L4, and the base revision in `configs/training.yaml`. The image digest,
resource limits and launch commands are recorded in [Modal execution](modal_execution.md).

## Study artifacts

| Local path | Contents |
| --- | --- |
| `runs/study-v4-recovery/` | Completed synthetic collection, scores and prospective evaluation design |
| `runs/study-frozen-20261203/` | Reviewed data freeze and recorded objective exclusions |
| `runs/frozen-training-20261203/` | Six 67-pair training views, validation views and hashes |
| `dist/modal-input-20261203/` | Exact source, configuration and data snapshot used on L4 |
| `runs/modal-execution-20261203/` | Smoke report, remote call IDs and training reservations |
| `runs/modal-training-20261203/` | Downloaded adapters, trainer state, manifests and logs |
| `runs/policy-generation-20261203/` | Frozen 420-output inventory |
| `runs/policy-outputs-20261203/` | Generated responses and their completion records |
| `runs/policy-evaluation-20261203/` | Raw judge requests, canonical judgments and analysis |

Generated artifacts are ignored by Git. A clean clone contains the implementation
and fixtures. Reproducing the reported study requires the artifact bundle, whose
public packaging and licensing remain pending. Original human submissions and
private review mappings stay separate from any release package.

The original executed sources remain in the dispatched snapshot. Later readability
edits apply to the working tree. Replay historical collection runs through
`scripts/resume_collection_snapshot.py`, which verifies their saved source hashes.
The Modal packager refuses to overwrite a dispatched snapshot.
The executed training launcher is retained in `dist/modal-executed-source-20261203`
and in Git commit `e810d66`. Use that version with the original snapshot when
replaying the recorded cloud execution.

After retrieving the artifact bundle, run `make verify-training`. It checks the
shared pair IDs, bundle hashes, completed run metadata and every adapter file
without loading model weights or making network requests.

The [code and result review](code_review_20261203.md) includes the offline command
for regenerating final training-label overlap and generated-clause similarity.

## Training

Each job uses the same retained pair IDs and final-checkpoint rule. All six jobs
completed on 2026-12-03. The workload smoke report is tracked at
`collection/modal_l4_smoke.json` and includes the model revision, environment,
source hashes and reference checks.

Use the commands in [Modal execution](modal_execution.md) with a new execution
record when reproducing training. Existing call IDs and completed artifacts should
be inspected before dispatching any retry. Keep failed attempts and their spending
reservations until provider billing is reconciled.

## Generation and evaluation

Follow [policy evaluation](policy_evaluation.md) to generate the fixed test grid,
prepare the blind human packet, execute the judge requests and derive results.
The runner checks all output hashes before paid judging. Generation uses the same
prompt template, tokenizer, BF16 policy and greedy decoding for every arm.

The analysis groups profiles and matched seeds within each transaction. It retains
missing judgments, ties, invalidity and audit disagreement. Calibration did not
meet its coverage requirement, so all policy comparisons retain exploratory status.

## Credentials and recovery

Store `OPENROUTER_API_KEY` in `.env`. The provider loads it without printing its
value. Use `redline-align doctor --online` for read-only authentication and catalog
checks. Modal credentials remain in the CLI's account configuration outside this
repository.

API requests have unique attempt IDs, raw response records and durable spending
reservations. Completed responses are reused, including malformed responses.
Transport interruptions stop new dispatch. Inspect cached attempts and reconcile
unknown charges before retrying. A killed process can leave a request lock, which
must be checked against the recorded request and active processes before removal.

Provider responses can vary across dates even with identical inputs. Saved raw
responses, serving metadata and immutable local parsing make the reported analysis
replayable. GPU reruns can also differ numerically across hardware and software
versions. Preserve the recorded environment when comparing reruns.
