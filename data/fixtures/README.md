# Offline demonstration fixtures

These 12 fictional scenarios, 24 candidates, and 24 assigned assessments exercise
the pipeline without an API or GPU. Scores and validity flags deliberately produce
profile reversals; they are not independent annotations or validated legal judgments.

The quickstart's policy outputs and judgments are also simulated. Never merge
fixtures or their derivatives into study partitions. IDs use a `fixture-` prefix
so their origin is visible.

`scenario_specs.json` contains structured examples used to test scenario validation
and rendering. These fixtures are excluded from study training.
