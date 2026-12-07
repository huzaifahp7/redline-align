"""Grade candidates with judges outside the training panel (diagnostics only).

    WORKERS=6 STAGE_CAP=<usd> .venv/bin/python scripts/v2_extra_judges.py glm_slice runs/v2
    ... d_pilot runs/v2      (training_judge_d on the 20 pilot contexts, passes 0 and 1)

The training panel (judges.training) is not changed: these grades are written to
assessments.jsonl under their own judge role, which aggregation ignores for labels.
training_judge_d (mistralai/mistral-small-2603, reasoning parameter omitted) is defined here,
not in configs/v2/collection.yaml: adding a price ceiling there would change the runs/v2 budget
ledger settings, which refuse a changed configuration. Its grades go to a separate output
(runs/v2-judge-d, with copies of the scenarios, splits and menu) with its own ledger.
"""

import json
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
import v2_stage1_driver as driver  # (installs the capped budget)

from redline_align.v2 import collect, pipeline
from redline_align.v2.config import load_v2_study

ROOT = driver.ROOT
JUDGE_D = "mistralai/mistral-small-2603"


def main() -> None:
    step, output = sys.argv[1], ROOT / sys.argv[2]
    workers = int(os.environ.get("WORKERS", "6"))
    study = load_v2_study(ROOT / "configs/v2/study.yaml")
    if step == "d_pilot":
        target = ROOT / "runs/v2-judge-d"
        (target / "pilot").mkdir(parents=True, exist_ok=True)
        for name in ("scenarios.jsonl", "splits.json", "menu.jsonl", "pilot/regime3_domain.json"):
            (target / name).write_text((output / name).read_text())
        output = target
        collection = driver.load_yaml(ROOT / "configs/v2/collection.yaml")
        collection["roles"]["training_judge_d"] = JUDGE_D
        collection["price_limits"][JUDGE_D] = {"prompt": 0.5, "completion": 2.0}
        collection["parameters"]["training_judge_d"] = {"max_tokens": 4096}
        store = driver.cli._store(ROOT, output, collection, "extra_judge_d")
    else:
        store, collection = driver.store_for(output)
    if step == "glm_slice":
        role, passes = "training_judge_c", [0]
        ids = pipeline.slice_ids(output, study, "train") + pipeline.slice_ids(
            output, study, "validation"
        )
    elif step == "d_pilot":
        role, passes = "training_judge_d", [0, 1]
        ids = json.loads((output / "pilot" / "regime3_domain.json").read_text())[
            "first_context_ids"
        ]
    else:
        raise SystemExit(f"unknown step {step}")
    extra = study.model_copy(
        update={"judges": study.judges.model_copy(update={"training": [role]})}
    )
    scenarios, menu = pipeline._subset(output, ids)
    rows = collect.collect_assessments(
        ROOT,
        output,
        store,
        collection,
        extra,
        collection,
        scenarios,
        menu,
        passes=passes,
        workers=workers,
    )
    print(
        json.dumps(
            {
                "step": step,
                "role": role,
                "contexts": len(ids),
                "graded": sum(r.judge == role for r in rows),
            }
        )
    )
    print(json.dumps(driver.summary(output), indent=2))


if __name__ == "__main__":
    main()
