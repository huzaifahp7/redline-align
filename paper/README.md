# Manuscript

The draft reports the completed six-run DPO study, original strict analysis,
post hoc primary completion, supervision diagnostics and limited external check.
The H01-H30 author audit is included with original disagreements and the
unresolved review-date chronology. The course limit is eight
main-text pages excluding references.

From the repository root:

```bash
make paper
```

This reads committed `data/study/results.json`, generates `generated/tables.tex`
and `figures/study_results.pdf`, and compiles `main.pdf`. It makes no model calls.
`generated/sources.json` records the result-file and builder hashes.

The unmodified NeurIPS 2025 style comes from the official distribution:
https://media.neurips.cc/Conferences/NeurIPS2025/Styles.zip
The preprint option avoids implying conference acceptance. The preceding draft
and its pilot figures are preserved in `archive/development.zip`.
