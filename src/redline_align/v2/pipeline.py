"""Stage functions over one v2 run directory, with pilot gates enforced (DESIGN sections 6-7)."""

import json
from pathlib import Path

from redline_align.artifacts import digest, read_jsonl, write_json, write_jsonl
from redline_align.schemas import Scenario
from redline_align.training.bundle import sha256
from redline_align.v2 import aggregate, bundle, collect, dataset, gates, labels, runs
from redline_align.v2.config import DIMENSIONS, REGIMES, SOURCES, V2Study, training_judge_roles
from redline_align.v2.schemas import (
    Aggregated,
    JudgeAssessment,
    MenuCandidate,
    PairLabel,
    Ranking,
    Reversal,
    TrainingRow,
)

# [GUESS] budget fields are the USD ceiling and the HTTP attempt bound; changing them keeps a run.
BUDGET_FIELDS = ("budget_usd", "max_http_attempts")
# Owner-approved diagnostic (DESIGN section 11.3): the median of the training judges on each
# score axis; validity keeps the regime's rule, which is max.
MEDIAN_RULE = {**dict.fromkeys(DIMENSIONS, "median"), "validity": "max"}


def check_fingerprint(output: Path, study: V2Study, collection: dict) -> None:
    """Refuse a run directory made under another data-determining configuration.

    The study's training block is left out: training settings are recorded in each bundle's
    manifest, and changing them must not orphan the collected data.
    """
    fingerprint = digest(
        {
            "study": {k: v for k, v in study.model_dump(mode="json").items() if k != "training"},
            "collection": {k: v for k, v in collection.items() if k not in BUDGET_FIELDS},
        }
    )
    path = output / "config_fingerprint.json"
    if not path.exists():
        write_json(path, {"sha256": fingerprint})
        return
    old = json.loads(path.read_text())["sha256"]
    if old != fingerprint:
        raise ValueError(
            f"{output} was made with config {old[:12]}, current is {fingerprint[:12]}: "
            "use a new run directory"
        )


def load_scenarios(output: Path) -> list[Scenario]:
    """Scenarios of the run, in the order they were written."""
    return read_jsonl(output / "scenarios.jsonl", Scenario)


def load_splits(output: Path) -> dict[str, str]:
    """Scenario id -> split name, as frozen by the collection stage."""
    return json.loads((output / "splits.json").read_text())


def load_menu(output: Path) -> list[MenuCandidate]:
    """Every menu candidate recorded so far."""
    return collect.stored(output / "menu.jsonl", MenuCandidate)


def load_assessments(output: Path) -> list[JudgeAssessment]:
    """Every judge assessment recorded so far."""
    return collect.stored(output / "assessments.jsonl", JudgeAssessment)


def load_rankings(output: Path) -> list[Ranking]:
    """Every listwise ranking recorded so far."""
    return collect.stored(output / "rankings.jsonl", Ranking)


def slice_ids(output: Path, study: V2Study, split: str) -> list[str]:
    """The split's scenario ids, cut to training.slice: the first ids per issue family in turn."""
    assignments = load_splits(output)
    scenarios = sorted(
        (s for s in load_scenarios(output) if assignments[s.id] == split), key=lambda s: s.id
    )
    limit = (study.training.slice or {}).get(split)
    if limit is None:
        return [s.id for s in scenarios]
    by_family: dict[str, list[str]] = {}
    for s in scenarios:
        by_family.setdefault(s.issue_family, []).append(s.id)
    return sorted(gates.deal_round_robin(by_family)[:limit])


def _stage_gate_passed(output: Path) -> bool:
    """True once stage_gate.json exists and passed; test-split scenarios are refused until then."""
    gate = _stage_gate(output)
    return gate is not None and gate["passed"]


def _refuse_test_split(output: Path, scenario_ids: list[str]) -> None:
    """Raise if any of these scenarios is in the test split before the stage gate has passed.

    [GUESS] rankings are labels too, so rank refuses test scenarios as grade does.
    """
    splits = load_splits(output)
    if not _stage_gate_passed(output) and any(splits.get(sid) == "test" for sid in scenario_ids):
        raise ValueError(
            "test-split scenarios are labelled and graded only after stage_gate passes"
        )


def _subset(output: Path, scenario_ids: list[str]) -> tuple[list[Scenario], list[MenuCandidate]]:
    """Scenarios and menu candidates of the given scenario ids."""
    wanted = set(scenario_ids)
    scenarios = [s for s in load_scenarios(output) if s.id in wanted]
    return scenarios, [m for m in load_menu(output) if m.scenario_id in wanted]


