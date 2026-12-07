"""Stage 1 driver: scenarios, pilot menus and pilot gates with a hard stage cost cap.

    STAGE_CAP=22 WORKERS=6 .venv/bin/python scripts/v2_stage1_driver.py scenarios runs/v2
    ... menu_pilot runs/v2        (menus for the 20 first-round pilot contexts only)
    ... pilot runs/v2 regime3_domain regime1_min regime2_max listwise   (no repair round)
    ... menu_slice runs/v2        (menus for the train and validation slice contexts)
    ... label runs/v2 regime3_domain regime1_min   (label_split on train and validation)
    ... summary runs/v2

Rate-limited replies (HTTP 429) are not billed; they are settled at 0 USD in the ledger.

Uses the repo's own functions; does not edit config. The cap is an extra check layered on
RequestBudget.reserve (ledger settings stay those of configs/v2/collection.yaml).
"""

import json
import os
import sys
from pathlib import Path

from redline_align import budget as budget_mod
from redline_align.artifacts import read_jsonl
from redline_align.config import load_yaml
from redline_align.schemas import Scenario
from redline_align.v2 import cli, collect, gates, pipeline
from redline_align.v2.config import load_v2_study

ROOT = Path(__file__).resolve().parents[1]
STAGE_CAP = float(os.environ.get("STAGE_CAP", "21.9"))


class CappedBudget(budget_mod.RequestBudget):
    def reserve(self, attempt_id, payload):
        price = self.max_price(payload["model"])
        input_bound = len(budget_mod.canonical_json(payload["messages"]).encode()) + 2048
        amount = (
            input_bound * price["prompt"] + (payload["max_tokens"] + 64) * price["completion"]
        ) / 1e6
        with self._connect() as db:
            # Real spend: provider-reported cost plus in-flight reservations. Settled 429s
            # (no cost reported, not billed) are not counted.
            spent = db.execute(
                "SELECT COALESCE(SUM(actual),0) + COALESCE(SUM(CASE WHEN status='reserved' "
                "THEN reserved END),0) FROM attempts"
            ).fetchone()[0]
        if spent + amount > STAGE_CAP:
            raise budget_mod.BudgetExceeded(f"stage cap {STAGE_CAP} USD reached")
        return super().reserve(attempt_id, payload)

    def reconcile(self, attempt_id, raw, *, status):
        super().reconcile(attempt_id, raw, status=status)
        if status == "http_429":  # rate-limited, not billed
            with self._connect() as db:
                db.execute(
                    "UPDATE attempts SET actual=0 WHERE id=? AND actual IS NULL", (attempt_id,)
                )


cli.RequestBudget = CappedBudget


def store_for(output):
    collection = load_yaml(ROOT / "configs/v2/collection.yaml")
    return cli._store(ROOT, output, collection, "stage1_driver"), collection


def summary(output):
    b = CappedBudget(
        output / "budget.sqlite3",
        limit_usd=load_yaml(ROOT / "configs/v2/collection.yaml")["budget_usd"],
        max_attempts=load_yaml(ROOT / "configs/v2/collection.yaml")["max_http_attempts"],
        prices=load_yaml(ROOT / "configs/v2/collection.yaml")["price_limits"],
    )
    return b.summary()


def pilot_ids(output, study):
    scenarios = read_jsonl(output / "scenarios.jsonl", Scenario)
    splits = json.loads((output / "splits.json").read_text())
    first = gates.select_pilot_contexts(
        scenarios, splits, study.gates.pilot_contexts, study.split_seed
    )
    repair = gates.select_pilot_contexts(
        scenarios, splits, study.gates.pilot_contexts, study.split_seed, exclude=first
    )
    return scenarios, first, repair


def main():
    step = sys.argv[1]
    output = ROOT / sys.argv[2]
    study = load_v2_study(ROOT / "configs/v2/study.yaml")
    if os.environ.get("EXCLUDE_CANDIDATES"):
        # Candidates no judge grade could be recorded for (e.g. every attempt rejected for
        # constraint coverage); they are left out of labelling and reported.
        excluded = set(os.environ["EXCLUDE_CANDIDATES"].split(","))
        original_subset = pipeline._subset

        def _subset(out, ids):
            scenarios, menu = original_subset(out, ids)
            return scenarios, [m for m in menu if m.id not in excluded]

        pipeline._subset = _subset
    if os.environ.get("SLICE"):  # e.g. SLICE=100,40 to label a larger slice before the config
        train, validation = (int(x) for x in os.environ["SLICE"].split(","))
        study = study.model_copy(
            update={
                "training": study.training.model_copy(
                    update={"slice": {"train": train, "validation": validation}}
                )
            }
        )
    workers = int(__import__("os").environ.get("WORKERS", "8"))
    if step == "summary":
        print(json.dumps(summary(output), indent=2))
        return
    store, collection = store_for(output)
    if step == "scenarios":
        rows = collect.collect_scenarios(ROOT, output, store, collection, study, workers=workers)
        print(json.dumps({"scenarios": len(rows)}))
    elif step == "menu_pilot":
        scenarios, first, repair = pilot_ids(output, study)
        want = set(first)  # first round only: no repair round in this stage
        subset = [s for s in scenarios if s.id in want]
        rows = collect.collect_menu(ROOT, output, store, collection, study, subset, workers=workers)
        print(json.dumps({"pilot_contexts": len(subset), "menu_rows": len(rows)}))
    elif step == "menu_slice":
        ids = set(pipeline.slice_ids(output, study, "train")) | set(
            pipeline.slice_ids(output, study, "validation")
        )
        scenarios = [s for s in read_jsonl(output / "scenarios.jsonl", Scenario) if s.id in ids]
        rows = collect.collect_menu(
            ROOT, output, store, collection, study, scenarios, workers=workers
        )
        print(json.dumps({"slice_contexts": len(scenarios), "menu_rows": len(rows)}))
    elif step == "label":
        for source in sys.argv[3:]:
            for split in ("train", "validation"):
                table = pipeline.label_split(
                    ROOT, output, study, collection, store, source, split, workers=workers
                )
                print(json.dumps({"source": source, "split": split, "signal": table}, default=str))
    elif step == "pilot":
        # Coordinator decision 2026-12-06: no repair round. A "repair" verdict is recorded as
        # "stop" (the source is dropped); the original verdict is kept in pilot/no_repair.json.
        original = gates.next_action
        seen = {}

        def no_repair(first, repair=None, *, repairable):
            action = original(first, repair, repairable=repairable)
            seen[current[0]] = action
            return "stop" if action == "repair" else action

        current = [None]
        pipeline.gates.next_action = no_repair
        for source in sys.argv[3:]:
            current[0] = source
            r = pipeline.pilot(ROOT, output, study, collection, store, source, workers=workers)
            (output / "pilot" / f"{source}__gate_verdict.json").write_text(
                json.dumps({"verdict": seen.get(source), "recorded_action": r["action"]})
            )
            print(json.dumps({"source": source, "action": r["action"]}))
    print(json.dumps(summary(output), indent=2))


if __name__ == "__main__":
    main()
