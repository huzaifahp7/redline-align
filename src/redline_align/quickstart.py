"""Offline integration demo; no model training, API requests, or empirical claims."""

import json
from pathlib import Path

from redline_align.analysis.report import write_report
from redline_align.artifacts import build_manifest, digest, read_jsonl, write_json, write_jsonl
from redline_align.config import load_study
from redline_align.data.preferences import build_pairs
from redline_align.data.splits import assign_splits
from redline_align.evaluation.judging import balanced_orders, canonical_judgment
from redline_align.evaluation.metrics import summarize_comparison
from redline_align.schemas import Assessment, Candidate, PolicyOutput, Revision, Scenario
from redline_align.training.dataset import build_training_views


def run_quickstart(root: Path, output_dir: Path) -> dict:
    """Exercise the pipeline with designed fixtures and explicitly simulated judgments."""
    inputs = [
        root / "configs/study.yaml",
        root / "prompts/policy.jinja",
        *(
            root / f"data/fixtures/{name}.jsonl"
            for name in ["scenarios", "candidates", "assessments"]
        ),
    ]
    study = load_study(inputs[0])
    scenarios = read_jsonl(root / "data/fixtures/scenarios.jsonl", Scenario)
    candidates = read_jsonl(root / "data/fixtures/candidates.jsonl", Candidate)
    assessments = read_jsonl(root / "data/fixtures/assessments.jsonl", Assessment)
    assignments = assign_splits(
        scenarios, {"train": 4, "validation": 4, "test": 4}, study.split_seed
    )
    train = [s for s in scenarios if assignments[s.id] == "train"]
    train_ids = {s.id for s in train}
    training_candidates = [c for c in candidates if c.scenario_id in train_ids]
    candidate_ids = {c.id for c in training_candidates}
    training_assessments = [a for a in assessments if a.candidate_id in candidate_ids]
    pairs, exclusions = build_pairs(train, training_candidates, training_assessments, study, 0.10)
    write_json(output_dir / "splits.json", assignments)
    write_jsonl(output_dir / "pairs.jsonl", pairs)
    write_jsonl(output_dir / "exclusions.jsonl", exclusions)
    seeds = [17, 29]
    for seed in seeds:
        views, _ = build_training_views(
            scenarios, candidates, pairs, assignments, study, root / "prompts", seed=seed
        )
        for arm, rows in views.items():
            write_jsonl(output_dir / f"datasets/{arm}-seed-{seed}.jsonl", rows)
    test = sorted([s for s in scenarios if assignments[s.id] == "test"], key=lambda s: s.id)
    outputs, judgments = [], []
    case_ids = [
        f"{s.id}/{profile}/{seed}" for s in test for profile in study.profiles for seed in seeds
    ]
    swaps = balanced_orders(case_ids, 20261127)
    # Deliberately varied fixture outcomes exercise wins, losses, and ties.
    fixture_winners = ["left", "tie", "right", "left"]
    for index, scenario in enumerate(test):
        for profile in study.profiles:
            for seed in seeds:
                case_id = f"{scenario.id}/{profile}/{seed}"
                pair_outputs = []
                for arm in ("conditional", "pooled"):
                    revision = Revision(
                        replacement_clause=scenario.original_clause,
                        rationale="Fixture response only; no policy model was run.",
                    )
                    output = PolicyOutput(
                        id=digest([case_id, arm])[:24],
                        scenario_id=scenario.id,
                        profile=profile,
                        arm=arm,
                        seed=seed,
                        run_id="offline-demonstration",
                        raw_text=revision.model_dump_json(),
                        revision=revision,
                        status="ok",
                    )
                    outputs.append(output)
                    pair_outputs.append(output)
                winner = fixture_winners[index]
                swapped = swaps[case_id]
                presented = (
                    "tie" if winner == "tie" else ("A" if (winner == "left") != swapped else "B")
                )
                judgments.append(
                    canonical_judgment(
                        id=digest([case_id, "judgment"])[:24],
                        comparison_id="primary",
                        transaction_id=scenario.transaction_id,
                        profile=profile,
                        seed=seed,
                        left_output_id=pair_outputs[0].id,
                        right_output_id=pair_outputs[1].id,
                        judge="fixture-simulator",
                        order="original",
                        swapped=swapped,
                        a_valid=True,
                        b_valid=True,
                        winner=presented,
                        evidence="Designed fixture outcome. This is not a judgment of the clause.",
                    )
                )
    write_jsonl(output_dir / "policy_outputs.jsonl", outputs)
    write_jsonl(output_dir / "judgments.jsonl", judgments)
    expected = {
        "transaction_ids": [s.transaction_id for s in test],
        "profiles": list(study.profiles),
        "seeds": seeds,
    }
    write_json(output_dir / "evaluation_grid.json", expected)
    summary = summarize_comparison(judgments, **expected, analysis=study.analysis)
    write_report(summary, output_dir / "report", demonstration=True)
    source_inputs = [*inputs, *sorted((root / "src").rglob("*.py")), root / "pyproject.toml"]
    if (root / "uv.lock").exists():
        source_inputs.append(root / "uv.lock")
    manifest = build_manifest(root, source_inputs, kind="offline_demonstration")
    manifest["settings"] = {
        "fixture_margin": 0.10,
        "study": json.loads(study.model_dump_json()),
        "token_lengths_checked": False,
        "training_performed": False,
        "api_calls": 0,
    }
    write_json(output_dir / "manifest.json", manifest)
    return {
        "kind": "offline_demonstration",
        "output_dir": str(output_dir),
        "training_pairs": len(pairs),
        "test_comparisons": len(judgments),
        "api_calls": 0,
    }
