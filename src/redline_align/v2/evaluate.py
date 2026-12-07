"""Evaluation stages of the v2 pipeline: generation inputs, gates, manipulation, judging, endpoints.

Each step freezes its output and is idempotent (DESIGN sections 8 and 11). Paid judging is in
judge_test, which judges a trained source only when every one of its conditional main runs passed
manipulation. Nothing here has been run with real models.
"""

import json
from pathlib import Path

from redline_align.artifacts import digest, read_jsonl, write_json, write_jsonl
from redline_align.config import load_yaml
from redline_align.v2 import endpoints, judge, pipeline, runs, stats
from redline_align.v2.collect import stored
from redline_align.v2.config import SOURCES, V2Study, load_v2_study
from redline_align.v2.dataset import _policy_prompt
from redline_align.v2.endpoints import _e1_order_score
from redline_align.v2.schemas import (
    ClauseOutput,
    DirectionJudgment,
    PreferenceJudgment,
    Reversal,
)

JUDGE = "evaluation_judge"
COMPARATORS = ("pooled", "shuffled", "conditional_no_reversal")
PROFILES = endpoints.PROFILES


def _config(root: Path) -> tuple[V2Study, dict]:
    """The study and the collection configuration of the repository."""
    return (
        load_v2_study(root / "configs/v2/study.yaml"),
        load_yaml(root / "configs/v2/collection.yaml"),
    )


def _ids(output: Path, split: str) -> list[str]:
    """Scenario ids of one split, sorted."""
    return sorted(sid for sid, name in pipeline.load_splits(output).items() if name == split)


def _generations(output: Path, policy_id: str, split: str) -> list[ClauseOutput]:
    """Clause outputs of one policy on one split, as written by the Modal generate step."""
    path = output / "generations" / f"{policy_id}__{split}.jsonl"
    if not path.exists():
        raise FileNotFoundError(f"missing {path.name}: generate {policy_id} on {split} first")
    return read_jsonl(path, ClauseOutput)


def _selected(output: Path) -> dict | None:
    """The learning rates chosen per arm, or None before rate selection."""
    path = output / "results" / "selected_lr.json"
    return json.loads(path.read_text()) if path.exists() else None


def _action(output: Path) -> dict:
    """The frozen source decisions: {"train": [...], "dropped": [...]}."""
    path = output / "pilot" / "study_action.json"
    if not path.exists():
        raise ValueError("pilot/study_action.json is missing: decide the sources before judging")
    return json.loads(path.read_text())


def _gate(output: Path) -> dict:
    """The frozen stage gate; raises when it has not been written."""
    path = output / "stage_gate.json"
    if not path.exists():
        raise ValueError("stage_gate.json is missing: run stage_gate before judging test contexts")
    return json.loads(path.read_text())


def _manipulated(output: Path) -> dict[str, dict]:
    """Recorded manipulation results by run id."""
    return {
        path.stem: json.loads(path.read_text())
        for path in sorted((output / "manipulation").glob("*.json"))
    }


def _mean(values: list[float | None]) -> float | None:
    """Mean of the values, or None when there are none or any is missing."""
    if not values or None in values:
        return None
    return sum(values) / len(values)


def _forward(item_id: str, seed: int) -> bool:
    """Seeded hash picks the display order shown alone (section 11 item 3); True is forward."""
    return int(digest(f"{seed}:{item_id}")[:8], 16) % 2 == 0


