"""Stage 0: learning-rate sweep on v1's 229 follow-up pairs, no judge (docs/v2/STAGE0.md).

`prepare` rebuilds the follow-up pairs from the frozen study, writes the conditional-arm bundles for
each learning rate of the v2 grid and the validation scenarios. `measure` compares generated clauses
with the base policy's. torch, transformers and trl are imported inside functions.
"""

import argparse
import hashlib
import json
import tempfile
import zipfile
from collections import defaultdict
from pathlib import Path

from redline_align.artifacts import digest, read_jsonl, write_json, write_jsonl
from redline_align.config import load_study, load_yaml
from redline_align.data.preferences import build_pairs
from redline_align.schemas import Assessment, Candidate, PreferencePair, Scenario
from redline_align.training import tokenization
from redline_align.training.bundle import sha256
from redline_align.v2 import bundle, dataset
from redline_align.v2.config import V2Study, load_v2_study
from redline_align.v2.endpoints import manipulation_check
from redline_align.v2.schemas import ClauseOutput, PairLabel, RunSpec, TrainingRow, pair_id

ROOT = Path(__file__).resolve().parents[1]
FROZEN = "runs/study-frozen-20261203"
FROZEN_FILES = (
    "scenarios.jsonl",
    "candidates.jsonl",
    "assessments.jsonl",
    "splits.json",
    "pairs.jsonl",
    "study.yaml",
    "freeze.json",
    "author-objective-disposition.json",
)
# [GUESS] v1 labels are one weighted grade with v1's profile weights, which no v2 regime
# reproduces; regime3_domain is the placeholder source, recorded in the bundle manifest only.
SOURCE = "regime3_domain"


def _run_id(lr: float, seed: int) -> str:
    """The Stage 0 run name for one learning rate, e.g. stage0__conditional__seed17__lr5e-06."""
    return f"stage0__conditional__seed{seed}__lr{lr:g}"


def _load_tokenizer(name: str):
    """Load a tokenizer from a local directory or a cached hub id, offline."""
    from transformers import AutoTokenizer

    return AutoTokenizer.from_pretrained(name, local_files_only=True, trust_remote_code=False)


def _extract(root: Path, directory: Path) -> None:
    """Copy the frozen study files out of the repository zip, checking their recorded hashes."""
    with zipfile.ZipFile(root / "data/study/artifacts.zip") as archive:
        for name in FROZEN_FILES:
            (directory / name).write_bytes(archive.read(f"{FROZEN}/{name}"))
    freeze = json.loads((directory / "freeze.json").read_text())
    for name, expected in freeze["files_sha256"].items():
        if name in FROZEN_FILES and sha256(directory / name) != expected:
            raise ValueError(f"Frozen input changed: {name}")
    for name, expected in freeze["protocol_inputs_sha256"].items():
        if sha256(root / name) != expected:
            raise ValueError(f"Protocol input changed: {name}")


def _follow_up_pairs(
    root: Path, directory: Path
) -> tuple[dict, list[PreferencePair], list[PreferencePair], dict]:
    """Rebuild the 229 training and 19 validation pairs as scripts/prepare_followup.py does."""
    protocol = load_yaml(root / "configs/followup.yaml")
    if sha256(directory / "freeze.json") != protocol["source_freeze_sha256"]:
        raise ValueError("Source freeze differs from the approved follow-up")
    study = load_study(directory / "study.yaml")
    scenarios = read_jsonl(directory / "scenarios.jsonl", Scenario)
    candidates = read_jsonl(directory / "candidates.jsonl", Candidate)
    assignments = json.loads((directory / "splits.json").read_text())
    disposition = json.loads((directory / "author-objective-disposition.json").read_text())
    excluded = {cid for case in disposition["cases"] for cid in case["candidate_ids"]}
    grades = [
        a
        for a in read_jsonl(directory / "assessments.jsonl", Assessment)
        if a.id.endswith("-pass-1") and a.candidate_id not in excluded
    ]
    scored = {a.candidate_id for a in grades}
    candidates = [c for c in candidates if c.id in scored]
    pairs, _ = build_pairs(scenarios, candidates, grades, study, protocol["margin"])
    train = [p for p in pairs if assignments[p.scenario_id] == "train"]
    previous = read_jsonl(directory / "pairs.jsonl", PreferencePair)
    validation = [p for p in previous if assignments[p.scenario_id] == "validation"]
    old_train = [p for p in previous if assignments[p.scenario_id] == "train"]

    def key(pair):
        return pair.scenario_id, pair.profile, pair.chosen_id, pair.rejected_id

    if not {key(p) for p in old_train} <= {key(p) for p in train}:
        raise ValueError("Follow-up must preserve all original training comparisons")
    if (
        len(train) != protocol["expected_training_pairs"]
        or len(validation) != protocol["expected_validation_pairs"]
    ):
        raise ValueError(
            f"Pair counts {len(train)}/{len(validation)} differ from the approved follow-up "
            f"{protocol['expected_training_pairs']}/{protocol['expected_validation_pairs']}"
        )
    return (
        protocol,
        train,
        validation,
        {"scenarios": scenarios, "candidates": candidates, "assignments": assignments},
    )


