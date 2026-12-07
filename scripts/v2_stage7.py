"""Stage 7: self-selected drafts from the base model (train contexts only).

    .venv/bin/python scripts/v2_stage7.py prompts --output runs/v2-stage7
    # sample on Modal: scripts/v2_redlinebench_modal.py \
    #   --prompts runs/v2-stage7/prompts__sample.jsonl
    #   --policy base --adapter NONE --out-dir /stage7/samples --profiles c0,c1,...
    STAGE_CAP=15 WORKERS=3 .venv/bin/python scripts/v2_stage7.py select --output runs/v2-stage7
    .venv-train/bin/python scripts/v2_stage7.py bundles --output runs/v2-stage7 --tokenizer PATH
    .venv/bin/python scripts/v2_stage7.py heldout --output runs/v2-heldout-B

prompts: per train context and profile one 'sample' row: 8 drafts, temperature 0.9, top_p 0.95,
max_new_tokens 768, seeded. Rows are grouped into chunks (field 'profile' = c<k>) so the generator
runs one container per chunk; the real profile is in 'prompt_profile'.
select: per context, pool the drafts of both prompts (truncated and exact duplicates dropped,
whitespace collapsed); one gpt-6.1-sol call (prompts/v2/self_rank.jinja) ranks them from most to
least protective and flags unusable ones; PROTECT picks = ranks 1-2, CLOSE picks = the two lowest
unflagged; kept when the validation direction prompt prefers rank 1 over the lowest in both orders.
bundles: SFT rows (Protect prompt -> PROTECT picks, Close -> CLOSE picks) and DPO rows (pick 1 vs
pick 1 and pick 2 vs pick 2, both profiles); runs s7_sft_lo, s7_sft_mid, s7_dpo_lo, s7_rpo_lo.
heldout: accepted scenarios not among the 240 in use, minus near-duplicates of used ones.
"""

import argparse
import json
import os
import random
import re
import statistics
import sys
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
os.environ.setdefault("STAGE_CAP", "15")

from redline_align.artifacts import digest, read_jsonl, write_json, write_jsonl  # noqa: E402
from redline_align.config import load_yaml  # noqa: E402
from redline_align.prompts import context_payload, render_prompt  # noqa: E402
from redline_align.schemas import Record, Revision, Scenario, Text  # noqa: E402
from redline_align.v2 import pipeline  # noqa: E402
from redline_align.v2.config import load_v2_study  # noqa: E402
from redline_align.v2.dataset import _policy_prompt  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
SOURCE_RUN = ROOT / "runs/v2"
CHUNKS = 10
VARIANT = os.environ.get("S7_VARIANT", "")  # "b": ignore GPT's unusable flags when picking
PICK = "s7bpick" if VARIANT == "b" else "picks"
PICKS_FILE = "stage7b_picks.json" if VARIANT == "b" else "stage7_picks.json"


def write_prompts(output: Path) -> dict:
    study = load_v2_study(ROOT / "configs/v2/study.yaml")
    ids = pipeline.slice_ids(SOURCE_RUN, study, "train")
    scenarios = {s.id: s for s in pipeline.load_scenarios(SOURCE_RUN)}
    rows = []
    for n, sid in enumerate(sorted(ids)):
        for profile in ("protect", "close"):
            rows.append(
                {
                    "id": f"{sid}__{profile}",
                    "kind": "sample",
                    "scenario_id": sid,
                    "prompt_profile": profile,
                    "profile": f"c{n % CHUNKS}",
                    "n_samples": 8,
                    "temperature": 0.9,
                    "top_p": 0.95,
                    "max_new_tokens": 768,
                    "seed": int(digest([20261206, sid, profile])[:8], 16),
                    "messages": _policy_prompt(
                        scenarios[sid],
                        ROOT / "prompts" / "v2",
                        study.profile_description(profile, "base"),
                    ),
                }
            )
    output.mkdir(parents=True, exist_ok=True)
    write_jsonl(output / "prompts__sample.jsonl", rows)
    return {"contexts": len(ids), "rows": len(rows), "drafts": 8 * len(rows), "chunks": CHUNKS}