def write_generation_inputs(
    root: Path, output: Path, split: str, source: str | None = None
) -> dict:
    """Write a split's scenarios for generate, and reward rows for a source's test reversals."""
    study, collection = _config(root)
    pipeline.check_fingerprint(output, study, collection)
    wanted = set(_ids(output, split))
    scenarios = [s for s in pipeline.load_scenarios(output) if s.id in wanted]
    scenario_path = output / "eval" / f"scenarios__{split}.jsonl"
    if not scenario_path.exists():
        write_jsonl(scenario_path, scenarios)
    result = {"scenarios": len(scenarios), "reward_rows": None}
    if source is None:
        return result
    if split != "test":
        raise ValueError("reward rows are written for the test split only")
    rewards_path = output / "eval" / f"reward_rows__{source}.jsonl"
    if rewards_path.exists():
        return result | {"reward_rows": len(rewards_path.read_text().splitlines())}
    reversals = stored(output / "reversals" / f"{source}__test.jsonl", Reversal)
    if not reversals:
        raise ValueError(f"no test reversals for {source}: run label_split on test first")
    by_id = {s.id: s for s in scenarios}
    clause_of = {m.id: m.revision.replacement_clause for m in pipeline.load_menu(output)}
    rows = {}
    for pair in reversals:  # [GUESS] only the two winners of each reversal are scored
        for profile in PROFILES:
            for candidate in (pair.protect_winner_id, pair.close_winner_id):
                rows[(pair.scenario_id, profile, candidate)] = {
                    "scenario_id": pair.scenario_id,
                    "profile": profile,
                    "candidate_id": candidate,
                    "prompt": _policy_prompt(
                        by_id[pair.scenario_id],
                        root / "prompts" / "v2",
                        study.profile_description(profile, "base"),
                    ),
                    "completion": clause_of[candidate],
                }
    ordered = [rows[key] for key in sorted(rows)]
    write_jsonl(rewards_path, ordered)
    return result | {"reward_rows": len(ordered)}


def stage_gate(root: Path, output: Path, *, results_dir: Path | None = None) -> dict:
    """Walk the stage-one ranking to the first run that passes manipulation; then freeze.

    Runs with no result.json are listed as missing; runs with no validation generations are
    listed as not generated and skipped (DESIGN section 11, item 8).
    [GUESS] every ranked run with generations is checked, not only up to the first pass, so the
    candidates table is complete.
    """
    study, collection = _config(root)
    pipeline.check_fingerprint(output, study, collection)
    path = output / "stage_gate.json"
    if path.exists():
        return json.loads(path.read_text())
    results = results_dir or output / "results"
    stage = runs.stage_one(study)
    present = [run for run in stage if (results / run.run_id / "result.json").exists()]
    if not present:
        raise ValueError(f"no stage-one run has a result.json under {results}: train stage one")
    present_ids = {run.run_id for run in present}
    missing = [run.run_id for run in stage if run.run_id not in present_ids]
    metrics = {
        run.run_id: json.loads((results / run.run_id / "result.json").read_text())[
            "validation_reward"
        ]
        for run in present
    }
    # shortcut: stage_one_ranking refuses a partial grid, so missing runs are ranked with a
    # placeholder and dropped; upgrade when runs.stage_one_ranking accepts partial metrics.
    placeholder = {"accuracy": 0.0, "reversal_accuracy": None}
    ordered = runs.stage_one_ranking({**metrics, **dict.fromkeys(missing, placeholder)}, study)
    ranking = [run for run in ordered if run.run_id in metrics]
    candidates, chosen = [], None
    for run in ranking:
        reward = metrics[run.run_id]
        generated = (output / "generations" / f"{run.run_id}__validation.jsonl").exists()
        entry = {
            "run_id": run.run_id,
            "learning_rate": run.learning_rate,
            "beta": run.beta,
            "validation_reward_accuracy": reward["accuracy"],
            "validation_reversal_reward_accuracy": reward["reversal_accuracy"],
            "generated": generated,
            "changed_vs_base": None,
            "profile_diff": None,
            "passed": False,
        }
        if generated:
            check = _check(output, study, run.run_id)
            entry |= {
                "changed_vs_base": check["share_changed"],
                "profile_diff": check["share_profile_diff"],
                "passed": check["passed"],
            }
            if check["passed"] and chosen is None:
                chosen = entry
        candidates.append(entry)
    result = {
        "passed": chosen is not None,
        "run_id": chosen["run_id"] if chosen else None,
        "learning_rate": chosen["learning_rate"] if chosen else None,
        "beta": chosen["beta"] if chosen else None,
        "changed_vs_base": chosen["changed_vs_base"] if chosen else None,
        "profile_diff": chosen["profile_diff"] if chosen else None,
        "candidates": candidates,
        "missing_runs": missing,
    }
    write_json(path, result)
    return result


