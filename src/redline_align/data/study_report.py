"""Offline collection diagnostics; never change the saved margin or issue API requests."""

import argparse
import json
from collections import Counter, defaultdict
from itertools import combinations
from pathlib import Path

from redline_align.artifacts import read_jsonl, write_json
from redline_align.collection import calibration_ids
from redline_align.config import load_study
from redline_align.data.preferences import build_pairs, calibrate_margin, weighted_score
from redline_align.data.splits import normalize_text, validate_partitions
from redline_align.pilot_report import pilot_report
from redline_align.schemas import Assessment, Candidate, PreferencePair, Scenario
from redline_align.training.bundle import sha256


def pre_margin_summary(scenarios, candidates, first, assignments, study) -> dict:
    """Count profile direction changes after validity/deduplication, before gaps or caps."""
    if set(study.profiles) != {"protect", "close"}:
        raise ValueError("Direction comparison requires the two declared profiles")
    scores = {a.candidate_id: a for a in first}
    result = {}
    for split in ("train", "validation"):
        counts, pair_contexts, strict_contexts, reversal_contexts = Counter(), set(), set(), set()
        for scenario in scenarios:
            if assignments[scenario.id] != split:
                continue
            eligible, seen = [], set()
            for candidate in sorted(candidates, key=lambda c: c.id):
                if candidate.scenario_id != scenario.id or candidate.id not in scores:
                    continue
                clause = normalize_text(candidate.revision.replacement_clause)
                if not scores[candidate.id].valid or clause in seen:
                    continue
                seen.add(clause)
                eligible.append(candidate)
            for left, right in combinations(eligible, 2):
                counts["valid_distinct_unordered_pairs"] += 1
                pair_contexts.add(scenario.id)
                gaps = [
                    weighted_score(scores[left.id], study.profiles[profile])
                    - weighted_score(scores[right.id], study.profiles[profile])
                    for profile in ("protect", "close")
                ]
                if 0 in gaps:
                    counts["tie_under_at_least_one_profile"] += 1
                    continue
                counts["strict_under_both_profiles"] += 1
                strict_contexts.add(scenario.id)
                if gaps[0] * gaps[1] < 0:
                    counts["opposite_winners"] += 1
                    reversal_contexts.add(scenario.id)
                else:
                    counts["same_winner"] += 1
        result[split] = {
            key: counts[key]
            for key in (
                "valid_distinct_unordered_pairs",
                "tie_under_at_least_one_profile",
                "strict_under_both_profiles",
                "opposite_winners",
                "same_winner",
            )
        }
        result[split].update(
            contexts_with_eligible_pairs=len(pair_contexts),
            contexts_with_strict_pairs=len(strict_contexts),
            reversal_contexts=len(reversal_contexts),
            reversal_fraction_among_strict_pairs=(
                counts["opposite_winners"] / counts["strict_under_both_profiles"]
                if counts["strict_under_both_profiles"]
                else None
            ),
        )
    return result


def supervision_summary(scenarios, candidates, first, pairs, assignments) -> dict:
    """Describe actual retained supervision; these are synthetic labels, not human findings."""
    outputs = {c.id: c for c in candidates}
    result = {}
    for split in ("train", "validation"):
        ids = {s.id for s in scenarios if assignments[s.id] == split}
        scores = [a for a in first if outputs[a.candidate_id].scenario_id in ids]
        retained = [p for p in pairs if p.scenario_id in ids]
        groups = defaultdict(dict)
        for pair in retained:
            key = (pair.scenario_id, *sorted((pair.chosen_id, pair.rejected_id)))
            if pair.profile in groups[key]:
                raise ValueError("Repeated context/profile/unordered pair in supervision")
            groups[key][pair.profile] = pair
        both = [g for g in groups.values() if set(g) == {"protect", "close"}]
        reversals = [g for g in both if g["protect"].chosen_id != g["close"].chosen_id]
        result[split] = {
            "contexts": len(ids),
            "generated_candidates": sum(c.scenario_id in ids for c in candidates),
            "assessed_candidates": len(scores),
            "valid_candidates": sum(a.valid for a in scores),
            "valid_fraction_of_assessed": sum(a.valid for a in scores) / len(scores)
            if scores
            else None,
            "retained_profile_pairs": len(retained),
            "pairs_by_profile": dict(Counter(p.profile for p in retained)),
            "distinct_unordered_pairs": len(groups),
            "contexts_with_pairs": len({p.scenario_id for p in retained}),
            "contexts_without_pairs": len(ids - {p.scenario_id for p in retained}),
            "unordered_pairs_retained_under_both_profiles": len(both),
            "opposite_winners_under_both_profiles": len(reversals),
            "reversal_contexts": len({g["protect"].scenario_id for g in reversals}),
            "reversal_fraction_among_both_retained": len(reversals) / len(both) if both else None,
        }
    return result