def _clause_of(output: Path) -> dict[str, str]:
    """Candidate id -> replacement clause for the whole menu."""
    return {m.id: m.revision.replacement_clause for m in load_menu(output)}


def aggregated(
    output: Path,
    study: V2Study,
    collection: dict,
    regime: str,
    pass_index: int,
    scenario_ids: list[str],
    *,
    rule: dict[str, str] | None = None,
) -> tuple[list[Aggregated], list[str]]:
    """Combine the training judges under one regime (or an explicit rule) for these scenarios."""
    _, menu = _subset(output, scenario_ids)
    known = {m.id for m in menu}
    judges = training_judge_roles(study, collection)
    # Grades by judges outside the current panel stay on disk (GLM, dropped 2026-12-05).
    assessments = [
        a
        for a in load_assessments(output)
        if a.assessment.candidate_id in known and a.judge in judges
    ]
    return aggregate.combine(
        assessments,
        study,
        regime,
        judges,
        [m.id for m in menu],
        {m.id: m.scenario_id for m in menu},
        pass_index,
        rule=rule,
    )


def _graded(
    output: Path,
    study: V2Study,
    collection: dict,
    regime: str,
    pass_index: int,
    scenario_ids: list[str],
    *,
    rule: dict[str, str] | None = None,
) -> list[Aggregated]:
    """Aggregated grades of one pass; raises while any candidate lacks a judge's grade."""
    found, incomplete = aggregated(
        output, study, collection, regime, pass_index, scenario_ids, rule=rule
    )
    if incomplete:
        raise RuntimeError(
            f"{len(incomplete)} candidates lack judge data for {regime} pass {pass_index} "
            f"(first few ids: {', '.join(incomplete[:3])}); rerun grade to retry"
        )
    return found


def _distinct(
    output: Path, study: V2Study, collection: dict, regime: str, scenario_ids: list[str]
) -> dict[str, list[str]]:
    """Valid, clause-distinct candidates per scenario under one regime's pass-0 grades."""
    graded = _graded(output, study, collection, regime, 0, scenario_ids)
    return labels.distinct_valid(graded, _clause_of(output), study)


def shown_sets(
    output: Path, study: V2Study, collection: dict, scenario_ids: list[str]
) -> dict[str, list[str]]:
    """Candidates shown in each listwise ranking: valid under the listwise regime, two or more."""
    valid = _distinct(
        output, study, collection, study.labels.listwise_validity_regime, scenario_ids
    )
    return {sid: ids for sid, ids in valid.items() if len(ids) >= 2}


def _rankings(output: Path, scenario_ids: list[str]) -> list[Ranking]:
    """Recorded rankings of the given scenarios."""
    wanted = set(scenario_ids)
    return [r for r in load_rankings(output) if r.scenario_id in wanted]


def compute_labels(
    output: Path,
    study: V2Study,
    collection: dict,
    source: str,
    scenario_ids: list[str],
    variant: str,
) -> list[PairLabel]:
    """Pair labels of one source over these scenarios, from grades or listwise rankings."""
    if source == "listwise":
        shown = shown_sets(output, study, collection, scenario_ids)
        return labels.listwise_labels(
            _rankings(output, scenario_ids),
            study,
            variant,
            shown,
            repeats=tuple(range(study.labels.ranking_repeats)),
        )
    by_pass = [
        _graded(output, study, collection, source, p, scenario_ids)
        for p in range(study.labels.grade_passes)
    ]
    _, menu = _subset(output, scenario_ids)
    return labels.grade_labels(
        by_pass, _clause_of(output), study, source, variant, candidate_ids=[m.id for m in menu]
    )