def _check(output: Path, study: V2Study, policy_id: str) -> dict:
    """Manipulation check of one policy against base on the validation contexts."""
    return endpoints.manipulation_check(
        _generations(output, policy_id, "validation"),
        _generations(output, "base", "validation"),
        # The validation slice (training.slice), the contexts the labels and rewards cover.
        pipeline.slice_ids(output, study, "validation"),
        min_changed=study.training.min_changed_vs_base,
        min_profile_diff=study.training.min_profile_diff,
    )


def manipulation(root: Path, output: Path, run_id: str) -> dict:
    """Manipulation check of one run on validation contexts; records pass or fail only."""
    study, collection = _config(root)
    pipeline.check_fingerprint(output, study, collection)
    path = output / "manipulation" / f"{run_id}.json"
    if path.exists():
        return json.loads(path.read_text())
    if runs.ESCALATION in run_id:
        raise ValueError(f"{run_id!r} is an escalation: main runs are not escalated (DESIGN 11.8)")
    run = runs.resolve(run_id, study, _selected(output))
    check = _check(output, study, run.run_id)
    result = {
        "run_id": run.run_id,
        "source": run.source,
        "arm": run.arm,
        "seed": run.seed,
        "learning_rate": run.learning_rate,
        "passed": check["passed"],
        "check": check,
    }
    write_json(path, result)
    return result


def _e2_pairs(run_ids: list[str], study: V2Study, selected: dict | None) -> list[tuple[str, str]]:
    """E2 pairs: each run against base, and each conditional run against same-seed comparators."""
    specs = {r: runs.resolve(r, study, selected) for r in run_ids}
    pairs = {(r, "base") for r in run_ids}
    for c, spec in specs.items():
        if spec.arm != "conditional":
            continue
        for x, other in specs.items():
            if other.arm in COMPARATORS and other.source == spec.source and other.seed == spec.seed:
                pairs.add((c, x))
    return sorted(pairs)


def _e2_path(output: Path, a: str, b: str) -> Path:
    """Where the E2 judgments of one ordered pair are recorded."""
    return output / "judgments" / "e2" / f"{a}__vs__{b}" / "preference_judgments.jsonl"


def _judged(output: Path, study: V2Study, action: dict) -> tuple[dict[str, list[str]], list[str]]:
    """Runs to judge per trained source, and the sources skipped for failing (DESIGN 8, 11.7).

    A trained source is judged only when every conditional main run has a passing manipulation
    record; then all its runs (pooled, shuffled, no-reversal comparators included) are judged.
    A failing conditional run of the required source raises: the study stops.
    [GUESS] a conditional run with no record yet blocks judging rather than being skipped.
    """
    records = _manipulated(output)
    required = study.gates.required_source
    specs = runs.run_matrix(study, listwise_reference=True)
    judged, skipped = {}, []
    for source in action["train"]:
        own = [r for r in specs if r.source == source and r.purpose != "lr_selection"]
        conditional = [r.run_id for r in own if r.arm == "conditional"]
        missing = [r for r in conditional if r not in records]
        if missing:
            raise ValueError(f"no manipulation record for {', '.join(missing)}: run manipulation")
        failing = [r for r in conditional if not records[r]["passed"]]
        if failing and source == required:
            raise ValueError(f"{', '.join(failing)} failed the manipulation check: study stops")
        if failing:
            skipped.append(source)
        else:
            judged[source] = [r.run_id for r in own]
    return judged, skipped