def collection_report(source: Path) -> dict:
    """Reuse the tested transaction bootstrap for the preselected calibration set."""
    names = (
        "scenarios.jsonl",
        "candidates.jsonl",
        "assessments.jsonl",
        "pairs.jsonl",
        "splits.json",
        "calibration_ids.json",
        "calibration.json",
        "label_summary.json",
        "snapshot/configs/study.yaml",
    )
    inputs = {name: sha256(source / name) for name in names}
    study = load_study(source / "snapshot/configs/study.yaml")
    scenarios = read_jsonl(source / "scenarios.jsonl", Scenario)
    candidates = read_jsonl(source / "candidates.jsonl", Candidate)
    assessments = read_jsonl(source / "assessments.jsonl", Assessment)
    assignments = json.loads((source / "splits.json").read_text())
    selected = json.loads((source / "calibration_ids.json").read_text())
    saved = json.loads((source / "calibration.json").read_text())
    validate_partitions(scenarios, assignments)
    if len({c.id for c in candidates}) != len(candidates) or len(
        {a.id for a in assessments}
    ) != len(assessments):
        raise ValueError("Duplicate candidate/assessment IDs in collected data")
    if len(selected) != study.preferences.calibration_contexts or len(set(selected)) != len(
        selected
    ):
        raise ValueError("Calibration selection does not contain the declared distinct contexts")
    if any(assignments[sid] != "validation" for sid in selected):
        raise ValueError("Calibration may use only the predefined validation contexts")
    if selected != calibration_ids(scenarios, assignments, study):
        raise ValueError("Calibration selection differs from the predeclared sampling seed")
    if any(assignments[c.scenario_id] == "test" for c in candidates):
        raise ValueError("Test candidates cannot enter collection diagnostics")
    chosen = [c for c in candidates if c.scenario_id in selected]
    chosen_ids = {c.id for c in chosen}
    first = [a for a in assessments if a.candidate_id in chosen_ids and a.id.endswith("-pass-1")]
    repeat = [a for a in assessments if a.candidate_id in chosen_ids and a.id.endswith("-pass-2")]
    contexts = [s for s in scenarios if s.id in selected]
    complete = (
        len(chosen) == 4 * len(selected)
        and set(Counter(c.scenario_id for c in chosen).values()) == {4}
        and len(first) == len(repeat) == len(chosen)
        and {a.candidate_id for a in first} == {a.candidate_id for a in repeat} == chosen_ids
    )
    if complete:
        recomputed = calibrate_margin(contexts, chosen, first, repeat, study)
        if recomputed != saved:
            raise ValueError("Saved margin decision does not reproduce from the original labels")
    elif saved.get("reliability_met") or saved.get("interpretation") != "exploratory_only":
        raise ValueError("Incomplete calibration must retain exploratory status")
    # The shared diagnostic is a pure function; its original caller is the pilot runner.
    diagnostics = pilot_report(contexts, chosen, first, repeat, study)
    if not complete:
        # Do not present partial-grid repeatability as the declared calibration result.
        diagnostics["margin_diagnostics"] = []
        diagnostics["scoring_complete"] = False
    first_all = [a for a in assessments if a.id.endswith("-pass-1")]
    scored = {a.candidate_id for a in first_all}
    reconstructed, _ = build_pairs(
        scenarios,
        [c for c in candidates if c.id in scored],
        first_all,
        study,
        saved["selected_margin"],
    )
    pairs = read_jsonl(source / "pairs.jsonl", PreferencePair)
    if reconstructed != pairs:
        raise ValueError("Saved training/validation pairs do not reproduce from original labels")
    return {
        "kind": "main_pretraining_diagnostics",
        "policy_outcomes_observed": False,
        "source_sha256": inputs,
        "label_summary": json.loads((source / "label_summary.json").read_text()),
        "saved_calibration": saved,
        "calibration_grid_complete": complete,
        "calibration_diagnostics": diagnostics,
        "supervision_by_split": supervision_summary(
            scenarios, candidates, first_all, pairs, assignments
        ),
        "pre_margin_directions_by_split": pre_margin_summary(
            scenarios, candidates, first_all, assignments, study
        ),
        "pre_margin_note": (
            "Use the same first-pass validity and normalized-clause deduplication as production. "
            "Compare every eligible unordered pair before margin filtering or the per-profile "
            "cap. Report ties separately; the strict-pair denominator requires nonzero gaps "
            "under both profiles. This describes fixed rubric weights, not human preferences."
        ),
        "supervision_note": (
            "Counts describe synthetic first-pass labels after the fixed margin and pair cap. "
            "Opposite winners are counted only when the same unordered pair survives under both "
            "profiles; these counts do not establish substantive human-verified trade-offs. "
            "Test scenarios are excluded. Zero-pair training/validation contexts remain reported."
        ),
        "bootstrap_note": (
            "Whole calibration contexts are resampled, retaining both profiles and all pairs; "
            "resamples with zero retained pairs do not define an agreement ratio and are omitted. "
            "Intervals describe uncertainty; they do not change the saved point-estimate gate."
        ),
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--collection", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    report = collection_report(args.collection)
    if args.output.exists() and json.loads(args.output.read_text()) != report:
        raise ValueError("Use a new report path; preserve previous diagnostics")
    write_json(args.output, report)
    print(json.dumps({"report": str(args.output), "calibration": report["saved_calibration"]}))


if __name__ == "__main__":
    main()