def _labelled_rows(pairs: list[PreferencePair]) -> list[TrainingRow]:
    """Convert v1 pairs to v2 training rows; a reversal is a pair both profiles order oppositely."""
    labels = [
        PairLabel(
            pair_id=pair_id(p.scenario_id, p.chosen_id, p.rejected_id),
            scenario_id=p.scenario_id,
            profile=p.profile,
            source=SOURCE,
            variant="base",
            winner_id=p.chosen_id,
            loser_id=p.rejected_id,
            strength=p.score_gap,
        )
        for p in pairs
    ]
    winners: dict[str, dict[str, str]] = defaultdict(dict)
    for lab in labels:
        winners[lab.pair_id][lab.profile] = lab.winner_id
    reversal_ids = {
        pid
        for pid, by_profile in winners.items()
        if len(by_profile) == 2 and by_profile["protect"] != by_profile["close"]
    }
    rows = [
        # dataset._row is the row constructor build_rows uses; v1's selection is not re-capped.
        dataset._row(lab, lab.profile, lab.winner_id, lab.loser_id, lab.pair_id in reversal_ids)
        for lab in labels
    ]
    return sorted(rows, key=lambda row: row.id)


def _opposing(rows: list[TrainingRow]) -> int:
    """Number of candidate pairs that appear as reversal rows."""
    return len({row.pair_id for row in rows if row.is_reversal})


def prepare(root: Path, output: Path, tokenizer) -> dict:
    """Write the conditional-arm bundles for each grid rate, validation scenarios and summary."""
    if output.exists() and any(output.iterdir()):
        raise ValueError("Use an empty output directory")
    study = load_v2_study(root / "configs/v2/study.yaml")
    training = load_yaml(root / "configs/training.yaml")
    prompt_dir = root / "prompts" / "v2"
    with tempfile.TemporaryDirectory() as directory:
        _extract(root, Path(directory))
        protocol, train_pairs, val_pairs, frozen = _follow_up_pairs(root, Path(directory))
        scenarios = {s.id: s for s in frozen["scenarios"]}
        clause_of = {c.id: c.revision.replacement_clause for c in frozen["candidates"]}
        validation_scenarios = [
            s for s in frozen["scenarios"] if frozen["assignments"][s.id] == "validation"
        ]
        zip_sha = hashlib.sha256((root / "data/study/artifacts.zip").read_bytes()).hexdigest()
    # [GUESS] the digest names the frozen zip and margin; v1 pairs have no v2 provenance.
    source_digest = digest({"zip_sha256": zip_sha, "margin": protocol["margin"], "study": SOURCE})

    length = tokenization.sequence_length(tokenizer)
    maximum = training["max_sequence_length"]
    dropped, kept = {}, {}
    for name, pairs in (("train", train_pairs), ("validation", val_pairs)):
        rows = _labelled_rows(pairs)
        bad = set(
            dataset.overlength_row_ids(
                rows, scenarios, clause_of, study, prompt_dir, length, maximum, variant="base"
            )
        )
        dropped[name] = len(bad)
        kept[name] = [row for row in rows if row.id not in bad]

    seed = study.training.lr_selection_seed
    views = {
        name: dataset.arm_views(
            kept[name], scenarios, clause_of, study, prompt_dir, seed=seed, variant="base"
        )["conditional"]
        for name in ("train", "validation")
    }
    bundles = {}
    for lr in study.training.lr_grid:
        run = RunSpec(
            run_id=_run_id(lr, seed),
            source=SOURCE,
            arm="conditional",
            seed=seed,
            learning_rate=lr,
            purpose="lr_selection",
        )
        manifest = bundle.export(
            root,
            output / "bundles" / run.run_id,
            run,
            views["train"],
            views["validation"],
            study,
            tokenizer,
            variant="base",
            source_digest=source_digest,
        )
        bundles[run.run_id] = {
            "learning_rate": lr,
            "train_rows": manifest["jobs"][0]["rows"],
            "validation_rows": manifest["jobs"][0]["validation_rows"],
        }

    write_jsonl(output / "eval" / "scenarios__validation.jsonl", validation_scenarios)
    summary = {
        "protocol": protocol["study_id"],
        "pairs": {"train": len(train_pairs), "validation": len(val_pairs)},
        "contexts_with_pairs": {
            "train": len({p.scenario_id for p in train_pairs}),
            "validation": len({p.scenario_id for p in val_pairs}),
        },
        "scenarios_in_split": {
            "train": sum(v == "train" for v in frozen["assignments"].values()),
            "validation": len(validation_scenarios),
        },
        "opposing_candidate_pairs": {
            "train": _opposing(kept["train"]),
            "validation": _opposing(kept["validation"]),
        },
        "rows": {name: len(kept[name]) for name in kept},
        "reversal_rows": {name: sum(r.is_reversal for r in kept[name]) for name in kept},
        "dropped_overlength_rows": dropped,
        "bundles": bundles,
    }
    write_json(output / "stage0_inputs.json", summary)
    return summary


