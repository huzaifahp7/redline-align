"""Calibration reliability diagnostics with explicit denominators and incomplete-data handling."""

from collections import Counter, defaultdict
from decimal import Decimal
from itertools import combinations

import numpy as np

from redline_align.config import Study
from redline_align.data.preferences import build_pairs, weighted_score
from redline_align.data.splits import normalize_text
from redline_align.schemas import Assessment, Candidate, Scenario


def calibration_report(
    scenarios: list[Scenario],
    candidates: list[Candidate],
    first: list[Assessment],
    repeat: list[Assessment],
    study: Study,
) -> dict:
    """Summarize validity, score geometry and repeated preference directions."""
    score_map = {a.candidate_id: a for a in first}
    repeated = {a.candidate_id: a for a in repeat}
    complete = set(score_map) == set(repeated) == {c.id for c in candidates} and bool(candidates)
    by_model = {}
    for model in sorted({c.provenance.model for c in candidates}):
        ids = {c.id for c in candidates if c.provenance.model == model}
        assessed = [score_map[cid] for cid in ids if cid in score_map]
        by_model[model] = {
            "generated_candidates": len(ids),
            "assessed_candidates": len(assessed),
            "valid_candidates": sum(a.valid for a in assessed),
            "valid_fraction_of_assessed": sum(a.valid for a in assessed) / len(assessed)
            if assessed
            else None,
        }
    result = {
        "scenarios": len(scenarios),
        "candidates": len(candidates),
        "first_pass_assessments": len(first),
        "repeat_assessments": len(repeat),
        "unassessed_candidates": len(candidates) - len(first),
        "first_pass_valid": sum(a.valid for a in first),
        "first_pass_valid_fraction_of_assessed": sum(a.valid for a in first) / len(first)
        if first
        else None,
        "by_generator": by_model,
        "by_issue": dict(Counter(s.issue_family for s in scenarios)),
        "dimension_histograms": {
            dimension: dict(Counter(a.scores.model_dump()[dimension] for a in first))
            for dimension in next(iter(study.profiles.values())).weights
        },
        "scoring_complete": complete,
        "margin_diagnostics": [],
        "validity_repeat_agreement": None,
    }
    if not complete:
        return result
    result["validity_repeat_agreement"] = sum(
        a.valid == repeated[a.candidate_id].valid for a in first
    ) / len(first)
    eligible_groups = defaultdict(list)
    for candidate in sorted(candidates, key=lambda c: c.id):
        if score_map[candidate.id].valid:
            eligible_groups[candidate.scenario_id].append(candidate)
    comparison_gaps, feature_rows = [], []
    for sid, group in eligible_groups.items():
        seen, unique = set(), []
        for candidate in group:
            clause = normalize_text(candidate.revision.replacement_clause)
            if clause not in seen:
                unique.append(candidate)
                seen.add(clause)
        for a, b in combinations(unique, 2):
            gaps = [
                weighted_score(score_map[a.id], profile) - weighted_score(score_map[b.id], profile)
                for profile in study.profiles.values()
            ]
            comparison_gaps.append((sid, gaps[0], gaps[1]))
            grade_a = score_map[a.id].scores.model_dump()
            grade_b = score_map[b.id].scores.model_dump()
            differences = {key: grade_a[key] - grade_b[key] for key in grade_a}
            positive = any(value > 0 for value in differences.values())
            negative = any(value < 0 for value in differences.values())
            relation = (
                "tradeoff"
                if positive and negative
                else "a_dominates"
                if positive
                else "b_dominates"
                if negative
                else "identical_grades"
            )
            feature_rows.append(
                {
                    "scenario_id": sid,
                    "candidate_a": a.id,
                    "candidate_b": b.id,
                    "grade_difference_a_minus_b": differences,
                    "feature_relation": relation,
                    "utility_gap_a_minus_b": {
                        name: str(gap) for name, gap in zip(study.profiles, gaps, strict=True)
                    },
                }
            )
    result["valid_pair_features"] = feature_rows
    result["feature_geometry"] = dict(Counter(row["feature_relation"] for row in feature_rows))
    result["dimension_repeat_agreement"] = {
        key: sum(
            a.scores.model_dump()[key] == repeated[a.candidate_id].scores.model_dump()[key]
            for a in first
        )
        / len(first)
        for key in next(iter(study.profiles.values())).weights
    }
    strict = [(sid, a, b) for sid, a, b in comparison_gaps if a != 0 and b != 0]
    result["cross_profile_before_margin"] = {
        "distinct_valid_pairs": len(comparison_gaps),
        "strictly_ranked_under_both": len(strict),
        "reversals": sum(a * b < 0 for _, a, b in strict),
        "reversal_fraction_of_strict_pairs": sum(a * b < 0 for _, a, b in strict) / len(strict)
        if strict
        else None,
    }
    for margin in study.preferences.margin_options:
        pairs, exclusions = build_pairs(scenarios, candidates, first, study, margin)
        totals = {s.id: [0, 0] for s in scenarios}
        for pair in pairs:
            a, b = repeated[pair.chosen_id], repeated[pair.rejected_id]
            agrees = (
                a.valid
                and b.valid
                and (
                    weighted_score(a, study.profiles[pair.profile])
                    > weighted_score(b, study.profiles[pair.profile])
                )
            )
            totals[pair.scenario_id][0] += int(agrees)
            totals[pair.scenario_id][1] += 1
        interval = None
        if pairs:
            counts = np.array([totals[k] for k in sorted(totals)])
            rng = np.random.default_rng(study.analysis.bootstrap_seed)
            indexes = rng.integers(
                0, len(counts), (study.analysis.bootstrap_replicates, len(counts))
            )
            samples = counts[indexes].sum(axis=1)
            nonempty = samples[:, 1] > 0
            values = samples[nonempty, 0] / samples[nonempty, 1]
            alpha = (1 - study.analysis.confidence_level) / 2
            interval = np.quantile(values, [alpha, 1 - alpha]).tolist()
        jointly_eligible = [
            (sid, a, b)
            for sid, a, b in comparison_gaps
            if abs(a) > Decimal(str(margin)) and abs(b) > Decimal(str(margin))
        ]
        reversals = sum(a * b < 0 for _, a, b in jointly_eligible)
        result["margin_diagnostics"].append(
            {
                "margin": margin,
                "retained_profile_pairs": len(pairs),
                "by_profile": dict(Counter(p.profile for p in pairs)),
                "contexts_with_pairs": len({p.scenario_id for p in pairs}),
                "exclusion_reasons": dict(Counter(e["reason"] for e in exclusions)),
                "repeat_direction_agreement": sum(v[0] for v in totals.values()) / len(pairs)
                if pairs
                else None,
                "agreement_confidence_interval": interval,
                "bootstrap_unit": "transaction",
                "jointly_eligible_unordered_pairs_before_cap": len(jointly_eligible),
                "cross_profile_reversals_before_cap": reversals,
                "reversal_fraction": reversals / len(jointly_eligible)
                if jointly_eligible
                else None,
            }
        )
    return result