class Ranking(Record):
    ranking: list[Text]
    flagged: list[Text]
    evidence: Text


def squash(text: str) -> str:
    return re.sub(r"\s+", " ", text).strip()


def load_samples(output: Path) -> dict:
    """scenario -> list of {id, text, prompt_profile}; truncated and duplicates dropped."""
    pools, stats = {}, Counter()
    for path in sorted((output / "samples").glob("c*.jsonl")):
        for line in path.read_text().splitlines():
            if not line.strip():
                continue
            item = json.loads(line)
            sid, rest = item["id"].split("__", 1)
            profile = rest.split("__")[0]
            stats["drafts"] += 1
            if item.get("truncated") or not item["text"].strip():
                stats["truncated_or_empty"] += 1
                continue
            pool = pools.setdefault(sid, [])
            text = item["text"].strip()
            if squash(text) in {squash(d["text"]) for d in pool}:
                stats["duplicate"] += 1
                continue
            pool.append({"id": item["id"], "text": text, "prompt_profile": profile})
    return pools, stats


def select(output: Path, workers: int) -> dict:
    import v2_stage1_driver as driver

    from redline_align.v2 import collect, judge
    from redline_align.v2.collect import stored
    from redline_align.v2.schemas import ClauseOutput, DirectionJudgment

    for name in ("scenarios.jsonl", "splits.json", "menu.jsonl"):
        if not (output / name).exists():
            (output / name).write_text((SOURCE_RUN / name).read_text())
    collection = load_yaml(ROOT / "configs/v2/collection.yaml")
    collection["parameters"]["training_judge"] = {
        **collection["parameters"]["training_judge"],
        "max_tokens": 6144,
    }
    store = driver.cli._store(ROOT, output, collection, "stage7")
    pools, stats = load_samples(output)
    scenarios = {s.id: s for s in pipeline.load_scenarios(output)}
    failed = {}

    def rank(sid):
        pool = list(pools[sid])
        random.Random(digest([20261206, sid])).shuffle(pool)
        labels = {f"D{k + 1:02d}": d for k, d in enumerate(pool)}
        rid = f"{sid}-self-rank"
        result = collect.request_ok(
            store,
            rid,
            "training_judge",
            Ranking,
            render_prompt(
                ROOT / "prompts" / "v2",
                "self_rank.jinja",
                context=context_payload(scenarios[sid]),
                clauses=[{"id": k, "clause": d["text"]} for k, d in labels.items()],
            ),
            {},
            collect.request_seed(collection, rid),
            max_attempts=8,
            accept=lambda rec, ids=set(labels): (
                set(rec["ranking"]) == ids
                and len(rec["ranking"]) == len(ids)
                and set(rec["flagged"]) <= ids
            ),
        )
        if result is None:
            failed[sid] = "ranking_failed"
            return None
        rec = result["record"]
        ok = [k for k in rec["ranking"] if VARIANT == "b" or k not in set(rec["flagged"])]
        if len(ok) < 4:
            failed[sid] = "fewer_than_4_usable"
            return None
        return {
            "scenario_id": sid,
            "protect": [labels[k] for k in ok[:2]],
            "close": [labels[k] for k in ok[-1:-3:-1]],
            "n_pool": len(pool),
            "n_flagged": len(rec["flagged"]),
            "flagged_picks": sum(k in set(rec["flagged"]) for k in ok[:2] + ok[-1:-3:-1]),
        }

    with ThreadPoolExecutor(max_workers=workers) as pool:
        picks = [p for p in pool.map(rank, sorted(pools)) if p]
    outs = []
    for p in picks:
        for profile, draft in (("protect", p["protect"][0]), ("close", p["close"][0])):
            outs.append(
                ClauseOutput(
                    id=draft["id"],
                    scenario_id=p["scenario_id"],
                    profile=profile,
                    policy_id=PICK,
                    seed=None,
                    clause=draft["text"],
                    raw_text=draft["text"],
                    status="ok",
                )
            )
    judge.judge_directions(
        ROOT,
        output / "judgments" / PICK,
        store,
        collection,
        {p["scenario_id"]: scenarios[p["scenario_id"]] for p in picks},
        outs,
        PICK,
        "training_judge",
        skip=set(),
        workers=workers,
    )
    js = stored(output / "judgments" / PICK / "direction_judgments.jsonl", DirectionJudgment)
    side = {o.id: o.profile for o in outs}
    verdict = {}
    for j in js:
        if j.status == "ok":
            win = (
                "tie"
                if j.verdict == "tie"
                else side[j.left_output_id if j.verdict == "left" else j.right_output_id]
            )
            verdict.setdefault(j.scenario_id, {})[j.order] = win
    kept, reasons = [], Counter(failed.values())
    for p in picks:
        v = verdict.get(p["scenario_id"], {})
        if len(v) == 2 and set(v.values()) == {"protect"}:
            kept.append(p)
        else:
            reasons["direction_not_confirmed_both_orders"] += 1
    reasons["no_drafts"] = 100 - len(pools)
    protect_from_protect = [d["prompt_profile"] == "protect" for p in kept for d in p["protect"]]
    close_from_close = [d["prompt_profile"] == "close" for p in kept for d in p["close"]]
    budget = driver.summary(output)
    report = {
        "sampling": dict(stats),
        "contexts_with_pool": len(pools),
        "kept": len(kept),
        "drop_reasons": dict(reasons),
        "mean_chars": {
            "protect": round(statistics.mean(len(d["text"]) for p in kept for d in p["protect"]))
            if kept
            else None,
            "close": round(statistics.mean(len(d["text"]) for p in kept for d in p["close"]))
            if kept
            else None,
        },
        "share_protect_picks_from_protect_prompt": round(
            sum(protect_from_protect) / len(protect_from_protect), 3
        )
        if kept
        else None,
        "share_close_picks_from_close_prompt": round(
            sum(close_from_close) / len(close_from_close), 3
        )
        if kept
        else None,
        "openrouter_cost_usd": round(budget["reported_cost_usd"], 4),
        "kept_picks_with_gpt_flag": sum(p.get("flagged_picks", 0) for p in kept),
        "picks": kept,
    }
    write_json(output / PICKS_FILE, report)
    return report


