"""Profile weighting, margin calibration, and auditable pair construction."""

from decimal import Decimal
from itertools import combinations

from redline_align.artifacts import digest
from redline_align.config import Profile, Study
from redline_align.data.splits import normalize_text
from redline_align.schemas import Assessment, Candidate, PreferencePair, Scenario


def weighted_score(assessment: Assessment, profile: Profile) -> Decimal:
    """Normalize 0/1/2 grades; decimals make the strict margin boundary exact."""
    return sum(
        Decimal(str(profile.weights[name])) * Decimal(grade) / 2
        for name, grade in assessment.scores.model_dump().items()
    )


def build_pairs(
    scenarios: list[Scenario],
    candidates: list[Candidate],
    assessments: list[Assessment],
    study: Study,
    margin: float,
) -> tuple[list[PreferencePair], list[dict]]:
    """Select up to K largest eligible gaps per context/profile, retaining exclusions."""
    if margin not in study.preferences.margin_options:
        raise ValueError("Use a predeclared margin")
    context = {s.id: s for s in scenarios}
    candidate_map = {c.id: c for c in candidates}
    score_map = {a.candidate_id: a for a in assessments}
    if len(context) != len(scenarios) or len(candidate_map) != len(candidates):
        raise ValueError("Duplicate scenario or candidate IDs")
    if len(score_map) != len(assessments) or set(score_map) != set(candidate_map):
        raise ValueError("Provide exactly one assessment per candidate for this scoring pass")
    for candidate in candidates:
        if candidate.scenario_id not in context:
            raise ValueError(f"Unknown scenario for candidate {candidate.id}")
        expected = {c.id for c in context[candidate.scenario_id].hard_constraints}
        if {c.constraint_id for c in score_map[candidate.id].constraint_checks} != expected:
            raise ValueError(f"Incomplete constraint assessment: {candidate.id}")
    pairs, exclusions = [], []
    for scenario in sorted(scenarios, key=lambda s: s.id):
        eligible, seen = [], set()
        for candidate in sorted(candidates, key=lambda c: c.id):
            if candidate.scenario_id != scenario.id:
                continue
            clause = normalize_text(candidate.revision.replacement_clause)
            reason = None
            if not score_map[candidate.id].valid:
                reason = "invalid_or_uncertain"
            elif clause in seen:
                reason = "duplicate_clause"
            if reason:
                exclusions.append({"candidate_id": candidate.id, "reason": reason})
                continue
            seen.add(clause)
            eligible.append(candidate)
        for profile_id, profile in study.profiles.items():
            retained = []
            for left, right in combinations(eligible, 2):
                delta = weighted_score(score_map[left.id], profile) - weighted_score(
                    score_map[right.id], profile
                )
                if abs(delta) <= Decimal(str(margin)):
                    exclusions.append(
                        {
                            "scenario_id": scenario.id,
                            "profile": profile_id,
                            "candidate_ids": [left.id, right.id],
                            "reason": "gap_not_above_margin",
                            "gap": float(abs(delta)),
                        }
                    )
                    continue
                chosen, rejected = (left, right) if delta > 0 else (right, left)
                retained.append(
                    PreferencePair(
                        id=digest([scenario.id, profile_id, chosen.id, rejected.id, margin])[:24],
                        scenario_id=scenario.id,
                        transaction_id=scenario.transaction_id,
                        profile=profile_id,
                        chosen_id=chosen.id,
                        rejected_id=rejected.id,
                        assessment_ids=(score_map[chosen.id].id, score_map[rejected.id].id),
                        score_gap=float(abs(delta)),
                        margin=margin,
                    )
                )
            retained.sort(key=lambda p: (-p.score_gap, p.chosen_id, p.rejected_id))
            cap = study.preferences.max_pairs_per_context_profile
            pairs.extend(retained[:cap])
            exclusions.extend({"pair_id": p.id, "reason": "pair_cap"} for p in retained[cap:])
    return pairs, exclusions


def calibrate_margin(
    scenarios: list[Scenario],
    candidates: list[Candidate],
    first: list[Assessment],
    repeat: list[Assessment],
    study: Study,
) -> dict:
    """Check first-pass retained pairs against a separate repeat without reselection.

    A repeat tie or validity failure is disagreement. Repeats need not exceed the
    margin; the agreement target concerns direction, not repeated selection.
    """
    repeats = {a.candidate_id: a for a in repeat}
    if {a.provenance.request_id for a in first} & {a.provenance.request_id for a in repeat}:
        raise ValueError("Calibration passes must use independent request IDs")
    if len(repeats) != len(repeat) or set(repeats) != {c.id for c in candidates}:
        raise ValueError("Repeat scoring must cover every candidate exactly once")
    # Validate the repeated pass against all context constraints as well.
    build_pairs(scenarios, candidates, repeat, study, study.preferences.fallback_margin)
    reports = []
    for margin in sorted(study.preferences.margin_options):
        pairs, _ = build_pairs(scenarios, candidates, first, study, margin)
        agree = 0
        for pair in pairs:
            chosen, rejected = repeats[pair.chosen_id], repeats[pair.rejected_id]
            if (
                chosen.valid
                and rejected.valid
                and weighted_score(chosen, study.profiles[pair.profile])
                > weighted_score(rejected, study.profiles[pair.profile])
            ):
                agree += 1
        distinct_pairs = {(p.scenario_id, *sorted([p.chosen_id, p.rejected_id])) for p in pairs}
        contexts = len({p.scenario_id for p in pairs})
        agreement = agree / len(pairs) if pairs else None
        qualifies = (
            len(distinct_pairs) >= study.preferences.min_calibration_pairs
            and contexts >= study.preferences.min_calibration_contexts
            and agreement is not None
            and agreement >= study.preferences.agreement_target
        )
        reports.append(
            {
                "margin": margin,
                "profile_pairs": len(pairs),
                "distinct_pairs": len(distinct_pairs),
                "contexts": contexts,
                "agreement": agreement,
                "qualifies": qualifies,
            }
        )
    passing = [r["margin"] for r in reports if r["qualifies"]]
    return {
        "selected_margin": min(passing) if passing else study.preferences.fallback_margin,
        "reliability_met": bool(passing),
        "interpretation": "confirmatory_eligible" if passing else "exploratory_only",
        "thresholds": reports,
    }
