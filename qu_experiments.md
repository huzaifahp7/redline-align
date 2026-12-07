# Alex Qu's v2 experiments: what is running and what we touch

Maintained by Alex (with Claude agents) so we don't collide with Huzaifa's concurrent work.
Times are Pacific, Sunday 2026-12-06. Last updated 10:05 PM PT. **Status: all v2 experiments are complete; no further runs are planned.**

## What is happening

The v2 study (see `docs/v2/STAGES.md`) is running its last pieces tonight on Alex's Modal
workspace, from Alex's own checkout of the fork `AZhanQu/redline-align-v2` (branch `v2-plan`).
Results are merged into this repository's `main` as soon as each one lands. The measure, runs and
stage details are in [docs/v2/qu_experiments.md](docs/v2/qu_experiments.md); this file is the
short status and the collision rules.

| Item | What it is | Expected |
|---|---|---|
| Confirmatory test | Stage 6 policy vs profile-prompted base on the 60 untouched test contexts, judged once | **Done 8:00 PM**: base 0.625, tuned 0.492, difference -0.133 [-0.292, +0.017], one-sided p 0.958 (not better than base); `docs/v2/results/confirmatory_test/` |
| Held-out set B | Same policy on 73 never-used contexts; 133-context combined estimate (extended analysis) | **Done 8:20 PM**: combined base 0.624, tuned 0.508, difference -0.117 [-0.211, -0.019]; `docs/v2/results/heldout_b/` |
| Stage 7 (Round 7) | Four gentle runs trained on the base model's own judge-ranked drafts; best one checked on set B | **Done 10:00 PM**: no run above base on validation (best ties base at 0.675); `docs/v2/results/stage7_validation/` |
| RedlineBench | Turn-1 sub-turn wrapper scores for six policies under four judge rules (descriptive, not official) | **Done 8:30 PM**: all policies 0.03-0.26, none consistently above base; `docs/v2/results/redlinebench/`. Stage 6 policy row added (`redlinebench_scores_with_s6.md`) |

Final spend about $188 ($101.71 OpenRouter, $86.56 Modal). The closing summary is the section
"Where the story ends" in `docs/v2/STAGES.md`.

## Files and folders we will write to

- `docs/v2/results/` (new result tables, small JSON/Markdown/CSV only)
- `docs/v2/figures/` (loss curves and their CSVs)
- `docs/v2/STAGES.md` (stage notes; Results and Interpretation sections fill in tonight)
- `docs/v2/*.md` (other v2 docs), `qu_experiments.md` (this file)
- `src/redline_align/v2/`, `scripts/v2_*.py`, `configs/v2/`, `prompts/v2/`, `tests/v2/` (only for
  bug fixes found while running; nothing structural)
- `README.md`: only the "v2 study (in progress)" section and the v2 rows of the Layout table

## Files we will not touch

Everything outside the list above, in particular all v1 code (`src/redline_align/` outside `v2/`),
`configs/`, `prompts/`, `scripts/` and `tests/` outside the v2 parts, `data/`, `docs/` outside
`docs/v2/`, `training/`, `pyproject.toml`, `uv.lock`, `Makefile` and the README's results overview.
If we need a change there, we will ask Huzaifa first.

## How we push

- Fetch `main` and merge it before every push; plain fast-forward or merge commits only, never a
  force-push or history rewrite.
- If a merge conflict touches a file Huzaifa is editing, we stop and ask instead of resolving it.
- No secrets, `.env` files, checkpoints, adapters or raw model drafts are committed.
- `make check` (ruff + pytest, v1 and v2) passes before each push.

## If you are changing v2 files

Tell Alex, or add a line below, so the next results merge doesn't overwrite your work.

- (none yet)