def _failed(outputs: list[ClauseOutput]) -> int:
    """Generations that did not yield a usable clause."""
    return sum(o.status != "ok" for o in outputs)


def _run_entry(output: Path, run_id: str, lr: float, base, scenario_ids, study: V2Study) -> dict:
    """Movement from base for one run; missing files are reported, not raised."""
    generation = output / "generations" / f"{run_id}__validation.jsonl"
    result_path = output / "results" / run_id / "result.json"
    missing = [str(p.relative_to(output)) for p in (generation, result_path) if not p.exists()]
    if missing:
        return {"learning_rate": lr, "missing": missing}
    policy = read_jsonl(generation, ClauseOutput)
    try:
        check = manipulation_check(
            policy,
            base,
            scenario_ids,
            min_changed=study.training.min_changed_vs_base,
            min_profile_diff=study.training.min_profile_diff,
        )
    except ValueError as error:
        return {"learning_rate": lr, "incomplete": str(error)}
    result = json.loads(result_path.read_text())
    return {
        "learning_rate": lr,
        "share_changed": check["share_changed"],
        "n_changed": check["n_changed"],
        "share_profile_diff": check["share_profile_diff"],
        "n_profile_diff": check["n_profile_diff"],
        "passed": check["passed"],
        "failed_generations": _failed(policy),
        "validation_loss": result.get("validation_loss"),
        "train_loss": result.get("metrics", {}).get("train_loss"),
        "global_step": result.get("global_step"),
        "seconds": result.get("elapsed_seconds_this_invocation"),
    }


def measure(output: Path) -> dict:
    """Compare each run's validation clauses with the base policy's; writes stage0_results.json."""
    study = load_v2_study(ROOT / "configs/v2/study.yaml")
    scenario_ids = [s.id for s in read_jsonl(output / "eval/scenarios__validation.jsonl", Scenario)]
    base = read_jsonl(output / "generations/base__validation.jsonl", ClauseOutput)
    base_check = manipulation_check(
        base,
        base,
        scenario_ids,
        min_changed=study.training.min_changed_vs_base,
        min_profile_diff=study.training.min_profile_diff,
    )
    runs = {
        _run_id(lr, study.training.lr_selection_seed): _run_entry(
            output, _run_id(lr, study.training.lr_selection_seed), lr, base, scenario_ids, study
        )
        for lr in study.training.lr_grid
    }
    result = {
        "thresholds": {
            "min_changed_vs_base": study.training.min_changed_vs_base,
            "min_profile_diff": study.training.min_profile_diff,
        },
        "base": {
            "profile_diff_share": base_check["share_profile_diff"],
            "failed_generations": _failed(base),
            "contexts": len(scenario_ids),
        },
        "runs": runs,
    }
    write_json(output / "stage0_results.json", result)
    return result


def _fmt(value: float | None) -> str:
    """A loss to four places, or a dash when it is missing."""
    return "-" if value is None else f"{value:.4f}"


def _print_table(result: dict) -> None:
    """Print one line per learning rate, then the base policy's own Protect-vs-Close share."""
    print(f"{'run':<36}{'changed':>9}{'profile diff':>14}{'failed':>8}{'val loss':>10}  status")
    for run_id, entry in result["runs"].items():
        if "share_changed" not in entry:
            print(f"{run_id:<36}  {'; '.join(entry.get('missing', [entry.get('incomplete', '')]))}")
            continue
        status = "pass" if entry["passed"] else "fail"
        print(
            f"{run_id:<36}{entry['share_changed']:>9.3f}{entry['share_profile_diff']:>14.3f}"
            f"{entry['failed_generations']:>8}{_fmt(entry['validation_loss']):>10}  {status}"
        )
    base = result["base"]
    print(f"base policy: protect vs close differ on {base['profile_diff_share']:.3f} of contexts")


def main(argv: list[str] | None = None) -> None:
    """Parse arguments and run the prepare or measure subcommand."""
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    prepare_cmd = commands.add_parser("prepare", help="write Stage 0 bundles and inputs")
    prepare_cmd.add_argument("--root", type=Path, default=ROOT)
    prepare_cmd.add_argument("--output", type=Path, required=True)
    prepare_cmd.add_argument("--tokenizer", required=True, help="local directory or cached hub id")
    measure_cmd = commands.add_parser("measure", help="compare generated clauses with base")
    measure_cmd.add_argument("--output", type=Path, required=True)
    args = parser.parse_args(argv)
    if args.command == "prepare":
        summary = prepare(
            args.root.resolve(), args.output.resolve(), _load_tokenizer(args.tokenizer)
        )
        print(json.dumps(summary, indent=2))
    else:
        _print_table(measure(args.output.resolve()))


if __name__ == "__main__":
    main()