RUNS7 = {
    "s7_sft_lo": ("sft", 2e-5, 0.03, {"objective": "sft", "num_train_epochs": 2}),
    "s7_sft_mid": ("sft", 5e-5, 0.03, {"objective": "sft", "num_train_epochs": 2}),
    "s7_dpo_lo": ("dpo", 2e-5, 0.1, {"num_train_epochs": 2}),
    "s7_rpo_lo": ("dpo", 2e-5, 0.1, {"num_train_epochs": 2, "rpo_alpha": 1.0}),
}


RUNS7B = {
    "s7b_sft_mid": ("sft_b", 5e-5, 0.03, {"objective": "sft", "num_train_epochs": 3}),
    "s7b_dpo_lo": ("dpo_b", 2e-5, 0.1, {"num_train_epochs": 3}),
    "s7b_dpo_mid": ("dpo_b", 5e-5, 0.1, {"num_train_epochs": 3}),
}


def bundles(output: Path, tokenizer_path: str) -> dict:
    """Rows from the picks (clauses added to a Stage 7 menu) and one bundle per run."""

    from redline_align.v2.schemas import MenuCandidate, TrainingRow

    picks = json.loads((output / PICKS_FILE).read_text())["picks"]
    menu = read_jsonl(output / "menu.jsonl", MenuCandidate)
    have = {m.id for m in menu}
    prov = menu[0].provenance
    for p in picks:
        for d in p["protect"] + p["close"]:
            cid = f"s7-{d['id']}"
            if cid not in have:
                menu.append(
                    MenuCandidate(
                        id=cid,
                        scenario_id=p["scenario_id"],
                        revision=Revision(replacement_clause=d["text"], rationale="self-sample"),
                        strategy="protective",
                        generator="base_policy_sample",
                        provenance=prov,
                    )
                )
                have.add(cid)
    write_jsonl(output / "menu.jsonl", menu)

    def row(tag, sid, profile, chosen, rejected):
        pid = digest([tag, sid, profile, chosen, rejected])[:24]
        return TrainingRow(
            id=f"{tag}-{pid}",
            pair_id=f"{tag}-{pid}",
            scenario_id=sid,
            profile=profile,
            source="regime3_domain",
            variant="base",
            chosen_id=chosen,
            rejected_id=rejected,
            is_reversal=True,
        )

    sft, dpo = [], []
    for p in picks:
        sid = p["scenario_id"]
        pr = [f"s7-{d['id']}" for d in p["protect"]]
        cl = [f"s7-{d['id']}" for d in p["close"]]
        for k in range(2):
            sft.append(row("s7sft", sid, "protect", pr[k], cl[k]))
            sft.append(row("s7sft", sid, "close", cl[k], pr[k]))
            dpo.append(row("s7dpo", sid, "protect", pr[k], cl[k]))
            dpo.append(row("s7dpo", sid, "close", cl[k], pr[k]))
    (output / "rows").mkdir(exist_ok=True)
    suffix = "_b" if VARIANT == "b" else ""
    write_jsonl(output / "rows" / f"sft{suffix}.jsonl", sft)
    write_jsonl(output / "rows" / f"dpo{suffix}.jsonl", dpo)
    import v2_stage5

    v2_stage5.RUNS = RUNS7B if VARIANT == "b" else RUNS7
    bundle_dir = output / ("bundles_b" if VARIANT == "b" else "bundles")
    return {"sft_rows": len(sft), "dpo_rows": len(dpo), "contexts": len(picks)} | {
        "bundles": v2_stage5.export_bundles(output, tokenizer_path, bundle_dir)
    }


