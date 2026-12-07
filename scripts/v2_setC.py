"""Held-out set C: new synthetic contexts (scenario generator + audit), own ledger, no training use.

    STAGE_CAP=10 WORKERS=4 .venv/bin/python scripts/v2_setC.py collect --output runs/v2-setC
    .venv/bin/python scripts/v2_setC.py screen --output runs/v2-setC

collect: 160 slots (40 per issue family) under collection_id study-v6c, so slot and scenario ids
cannot collide with the study-v5 ids. screen: accepted scenarios minus exact or near duplicates of
the 313 accepted study-v5 contexts; counts per family.
"""

import json
import os
import sys
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
os.environ.setdefault("STAGE_CAP", "10")
import v2_stage1_driver as driver  # noqa: E402

from redline_align.artifacts import read_jsonl, write_json, write_jsonl  # noqa: E402
from redline_align.data.splits import find_near_duplicates, scenario_fingerprint  # noqa: E402
from redline_align.schemas import Scenario  # noqa: E402
from redline_align.v2 import collect  # noqa: E402
from redline_align.v2.config import load_v2_study  # noqa: E402

ROOT = driver.ROOT


def main() -> None:
    step, output = sys.argv[1], ROOT / sys.argv[3]
    output.mkdir(parents=True, exist_ok=True)
    study = load_v2_study(ROOT / "configs/v2/study.yaml")
    if step == "collect":
        study = study.model_copy(
            update={"split_counts": {"train": 40, "pilot": 40, "validation": 40, "test": 40}}
        )
        store, collection = driver.store_for(output)
        collection = {**collection, "collection_id": "study-v6c"}
        rows = collect.collect_scenarios(
            ROOT, output, store, collection, study, workers=int(os.environ.get("WORKERS", "4"))
        )
        print(json.dumps({"accepted": len(rows), "budget": driver.summary(output)}, indent=2))
    else:
        used = read_jsonl(ROOT / "runs/v2/scenarios_all_accepted.jsonl", Scenario)
        new = []
        for path in sorted((output / "scenario_slots").glob("*.json")):
            item = json.loads(path.read_text())
            if item.get("scenario"):
                new.append(Scenario.model_validate(item["scenario"]))
        prints = {scenario_fingerprint(s) for s in used}
        exact = {s.id for s in new if scenario_fingerprint(s) in prints}
        used_ids = {s.id for s in used}
        near = {
            m["left"] if m["left"] not in used_ids else m["right"]
            for m in find_near_duplicates([*new, *used])
            if (m["left"] in used_ids) != (m["right"] in used_ids)
        }
        keep = [s for s in new if s.id not in exact | near]
        write_jsonl(output / "scenarios__setC.jsonl", keep)
        report = {
            "accepted": len(new),
            "exact_duplicates": len(exact),
            "near_duplicates": len(near),
            "set_C": len(keep),
            "per_family": dict(Counter(s.issue_family for s in keep)),
            "budget": driver.summary(output),
        }
        write_json(output / "setC_report.json", report)
        print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