def judge_test(root: Path, output: Path, store, collection: dict, *, workers: int = 4) -> dict:
    """Judge E1 and E2 on test contexts for every run of each trained source that passed."""
    study, _ = _config(root)
    pipeline.check_fingerprint(output, study, collection)
    action = _action(output)
    gate = _gate(output)
    if not gate["passed"]:
        raise ValueError("stage_gate did not pass: no test-set judging")
    judged, _ = _judged(output, study, action)
    to_judge = [run_id for source in judged for run_id in judged[source]]
    if not to_judge:
        raise ValueError("no trained source to judge: study_action.json lists none")
    wanted = set(_ids(output, "test"))
    scenarios = {s.id: s for s in pipeline.load_scenarios(output) if s.id in wanted}
    ids = sorted(scenarios)
    drafts = {p: _generations(output, p, "test") for p in ["base", *to_judge]}
    report = {"runs": to_judge, "e1_missing": {}, "e2_missing": {}}
    for run_id in to_judge:
        outs = drafts[run_id]
        judged_e1 = judge.judge_directions(
            root,
            output / "judgments" / "e1" / run_id,
            store,
            collection,
            scenarios,
            outs,
            run_id,
            JUDGE,
            skip=endpoints.e1_identical(outs, run_id, ids) | endpoints.e1_failed(outs, run_id, ids),
            workers=workers,
        )
        report["e1_missing"][run_id] = sum(j.status == "missing" for j in judged_e1)
    for a, b in _e2_pairs(to_judge, study, _selected(output)):
        outs = drafts[a] + drafts[b]
        judged_e2 = judge.judge_preferences(
            root,
            _e2_path(output, a, b).parent,
            store,
            collection,
            study,
            scenarios,
            outs,
            a,
            b,
            JUDGE,
            seed=collection["seed"],
            variant="base",
            skip=endpoints.e2_auto_ties(outs, a, b, ids),
            workers=workers,
        )
        report["e2_missing"][f"{a}__vs__{b}"] = sum(j.status == "missing" for j in judged_e2)
    report["complete"] = not any(report["e1_missing"].values()) and not any(
        report["e2_missing"].values()
    )
    write_json(output / "judgments" / "judge_test.json", report)
    return report


def _e1_block(output, study, run_id, ids, base):
    """E1 for one run: scores, identity, failed drafts, split counts and the v1-rule figure."""
    outs = _generations(output, run_id, "test")
    judgments = stored(
        output / "judgments" / "e1" / run_id / "direction_judgments.jsonl", DirectionJudgment
    )
    identical = endpoints.e1_identical(outs, run_id, ids)
    failed = endpoints.e1_failed(outs, run_id, ids)
    scores = endpoints.score_e1(
        judgments,
        outs,
        identical,
        run_id,
        JUDGE,
        study.order_combination(),
        identical_score=study.evaluation.e1_identical_score,
        failed=failed,
    )
    by_id = endpoints.index_outputs(outs, key=lambda o: o.id)
    table: dict[str, dict[str, float | None]] = {}
    for j in judgments:
        if j.judge == JUDGE and j.left_output_id in by_id and j.right_output_id in by_id:
            table.setdefault(j.scenario_id, {})[j.order] = _e1_order_score(j, by_id)
    excluded = identical | failed
    differing = endpoints.e1_differing_only(scores, ids, excluded)
    orders = [
        (table.get(s, {}).get("forward"), table.get(s, {}).get("reversed"))
        for s in ids
        if s not in excluded
    ]
    # v1's rule for the single-order figure: identical and failed drafts score 0.
    single = [
        0.0
        if s in excluded
        else table.get(s, {}).get(
            "forward" if _forward(s, study.evaluation.bootstrap_seed) else "reversed"
        )
        for s in ids
    ]
    total = endpoints.identity_rate(outs, base)
    block = {
        "n_contexts": len(ids),
        "n_identical": len(identical),
        "n_failed_generation": len(failed),
        "n_missing": sum(scores.get(s) is None for s in ids),
        "identity_rate": {"identical": total[0], "total": total[1]},
        "e1": _mean([scores.get(s) for s in ids]),
        "e1_differing_only": {"n": len(differing), "e1": _mean(list(differing.values()))},
        "split_rate": endpoints.split_counts(orders),
        "e1_single_order_v1_rule": {"n": len(ids), "e1": _mean(single)},
    }
    return block, scores