def heldout(output: Path) -> dict:
    """Accepted scenarios outside the 240, minus near-duplicates of used ones; prompts only."""
    from redline_align.data.splits import find_near_duplicates

    study = load_v2_study(ROOT / "configs/v2/study.yaml")
    used = pipeline.load_scenarios(SOURCE_RUN)
    spare = read_jsonl(SOURCE_RUN / "scenarios_unused.jsonl", Scenario)
    used_ids = {s.id for s in used}
    flags = find_near_duplicates([*spare, *used])
    near = {
        m["left"] if m["left"] not in used_ids else m["right"]
        for m in flags
        if (m["left"] in used_ids) != (m["right"] in used_ids)
    }
    keep = [s for s in spare if s.id not in near]
    rows = [
        {
            "id": f"{s.id}__{profile}",
            "kind": "plain",
            "scenario_id": s.id,
            "profile": profile,
            "max_new_tokens": 768,
            "messages": _policy_prompt(
                s, ROOT / "prompts" / "v2", study.profile_description(profile, "base")
            ),
        }
        for s in sorted(keep, key=lambda s: s.id)
        for profile in ("protect", "close")
    ]
    output.mkdir(parents=True, exist_ok=True)
    write_jsonl(output / "scenarios__heldoutB.jsonl", keep)
    write_jsonl(output / "prompts__heldoutB.jsonl", rows)
    return {
        "spare": len(spare),
        "near_duplicates_of_used": len(near),
        "heldout_B": len(keep),
        "per_family": dict(Counter(s.issue_family for s in keep)),
        "prompt_rows": len(rows),
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("step", choices=["prompts", "select", "bundles", "heldout"])
    parser.add_argument("--output", type=Path, default=Path("runs/v2-stage7"))
    parser.add_argument("--tokenizer", default="")
    args = parser.parse_args()
    output = ROOT / args.output
    if args.step == "prompts":
        result = write_prompts(output)
    elif args.step == "select":
        result = select(output, int(os.environ.get("WORKERS", "3")))
        result = {k: v for k, v in result.items() if k != "picks"}
    elif args.step == "bundles":
        result = bundles(output, args.tokenizer)
    else:
        result = heldout(output)
    print(json.dumps(result, indent=2, default=str))


if __name__ == "__main__":
    main()
