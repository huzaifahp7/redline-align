# Data and supervision

The main dataset consists of 200 AI-generated fictional SaaS negotiation briefs:
50 each for liability, termination, confidentiality and payment. The split is
140 training, 30 validation and 30 test contexts.Structural validation, an automated semantic
audit and duplicate screening preceded candidate generation.

Two generators produced four proposed revisions per training/validation context.
Twelve validation contexts supplied 48 candidates with two assessments each.
The complete 96-response calibration grid failed the minimum coverage requirement
at every declared margin:

| Margin | Direction agreement | Distinct pairs | Contexts |
| --- | ---: | ---: | ---: |
| 0.05 | 21/23 | 19 | 7 |
| 0.10 | 12/13 | 11 | 5 |
| 0.20 | 4/4 | 4 | 2 |

The predeclared fallback margin is 0.20, with exploratory interpretation.
First-pass valid candidates numbered 380/553 in training and 86/120 in validation.
The original filter retained 76 training pairs across 40 contexts and 19 validation
pairs across seven contexts. The [author audit](human_review.md) led to three
conservative candidate exclusions, removing nine training pairs.

The final freeze contains **67 training pairs across 38 contexts**, with 24 Protect
and 43 Close labels. Validation retains all 19 pairs. All six training views use
the same pair identities, with zero tokenizer-length exclusions. The 30 test briefs
are used only for final policy generation and evaluation.

Model identities, utility weights, sources and outcome counts are recorded in
`configs/` and `data/study/`.
Raw scenarios, scores, original reviews and source snapshots remain under `runs/`.
The [evidence archive](../data/study/artifacts.zip) retains detailed construction and review history.
The [external check](external_check.md) uses separate public RedlineBench inputs.


## Data card and model card

The original synthetic data and annotations are CC BY 4.0, attributed to Huzaifa
Pardawala and Alexander Qu (2026). The completed evidence archive includes JSONL
scenarios, candidates, assessments and preference pairs, schema definitions,
construction/configuration snapshots and licenses. `make reproduce` verifies and
extracts it. Original records retain their timestamps, including the disclosed
review-date conflict. These generated texts contain fictional parties and are
intended for research on clause-level preferences. They do not establish legal
correctness, jurisdictional coverage or population representativeness.

The six adapters derive from Qwen3-4B-Instruct-2507 at immutable revision
`cdbee75f17c01a7cc42f958dc650907174af0554`, under Apache 2.0. Conditional, pooled and
shuffled arms use identical pairs, two seeds and the fixed final checkpoint.
The input is a negotiation brief and target priority; the output is JSON containing
`replacement_clause` and `rationale`. The model card's supported use is reproducing
this exploratory experiment. Generated clauses can omit mandatory safeguards,
misidentify the represented party's interests or explain a decision incorrectly.
Professional review would be necessary before using any output in a real agreement.

Training metadata, exact package versions, run settings and adapter hashes are in
`configs/training.yaml`, `training/requirements.txt` and `data/study/training.json`.
The [results guide](results.md) reports the null primary comparison and limitations.
The unchanged base, pooled arm and shuffled arm are all implemented in the same
pipeline. Model-specific serving behavior and stochastic API labels limit external
reproduction from newly generated data.