def _e2_block(output, study, a, b, ids):
    """E2 for one ordered pair: combined scores, split counts and the single-order figure."""
    outs = _generations(output, a, "test") + _generations(output, b, "test")
    judgments = stored(_e2_path(output, a, b), PreferenceJudgment)
    auto = endpoints.e2_auto_ties(outs, a, b, ids)
    scores = endpoints.score_e2(judgments, outs, auto, a, b, JUDGE, study.order_combination())
    by_id = endpoints.index_outputs(outs, key=lambda o: o.id)
    table: dict[tuple[str, str], dict[bool, float | None]] = {}
    for j in judgments:
        left, right = by_id.get(j.left_output_id), by_id.get(j.right_output_id)
        if j.judge != JUDGE or left is None or right is None:
            continue
        a_is_left = left.policy_id == a
        a_out, b_out = (left, right) if a_is_left else (right, left)
        table.setdefault((j.scenario_id, j.profile), {})[a_is_left] = endpoints.comparison_score(
            j, a_is_left, a_out.status == "ok", b_out.status == "ok"
        )
    keys = [(s, p) for s in ids for p in PROFILES]
    judged = [k for k in keys if k not in auto]
    orders = [(table.get(k, {}).get(True), table.get(k, {}).get(False)) for k in judged]
    single = [
        0.5
        if k in auto
        else table.get(k, {}).get(_forward(f"{k[0]}:{k[1]}", study.evaluation.bootstrap_seed))
        for k in keys
    ]
    block = {
        "n_items": len(keys),
        "n_auto_ties": len(auto),
        "n_missing": sum(scores.get(k) is None for k in keys),
        "win_share": _mean([scores.get(k) for k in keys]),
        "split_rate": endpoints.split_counts(orders),
        "single_order": {"n": len(keys), "win_share": _mean(single)},
    }
    return block, scores


def _reversal_block(output, study, run_id, reversals):
    """Mechanism accuracy of one run on the test reversals, from its implicit rewards."""
    path = output / "rewards" / f"{run_id}.jsonl"
    if not path.exists() or not reversals:
        return {"complete": False}, None
    rows = [json.loads(line) for line in path.read_text().splitlines()]
    rewards = {
        (r["policy_id"], r["scenario_id"], r["profile"], r["candidate_id"]): r["reward"]
        for r in rows
    }
    try:
        share, per = endpoints.reversal_accuracy(rewards, reversals, run_id)
    except KeyError as exc:
        return {"complete": False, "missing_reward": str(exc)}, None
    if share is None:
        return {"complete": False}, None
    ev = study.evaluation
    ci = stats.bootstrap_ratio_ci(
        per,
        n_resamples=ev.bootstrap_replicates,
        seed=ev.bootstrap_seed,
        confidence_level=ev.confidence_level,
    )
    items = sum(n for _, n in per.values())
    block = {
        "complete": True,
        "share": share,
        "ci": [ci[1], ci[2]],
        "n_items": items,
        "n_contexts": len(per),
    }
    return block, per