def _gate_round(
    root: Path,
    output: Path,
    study: V2Study,
    collection: dict,
    store,
    source: str,
    scenario_ids: list[str],
    variant: str,
    *,
    workers: int,
) -> gates.PilotResult:
    """Make the calls one pilot round needs, then score its labels against the G1 check."""
    listwise = source == "listwise"
    if listwise:
        grade(
            root,
            output,
            study,
            collection,
            store,
            scenario_ids=scenario_ids,
            passes=[0],
            workers=workers,
        )
        rank(
            root,
            output,
            study,
            collection,
            store,
            scenario_ids=scenario_ids,
            variant=variant,
            repeats=list(range(study.labels.ranking_repeats + 1)),
            workers=workers,
        )
    else:
        grade(
            root,
            output,
            study,
            collection,
            store,
            scenario_ids=scenario_ids,
            passes=list(range(study.labels.grade_passes + 1)),
            workers=workers,
        )
    pilot_labels = compute_labels(output, study, collection, source, scenario_ids, variant)
    if listwise:
        check = labels.single_ranking_labels(
            _rankings(output, scenario_ids),
            variant,
            repeat=study.labels.ranking_repeats,
            shown=shown_sets(output, study, collection, scenario_ids),
        )
    else:
        _, menu = _subset(output, scenario_ids)
        extra = _graded(output, study, collection, source, study.labels.grade_passes, scenario_ids)
        check = labels.grade_labels(
            [extra],
            _clause_of(output),
            study,
            source,
            variant,
            candidate_ids=[m.id for m in menu],
        )
    agree, total = labels.agreement(pilot_labels, check)
    return gates.evaluate_pilot(pilot_labels, len(scenario_ids), agree, total, study, source=source)


def grade(
    root: Path,
    output: Path,
    study: V2Study,
    collection: dict,
    store,
    *,
    scenario_ids: list[str] | None = None,
    passes: list[int],
    workers: int,
) -> None:
    """Grade the menus of these scenarios with both training judges (default: every scenario).

    Before the stage gate passes the default leaves out the test split.
    """
    check_fingerprint(output, study, collection)
    if not (output / "menu.jsonl").exists():
        raise RuntimeError("menu.jsonl is missing: the menu must be collected before grading")
    if scenario_ids is None:
        splits = load_splits(output)
        passed = _stage_gate_passed(output)
        ids = [s.id for s in load_scenarios(output) if passed or splits.get(s.id) != "test"]
    else:
        ids = list(scenario_ids)
        _refuse_test_split(output, ids)
    scenarios, menu = _subset(output, ids)
    collect.collect_assessments(
        root,
        output,
        store,
        collection,
        study,
        collection,
        scenarios,
        menu,
        passes=passes,
        workers=workers,
    )


def rank(
    root: Path,
    output: Path,
    study: V2Study,
    collection: dict,
    store,
    *,
    scenario_ids: list[str],
    variant: str,
    repeats: list[int],
    workers: int,
) -> None:
    """Rank the shown candidates of these scenarios under each profile, repeat and display order."""
    check_fingerprint(output, study, collection)
    _refuse_test_split(output, scenario_ids)
    valid = shown_sets(output, study, collection, scenario_ids)
    scenarios, _ = _subset(output, scenario_ids)
    collect.collect_rankings(
        root,
        output,
        store,
        collection,
        study,
        scenarios,
        valid,
        variant=variant,
        repeats=repeats,
        workers=workers,
    )


def pilot(
    root: Path, output: Path, study: V2Study, collection: dict, store, source: str, *, workers: int
) -> dict:
    """Run the pilot gates for one source once and freeze the decision in pilot/{source}.json."""
    check_fingerprint(output, study, collection)
    path = output / "pilot" / f"{source}.json"
    if path.exists():
        return json.loads(path.read_text())
    scenarios, splits = load_scenarios(output), load_splits(output)
    size, seed = study.gates.pilot_contexts, study.split_seed
    listwise = source == "listwise"
    ids = gates.select_pilot_contexts(scenarios, splits, size, seed)
    first = _gate_round(
        root, output, study, collection, store, source, ids, "base", workers=workers
    )
    action = gates.next_action(first, repairable=listwise)
    repair, repair_ids, variant = None, [], "base"
    if action == "repair":
        repair_ids = gates.select_pilot_contexts(scenarios, splits, size, seed, exclude=ids)
        repair = _gate_round(
            root, output, study, collection, store, source, repair_ids, "sharpened", workers=workers
        )
        action = gates.next_action(first, repair, repairable=listwise)
        if action == "train":
            variant = "sharpened"
    result = {
        "source": source,
        "action": action,
        "variant": variant,
        "first": first.model_dump(),
        "repair": repair.model_dump() if repair else None,
        "first_context_ids": ids,
        "repair_context_ids": repair_ids,
    }
    write_json(path, result)
    return result


