# Development history

`development.zip` preserves the dated pilot notes, review and execution receipts,
retired recovery scripts and their tests, and the preceding manuscript. Its
embedded manifest hashes every archived file. The original Git history is intact.

Extract outside the active source tree when inspecting earlier work:

```bash
python -m zipfile -e archive/development.zip runs/development-history
```

Current numerical results are in `data/study/results.json`; adapter provenance is
in `data/study/training.json`. The original raw experiment folders and dispatched
source snapshots remain unchanged. Retired recovery scripts are historical tools
and should not be used to dispatch additional requests for this completed study.