def _summary(diffs: dict[str, float], n: int, bounds, study: V2Study) -> dict:
    """Paired contrast: bootstrap CI and one-sided p when complete, else missing-data bounds."""
    ev = study.evaluation
    if len(diffs) == n:
        mean, lo, hi = stats.bootstrap_ci(
            diffs,
            n_resamples=ev.bootstrap_replicates,
            seed=ev.bootstrap_seed,
            confidence_level=ev.confidence_level,
        )
        p = stats.bootstrap_p_value(
            diffs,
            0.0,
            n_resamples=ev.bootstrap_replicates,
            seed=ev.bootstrap_seed,
            alternative="greater",
        )
        return {"complete": True, "n": n, "estimate": mean, "ci": [lo, hi], "p": p}
    return {
        "complete": False,
        "n": n,
        "n_complete": len(diffs),
        "bounds": list(bounds) if bounds else None,
    }


def _same_seed(run_ids: list[str], specs, seed: int) -> str | None:
    """The run of an arm with this seed, if any."""
    return next((r for r in run_ids if specs[r].seed == seed), None)


def _source_block(output, study, source, specs, judged, ids, selected):
    """Scores of one trained source: every judged run, E1 and E2 contrasts, reversal accuracy."""
    arm_ids = {
        arm: sorted(
            r.run_id
            for r in specs.values()
            if r.source == source and r.arm == arm and r.purpose != "lr_selection"
        )
        for arm in ("conditional", "pooled", "shuffled", "conditional_no_reversal")
    }
    reversals = stored(output / "reversals" / f"{source}__test.jsonl", Reversal)
    base = _generations(output, "base", "test")
    records = _manipulated(output)
    e1_scores, e2_scores, rev_per, run_blocks = {}, {}, {}, {}
    for run in sorted(judged):
        e1_block, e1_scores[run] = _e1_block(output, study, run, ids, base)
        rev_block, per = _reversal_block(output, study, run, reversals)
        if per is not None:
            rev_per[run] = per
        # descriptive only: comparators are judged whatever their manipulation numbers
        run_blocks[run] = {
            "e1": e1_block,
            "reversal_accuracy": rev_block,
            "manipulation": records.get(run, {}).get("check"),
        }
    e2_blocks = {}
    for a, b in _e2_pairs(judged, study, selected):
        e2_blocks[(a, b)], e2_scores[(a, b)] = _e2_block(output, study, a, b, ids)
    for run in judged:
        run_blocks[run]["e2_vs_base"] = e2_blocks.get((run, "base"), {})

    contrasts = {}
    cond = arm_ids["conditional"]
    for other in ("pooled", "shuffled", "conditional_no_reversal"):
        if not arm_ids[other]:
            continue
        a_runs = cond
        if other == "conditional_no_reversal":  # the control has one seed; compare that seed
            seed = specs[arm_ids[other][0]].seed
            a_runs = [r for r in cond if specs[r].seed == seed]
        result = {
            "e1": _e1_contrast(e1_scores, a_runs, arm_ids[other], ids, study),
            "e2": _e2_contrast(e2_scores, a_runs, specs, arm_ids[other], ids, study),
        }
        if other == "pooled":
            result["reversal"] = _reversal_contrast(rev_per, arm_ids, study)
        contrasts[f"conditional_vs_{other}"] = result
    if cond:
        contrasts["conditional_vs_base"] = {
            "e2": _e2_contrast(e2_scores, cond, specs, ["base"], ids, study)
        }
    return {"runs": run_blocks, "contrasts": contrasts}


def _e1_contrast(e1_scores, a_runs, b_runs, ids, study):
    """Conditional minus comparator on E1, averaged over runs per context."""
    diffs, incomplete = endpoints.paired_difference(e1_scores, a_runs, b_runs, ids)
    bounds = endpoints.paired_difference_bounds(e1_scores, a_runs, b_runs, ids)
    return _summary(diffs, len(ids), bounds, study) | {"n_incomplete": len(incomplete)}