def decide_study(output: Path, study: V2Study, collection: dict) -> dict:
    """Keep the sources whose pilot chose to train, once every source has a pilot (DESIGN 11.7)."""
    check_fingerprint(output, study, collection)
    actions, reasons = {}, {}
    for source in SOURCES:
        path = output / "pilot" / f"{source}.json"
        if not path.exists():
            if source == study.gates.required_source:
                raise RuntimeError(f"no pilot for {source}: the required source must be piloted")
            # A non-required source cut from the study (listwise, 2026-12-05) is dropped.
            actions[source], reasons[source] = "not_piloted", "not piloted"
            continue
        actions[source] = json.loads(path.read_text())["action"]
        if actions[source] != "train":
            reasons[source] = f"pilot action {actions[source]}"
    path = output / "pilot" / "study_action.json"
    try:
        train, dropped = gates.study_action(actions, study)
    except gates.StudyStopped as exc:
        write_json(path, {"stopped": True, "reason": str(exc)})
        raise
    result = {"train": train, "dropped": dropped, "dropped_reasons": reasons}
    write_json(path, result)
    return result


def _trainable_state(output: Path, source: str) -> dict:
    """The frozen pilot of a source that study_action.json keeps for training; raises otherwise."""
    path = output / "pilot" / "study_action.json"
    if not path.exists():
        raise RuntimeError("no study action: run decide_study after every pilot")
    action = json.loads(path.read_text())
    if action.get("stopped"):
        raise RuntimeError(f"the study is stopped: {action['reason']}")
    if source in action["dropped"]:
        raise ValueError(f"{source} was dropped by its pilot: it is not labelled or trained")
    return json.loads((output / "pilot" / f"{source}.json").read_text())


