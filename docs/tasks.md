# Implementation backlog

Work in this order. A task is complete when it produces a reproducible artifact
and passes the relevant checks.

## Completed foundation

- [x] Create `feat-setup` from `main`.
- [x] Package layout, Python environment, CLI, configuration, and prompt files.
- [x] Validated records, stable serialization, IDs, hashes, manifests.
- [x] Stratified splits and cross-partition leakage checks.
- [x] Fixed-dimension weighting, strict margins, deterministic pair caps.
- [x] Calibration calculation with minimum evidence requirements.
- [x] Matched conditional, pooled, and shuffled training views.
- [x] Shared tokenizer-length filter interface.
- [x] OpenRouter transport, diagnostics, caching, raw attempts, bounded retries.
- [x] Blinding maps, validity precedence, context bootstrap, missingness bounds.
- [x] Registry-derived generation and audit counts.
- [x] Offline pipeline, CSV/JSON reports, plots, tests, CI, documentation.

## Before study data collection

1. Record previous experiments and inspected outcomes; preserve the original plan.
2. Simulate expected precision under plausible effects, ties, and context dependence.
   Amend sample size before outcome inspection if necessary.
3. Pilot model/provider support, reasoning/decoding settings, exact base revision,
   token usage, and cost. Freeze versions and disable silent fallback.
4. Implement typed orchestration for scenario, candidate, and assessment generation.
   Attach IDs/provenance locally and validate returned payloads.
5. Add per-stage request manifests and enforceable spend/request limits. Current
   retry limits bound individual requests, not the total study budget.
6. Add pilot/production separation, immutable run directories, and a freeze manifest
   enforced by production commands.
7. Finalize scenario coverage and human review forms. Log duplicate adjudication
   and replacement generation before splitting.

## Dataset and training

8. Generate and audit scenarios; freeze partitions; exclude pilot/fixture IDs.
9. Generate four candidates per training/validation context. Freeze 12 calibration
   IDs, run independent repeated assessments, and report every margin with
   context-bootstrap agreement uncertainty.
10. Freeze margin and reliability status, label the remaining corpus, and report
    exclusions, score gaps, counts, and cross-profile reversals.
11. Complete the independent 50-pair manual audit. Apply objective exclusions to
    all arms, preserve original reviews, and hash the training corpus.
12. Implement and pin a Linux/CUDA TRL/PEFT trainer. Verify frozen reference,
    adapter-only updates, finite loss, save/reload, and actual token-budget filtering.
13. Run the GPU smoke test; freeze optimizer/scheduler arguments and memory settings;
    execute six matched training jobs from the registry.

## Evaluation and analysis

14. Implement policy generation with common prompts, tokenizer, decoding, precision,
    raw output/status records, and base-output reuse.
15. Implement evaluation manifests, blinding within comparison/profile/seed strata,
    typed judge parsing, and separate raw versus canonical judgments.
16. Freeze eight audit transaction IDs; execute both judges/orders; report agreement,
    order flips, and constraint-validity disagreements.
17. Complete the primary grid, secondary controls, and independent 30-output human audit.
18. Add paired validity-difference intervals, per-issue summaries, profile-switch
    evaluation, and predefined example selection. Map every table to its source manifest.
19. Implement the RedlineBench clause/rubric adapter with an applicability log.
20. Add optional ablations through a versioned registry amendment before outcomes
    are inspected; predefine size matching for margin experiments.

## Release

21. Reproduce all reported outputs from a fresh checkout and released artifacts.
22. Select code/data/model terms, prepare attribution and cards, and package code,
    locked environments, manifests, adapters, judgments, and regeneration commands.
23. Convert the frozen plan into the course submission format. Write the manuscript
    around actual findings, uncertainty, null results, and deviations.