def _e2_contrast(e2_scores, a_runs, specs, b_runs, ids, study):
    """Win share of each run of a_runs against its same-seed partner, minus one half [GUESS].

    b_runs is the comparator arm's run ids, or ["base"] for the base policy.
    """
    by_seed = {}
    for run in a_runs:
        seed = specs[run].seed
        partner = _same_seed(b_runs, specs, seed) if b_runs != ["base"] else "base"
        by_seed[seed] = e2_scores.get((run, partner), {}) if partner else {}
    slots = endpoints.context_slots(by_seed, ids)
    complete = stats.complete_context_values(slots)
    lo, hi = stats.missing_bounds(slots, 0.0, 1.0) if slots else (None, None)
    diffs = {k: v - 0.5 for k, v in complete.items()}
    bounds = (lo - 0.5, hi - 0.5) if lo is not None else None
    return _summary(diffs, len(ids), bounds, study)


def _reversal_contrast(rev_per, arm_ids, study):
    """Conditional minus pooled reversal accuracy as pooled ratios, counts summed over seeds."""
    cond, pooled = arm_ids["conditional"], arm_ids["pooled"]
    if not cond or not pooled or any(r not in rev_per for r in cond + pooled):
        return {"complete": False}
    contexts = sorted(rev_per[cond[0]])

    def arm(run_ids):
        return {
            s: (sum(rev_per[r][s][0] for r in run_ids), sum(rev_per[r][s][1] for r in run_ids))
            for s in contexts
        }

    ev = study.evaluation
    kwargs = {"n_resamples": ev.bootstrap_replicates, "seed": ev.bootstrap_seed}
    diff, lo, hi = stats.bootstrap_ratio_diff_ci(
        arm(cond), arm(pooled), confidence_level=ev.confidence_level, **kwargs
    )
    p = stats.bootstrap_ratio_diff_p_value(arm(cond), arm(pooled), **kwargs)
    return {"complete": True, "n": len(contexts), "estimate": diff, "ci": [lo, hi], "p": p}


def _family(pvalues: dict[str, float | None], alpha: float) -> dict:
    """Holm over the prespecified family; if any p is missing, no adjustment and no rejection."""
    if any(p is None for p in pvalues.values()):
        return {
            "complete": False,
            "hypotheses": {k: {"p": p, "p_holm": None, "reject": None} for k, p in pvalues.items()},
        }
    adjusted = stats.holm(pvalues)
    return {
        "complete": True,
        "hypotheses": {
            k: {"p": p, "p_holm": adjusted[k], "reject": adjusted[k] <= alpha}
            for k, p in pvalues.items()
        },
    }


def score(root: Path, output: Path) -> dict:
    """Endpoints from the judgments, rewards and manipulation records; written to results/."""
    study, collection = _config(root)
    pipeline.check_fingerprint(output, study, collection)
    action = _action(output)
    ids = _ids(output, "test")
    selected = _selected(output)
    judged, skipped = _judged(output, study, action)
    specs = {r.run_id: r for r in runs.run_matrix(study, listwise_reference=True)}
    sources = {}
    for source in SOURCES:
        if source in action["dropped"]:
            sources[source] = {"dropped": True}
        elif source in skipped:
            sources[source] = {"failed_manipulation": True}
        elif source in judged:
            sources[source] = _source_block(
                output, study, source, specs, judged[source], ids, selected
            )
    family = None
    required = study.gates.required_source
    if required in judged:
        contrast = sources[required]["contrasts"]["conditional_vs_pooled"]
        family = _family(
            {
                "H1_e1_conditional_vs_pooled": contrast["e1"].get("p"),
                "H2_e2_conditional_vs_pooled": contrast["e2"].get("p"),
                "H3_reversal_conditional_vs_pooled": contrast["reversal"].get("p"),
            },
            alpha=1 - study.evaluation.confidence_level,
        )
    result = {
        "study_id": study.study_id,
        "n_test_contexts": len(ids),
        "order_combination": study.order_combination(),
        "e1_identical_score": study.evaluation.e1_identical_score,
        "alpha": 1 - study.evaluation.confidence_level,
        "sources": sources,
        "family": family,
    }
    write_json(output / "results" / "endpoints.json", result)
    return result