def label_split(
    root: Path,
    output: Path,
    study: V2Study,
    collection: dict,
    store,
    source: str,
    split: str,
    *,
    workers: int,
) -> dict:
    """Labels, reversals and signal table of one split; the source must have passed its pilot.

    The split is train, validation or test; test labels need a passed stage gate.
    """
    check_fingerprint(output, study, collection)
    if split not in ("train", "validation", "test"):
        raise ValueError(f"split must be train, validation or test, not {split!r}")
    if split == "test" and not _stage_gate_passed(output):
        raise ValueError("test labels are made only after stage_gate passes")
    variant = _trainable_state(output, source)["variant"]
    ids = slice_ids(output, study, split)
    grade(
        root,
        output,
        study,
        collection,
        store,
        scenario_ids=ids,
        passes=list(range(study.labels.grade_passes)),
        workers=workers,
    )
    if source == "listwise":
        rank(
            root,
            output,
            study,
            collection,
            store,
            scenario_ids=ids,
            variant=variant,
            repeats=list(range(study.labels.ranking_repeats)),
            workers=workers,
        )
    pair_labels = compute_labels(output, study, collection, source, ids, variant)
    reversals = labels.find_reversals(pair_labels)
    write_jsonl(output / "labels" / f"{source}__{split}.jsonl", pair_labels)
    write_jsonl(output / "reversals" / f"{source}__{split}.jsonl", reversals)
    valid = _distinct(
        output,
        study,
        collection,
        study.labels.listwise_validity_regime if source == "listwise" else source,
        ids,
    )
    n_valid_pairs = sum(len(v) * (len(v) - 1) // 2 for v in valid.values())
    table = labels.signal_table(pair_labels, n_valid_pairs=n_valid_pairs)
    write_json(output / "signal" / f"{source}__{split}.json", table)
    return table


def _read_split(output: Path, source: str, split: str) -> tuple[list[PairLabel], list[Reversal]]:
    """Labels and reversals of one split, which label_split must have written."""
    label_path = output / "labels" / f"{source}__{split}.jsonl"
    reversal_path = output / "reversals" / f"{source}__{split}.jsonl"
    if not (label_path.exists() and reversal_path.exists()):
        raise RuntimeError(f"labels for {source} {split} are missing: run label_split first")
    return read_jsonl(label_path, PairLabel), read_jsonl(reversal_path, Reversal)


def _write_rows(path: Path, rows: list[TrainingRow]) -> None:
    """Write a row file once; an existing file is kept only if it already holds these rows."""
    if path.exists():
        if read_jsonl(path, TrainingRow) != rows:
            raise ValueError(f"{path.name} exists with other rows: use a new run directory")
        return
    write_jsonl(path, rows)


def build_dataset(
    root: Path,
    output: Path,
    study: V2Study,
    collection: dict,
    source: str,
    *,
    sequence_length,
    maximum: int,
) -> dict:
    """Training, validation and no-reversal control rows for one source; overlength rows dropped."""
    check_fingerprint(output, study, collection)
    variant = _trainable_state(output, source)["variant"]
    assignments = load_splits(output)
    scenarios = {s.id: s for s in load_scenarios(output)}
    clause_of = _clause_of(output)
    prompt_dir = root / "prompts" / "v2"

    def without_overlength(rows: list[TrainingRow]) -> tuple[list[TrainingRow], list[str]]:
        dropped = set(
            dataset.overlength_row_ids(
                rows,
                scenarios,
                clause_of,
                study,
                prompt_dir,
                sequence_length,
                maximum,
                variant=variant,
            )
        )
        return [r for r in rows if r.id not in dropped], sorted(dropped)

    train_labels, train_reversals = _read_split(output, source, "train")
    train_all = dataset.build_rows(train_labels, train_reversals, assignments, study, split="train")
    train_rows, train_dropped = without_overlength(train_all)

    val_labels, val_reversals = _read_split(output, source, "validation")
    val_all = dataset.build_rows(val_labels, val_reversals, assignments, study, split="validation")
    val_rows, val_dropped = without_overlength(val_all)

    result = {
        "source": source,
        "variant": variant,
        "n_train_rows": len(train_rows),
        "n_validation_rows": len(val_rows),
        "reversal_share_train": dataset.reversal_share(train_rows),
        "n_reversal_pairs_train": len(train_reversals),
        "overlength_train_row_ids": train_dropped,
        "overlength_validation_row_ids": val_dropped,
    }
    _write_rows(output / "rows" / f"{source}__train.jsonl", train_rows)
    _write_rows(output / "rows" / f"{source}__validation.jsonl", val_rows)

    if any(
        r.source == source and r.arm == "conditional_no_reversal" for r in runs.run_matrix(study)
    ):
        control_all, _ = dataset.no_reversal_rows(
            train_labels,
            train_reversals,
            assignments,
            study,
            split="train",
            main_rows=train_rows,
            seed=study.training.seeds[0],
        )
        control, control_dropped = without_overlength(control_all)
        _write_rows(output / "rows" / f"{source}__train__no_reversal.jsonl", control)
        result.update(
            control_rows=len(control),
            control_shortfall=len(train_rows) - len(control),
            control_overlength_row_ids=control_dropped,
        )
    write_json(output / "dataset" / f"{source}.json", result)
    return result


def export_bundles(
    root: Path,
    output: Path,
    study: V2Study,
    collection: dict,
    source: str,
    *,
    tokenizer,
    purpose: str,
) -> list[str]:
    """Write one frozen bundle per run of this source and purpose; returns the exported run ids.

    Before the stage gate passes only the stage-one runs are exported (DESIGN 11.8).
    """
    check_fingerprint(output, study, collection)
    variant = _trainable_state(output, source)["variant"]
    selected = None
    if purpose != "lr_selection":
        selected = json.loads((output / "results" / "selected_lr.json").read_text())
    # The stage gate's beta applies to every run without its own beta, pooled included.
    gate = _stage_gate(output)
    beta = gate["beta"] if gate is not None else None
    scenarios = {s.id: s for s in load_scenarios(output)}
    clause_of = _clause_of(output)
    prompt_dir = root / "prompts" / "v2"

    rows_dir = output / "rows"
    train = read_jsonl(rows_dir / f"{source}__train.jsonl", TrainingRow)
    validation = read_jsonl(rows_dir / f"{source}__validation.jsonl", TrainingRow)
    control_path = rows_dir / f"{source}__train__no_reversal.jsonl"
    control = read_jsonl(control_path, TrainingRow) if control_path.exists() else None
    row_files = [rows_dir / f"{source}__{name}.jsonl" for name in ("train", "validation")]
    if control is not None:
        row_files.append(control_path)
    source_digest = digest({p.name: sha256(p) for p in row_files})

    def view(rows, seed, arm):
        return dataset.arm_views(
            rows, scenarios, clause_of, study, prompt_dir, seed=seed, variant=variant
        )[arm]

    if gate is not None and gate["passed"]:
        trained = json.loads((output / "pilot" / "study_action.json").read_text())["train"]
        candidates = runs.run_matrix(study, listwise_reference=True, sources=trained)
    else:
        candidates = runs.stage_one(study)
    # The reversal flag is not in the arm views; the validation rows of every run carry it.
    reversal = {row.id: row.is_reversal for row in validation}

    exported = []
    for run in candidates:
        if run.source != source or run.purpose != purpose:
            continue
        run = runs.with_rates([run], selected or {}, beta)[0]
        target = output / "bundles" / run.run_id
        if (target / "manifest.json").exists():
            made_from = json.loads((target / "manifest.json").read_text())["source_digest"]
            if made_from != source_digest:
                raise ValueError(f"bundle {run.run_id} was made from other rows: use a new run dir")
            continue
        if run.arm == "conditional_no_reversal":
            if control is None:
                raise RuntimeError(f"{source} has no no-reversal control rows to export")
            train_view = view(control, run.seed, "conditional")
        else:
            train_view = view(train, run.seed, run.arm)
        # [GUESS] the no-reversal control has no validation rows of its own: it is scored on the
        # main validation rows under the conditional arm.
        arm = "conditional" if run.arm == "conditional_no_reversal" else run.arm
        validation_view = [
            {**row, "is_reversal": reversal[row["row_id"]]}
            for row in view(validation, run.seed, arm)
        ]
        bundle.export(
            root,
            target,
            run,
            train_view,
            validation_view,
            study,
            tokenizer,
            variant=variant,
            source_digest=source_digest,
        )
        exported.append(run.run_id)
    return exported


def _stage_gate(output: Path) -> dict | None:
    """The stage gate evaluate.py writes after the stage-one runs, or None before it exists."""
    path = output / "stage_gate.json"
    return json.loads(path.read_text()) if path.exists() else None


def select_lr(output: Path, study: V2Study, collection: dict, results_dir: Path) -> dict:
    """Freeze the learning rate and beta of the stage gate's run, for both arms.

    Only stage_gate.json is read: the pooled arm takes the gate's rate and beta, because no pooled
    sweep is run (owner timeline decision). Pooled sweep losses in results_dir, if any, are ignored.
    results_dir is accepted for the CLI and unused.

    [GUESS] a stage gate that did not pass also blocks the selection (DESIGN 11.8: study stops).
    """
    check_fingerprint(output, study, collection)
    gate = _stage_gate(output)
    if gate is None or not gate["passed"]:
        raise RuntimeError(
            "stage_gate.json must exist and pass before the learning rates are chosen"
        )
    selected = {
        "conditional": gate["learning_rate"],
        "pooled": gate["learning_rate"],
        "beta": gate["beta"],
        "from_stage_gate": gate["run_id"],
    }
    path = output / "results" / "selected_lr.json"
    if path.exists() and json.loads(path.read_text()) != selected:
        raise ValueError("results/selected_lr.json holds a different selection: use a new run dir")
    write_json(path, selected)
    return selected


def median_diagnostic(
    root: Path,
    output: Path,
    study: V2Study,
    collection: dict,
    store,
    source: str,
    *,
    workers: int,
) -> dict:
    """How often the median of the training judges would flip a train label (DESIGN 11.3)."""
    check_fingerprint(output, study, collection)
    if source not in REGIMES:
        raise ValueError(f"the median diagnostic covers the grade regimes, not {source!r}")
    ids = sorted(sid for sid, name in load_splits(output).items() if name == "train")
    grade(
        root,
        output,
        study,
        collection,
        store,
        scenario_ids=ids,
        passes=[0],
        workers=workers,
    )
    # [GUESS] grades do not depend on the profile variant, so the diagnostic labels carry "base".
    regime_labels = compute_labels(output, study, collection, source, ids, "base")
    median_found = _graded(output, study, collection, source, 0, ids, rule=MEDIAN_RULE)
    _, menu = _subset(output, ids)
    median_labels = labels.grade_labels(
        [median_found],
        _clause_of(output),
        study,
        source,
        "base",
        candidate_ids=[m.id for m in menu],
    )
    median_winner = {(lab.pair_id, lab.profile): lab.winner_id for lab in median_labels}
    reversal_pairs = {rev.pair_id for rev in labels.find_reversals(regime_labels)}

    def counts(subset: list[PairLabel]) -> dict[str, int]:
        winners = [median_winner.get((lab.pair_id, lab.profile)) for lab in subset]
        flipped = [
            w for w, lab in zip(winners, subset, strict=True) if w not in (None, lab.winner_id)
        ]
        return {
            "n_labels": len(subset),
            "n_flipped": len(flipped),
            "n_unlabelled_under_median": winners.count(None),
        }

    everything = counts(regime_labels)
    reversal = counts([lab for lab in regime_labels if lab.pair_id in reversal_pairs])
    result = {
        **everything,
        "flip_rate": everything["n_flipped"] / everything["n_labels"] if regime_labels else None,
        **{f"{key}_reversal": value for key, value in reversal.items()},
    }
    write_json(output / "labels" / f"{source}__median_diagnostic.json", result)
    return result
