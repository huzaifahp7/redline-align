# Data and supervision

We use 200 AI-generated fictional SaaS negotiation briefs: 50 each for liability,
termination, confidentiality and payment. We split them by transaction into 140
training, 30 validation and 30 test contexts. Before generating candidate revisions,
we check required fields, screen duplicates and audit the consistency of the brief.

An additional 100 briefs, 25 per issue family, form a separate held-out test of
conditional DPO against the profile-prompted base model. These inputs receive the
same construction checks and are screened against the earlier study inputs.
The comparison, prompts, checkpoints and audit sample are fixed before generation.

Two generators propose four revisions per training or validation context. A common
profile-blind judge assesses validity and grades five utility dimensions. Protect
and Close assign different weights to those grades while sharing every hard constraint.

## Calibration and pair selection

We repeat grading for 48 candidates from 12 validation contexts. The calibration
rule requires at least 85% directional agreement, 30 distinct pairs and eight contexts.

| Score-gap margin | Repeated agreement | Distinct pairs | Contexts |
| --- | ---: | ---: | ---: |
| 0.05 | 21/23 | 19 | 7 |
| 0.10 | 12/13 | 11 | 5 |
| 0.20 | 4/4 | 4 | 2 |

Agreement exceeds 85%, but coverage falls below the requirement at every margin.
We use the predeclared 0.20 fallback for the original experiment and treat the
results as exploratory. The author review excludes three source candidates for
ambiguous permitted use, an unselected cap and disputed lawsuit scope.

| Training dataset | Contexts | Protect / Close | Opposing clause pairs |
| --- | ---: | ---: | ---: |
| Original, margin 0.20 | 38 | 24 / 43 | 0 |
| Follow-up, margin 0.05 | 82 | 116 / 113 | 9 |

The follow-up retains all 67 original pairs and adds 162 using the same candidates,
grades and exclusions. Each setting uses identical pair identities across its six
training jobs. Both retain the original 19 validation pairs across seven contexts;
token-length filtering removes no pairs. The follow-up reuses the original 30 test
transactions after observing the original results. The added pairs have no new human review.

## Sources and intended use

The main briefs describe fictional negotiations and contain no executed agreements.
They may contain ambiguous or repetitive wording and do not represent the full range
of legal practice. RedlineBench supplies separate public inputs for the
[external clause check](external_check.md); none enters training.

Original synthetic data and annotations use CC BY 4.0, attributed to Huzaifa
Pardawala and Alexander Qu (2026). Model identities, weights and settings appear in
`configs/`. `make reproduce` extracts and verifies the saved observations in
`data/study/artifacts.zip`. See the [record schema](data_dictionary.md) and
[human review](human_review.md).

## Model

The adapters derive from Qwen3-4B-Instruct-2507 at revision
`cdbee75f17c01a7cc42f958dc650907174af0554`, under Apache 2.0. Each training set
uses conditional, pooled and shuffled-profile arms, seeds 17 and 29, and the final
checkpoint. Inputs contain a negotiation brief and target priority; outputs contain
`replacement_clause` and `rationale`.

These models support reproduction of this research experiment. Generated clauses
can omit mandatory safeguards, misidentify the represented party's interests or
give inaccurate explanations. Real agreements require professional review.
`configs/training.yaml` and `training/requirements.txt` specify the model settings
and software versions. The [results](results.md) cover both training sets and baselines.
