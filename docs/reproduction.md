# Reproduction guide

## Available now

Install Python 3.12 dependencies with `uv sync --locked`, then run `make check`,
`make quickstart`, and `make plan`. Commands work from the repository root; use
the global `--root` option to run elsewhere. The demo uses no credentials or network.

Outputs under `runs/quickstart/` are derived artifacts. Re-running that command
replaces the same demonstration outputs. Data splits, pair selection, prompt views,
blinding, and summary statistics are deterministic for fixed inputs and seeds;
manifest timestamps and file metadata naturally change. This overwrite behavior
is only for demonstrations, not an immutable production-run archive.

`make check` runs formatting, static checks, and offline tests covering split
leakage, threshold boundaries, invalidity, contradictory pooled labels, matching
across arms, token-budget exclusions, judge order, context bootstrap, missingness,
provider caching, intentional repeats, retry budgets, and secret-free artifacts.

## Credentials and local storage

The project reads `OPENROUTER_API_KEY` from the explicitly selected root's `.env`
without overriding exported variables. It reports presence/authentication only.
Never commit `.env`, raw request caches, or credentials. Manifests contain a fixed
allowlist of metadata and file hashes, not environment variable dumps.

The read-only online doctor uses the public catalog and authenticated key-status
endpoint. It makes no completion requests. Selected catalog metadata and sanitized
diagnostics are saved under `runs/preflight/`.

Completion caches are keyed by endpoint, request ID, model, messages, and all
parameters. Different repeat IDs cause independent requests even with identical
prompts. Each raw attempt is saved; completed responses, including malformed ones,
are replayed without another billable request. Three attempts is the maximum
across process restarts. Transport timeouts may occur after provider billing.

A `request.lock` file prevents simultaneous processing of the same request. If a
process is killed, inspect the request and attempt files and ensure no process is
still active before removing a stale lock. A crash between response receipt and
artifact persistence cannot guarantee exactly-once provider billing. Reconcile
provider records before manually retrying uncertain requests.

Current defaults require JSON response format, supported request parameters, and
disabled provider fallback. Endpoint-specific decoding/reasoning settings must be
verified in the pilot. The client validates transport JSON; callers must validate
the stage-specific response schema and attach provenance locally.

## Live pilot

The `pilot` command now implements real scenario, candidate, and assessment
orchestration with a persistent run budget and unchanged-input resume. See
`docs/pilot.md` for commands, accounting, diagnostics, and recovery. These outputs
are excluded from study partitions; pilot findings are data-quality diagnostics.

## GPU work and actual research results

GPU training has not been implemented or validated. Do not interpret the fixture
dataset exports as token-checked training inputs. Pin a compatible Linux/CUDA
environment with TRL, Transformers, PEFT, bitsandbytes, PyTorch, datasets, and
Accelerate after a smoke test. Record all effective arguments, exact model revision,
chat template, hardware, and throughput. Keep those heavy dependencies in a
separate tested training lock/environment.

Before real runs, implement the production stages and freeze manifest checks listed
in `docs/tasks.md`. Production commands must verify expected input hashes, reject
fixture/pilot IDs, preserve immutable raw artifacts, and fail if the protocol is
unfrozen or required model parameters are unresolved.

No policy-comparison findings have been generated. After experiments, publish
redistributable data/checkpoints or download
instructions with checksums, measured runtime, and commands mapping every reported
table and figure to its input manifest. The quickstart report code is the initial
example of that mapping.
