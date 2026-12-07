"""Pair labels from grades and rankings, reversals, agreement, signal table (DESIGN section 6)."""

from collections import defaultdict
from itertools import combinations
from statistics import mean
from typing import get_args

from redline_align.data.splits import normalize_text
from redline_align.schemas import ProfileId
from redline_align.v2.config import DIMENSIONS, V2Study
from redline_align.v2.schemas import (
    Aggregated,
    PairLabel,
    Ranking,
    Reversal,
    Source,
    Variant,
    pair_id,
    source_variant,
)

TIE_EPSILON = 1e-9
ORDERS = ("forward", "reversed")
PROFILES = get_args(ProfileId)


def utility(scores: dict[str, float], weights: dict[str, float]) -> float:
    """Eq. 1 on the weighted_score scale: sum of w * grade over the five dimensions, over 2."""
    return sum(weights[d] * scores[d] for d in DIMENSIONS) / 2


def distinct_valid(
    aggregated: list[Aggregated], clause_of: dict[str, str], study: V2Study
) -> dict[str, list[str]]:
    """Scenario id -> clause-distinct ids; invalid ones are dropped only under "exclude"."""
    exclude = study.invalid_clauses() == "exclude"
    by_scenario: dict[str, list[str]] = defaultdict(list)
    for agg in sorted(aggregated, key=lambda a: a.candidate_id):
        if agg.valid or not exclude:
            by_scenario[agg.scenario_id].append(agg.candidate_id)
    kept = {}
    for scenario_id, ids in sorted(by_scenario.items()):
        first_of_clause: dict[str, str] = {}
        for cid in ids:  # a later duplicate clause is dropped, as in v1's duplicate_clause rule
            first_of_clause.setdefault(normalize_text(clause_of[cid]), cid)
        kept[scenario_id] = sorted(first_of_clause.values())
    return kept


def grade_labels(
    aggregated_by_pass: list[list[Aggregated]],
    clause_of: dict[str, str],
    study: V2Study,
    source: Source,
    variant: Variant = "base",
    *,
    candidate_ids: list[str],
) -> list[PairLabel]:
    """Label pairs whose winner is the same strict winner in every pass, per profile."""
    if not aggregated_by_pass:
        return []
    pass_indexes = []
    for agg in aggregated_by_pass:
        found = {a.pass_index for a in agg}
        if len(found) != 1:
            raise ValueError("Each grading pass must carry exactly one pass_index")
        pass_indexes += found
    if len(set(pass_indexes)) != len(pass_indexes):
        raise ValueError("Grading passes must have distinct pass_index values")
    if any(a.regime != source for agg in aggregated_by_pass for a in agg):
        raise ValueError(f"Every aggregated record must have regime {source!r}")

    by_pass = [{a.candidate_id: a for a in agg} for agg in aggregated_by_pass]
    for found in by_pass:
        absent = [cid for cid in candidate_ids if cid not in found]
        if absent:
            raise ValueError(f"Candidates absent from a grading pass: {absent[:5]}")
    if study.invalid_clauses() == "exclude":
        shown = set.intersection(
            *({cid for cid, a in found.items() if a.valid} for found in by_pass)
        )
    else:
        shown = set(candidate_ids)
    kept = distinct_valid(
        [a for a in aggregated_by_pass[0] if a.candidate_id in shown], clause_of, study
    )

    labels: list[PairLabel] = []
    for scenario_id, ids in sorted(kept.items()):
        for a, b in combinations(ids, 2):
            for profile in sorted(study.profiles):
                weights = study.profiles[profile].weights
                gaps = [
                    utility(found[a].scores, weights) - utility(found[b].scores, weights)
                    for found in by_pass
                ]
                if any(abs(g) <= TIE_EPSILON for g in gaps) or len({g > 0 for g in gaps}) > 1:
                    continue
                winner, loser = (a, b) if gaps[0] > 0 else (b, a)
                labels.append(
                    PairLabel(
                        pair_id=pair_id(scenario_id, a, b),
                        scenario_id=scenario_id,
                        profile=profile,
                        source=source,
                        variant=variant,
                        winner_id=winner,
                        loser_id=loser,
                        strength=round(mean(abs(g) for g in gaps), 9),
                    )
                )
    return sorted(labels, key=lambda lab: (lab.pair_id, lab.profile))


def ranking_pairs(ranking: Ranking) -> dict[tuple[str, str], str]:
    """Winner of every unordered pair in one ranking, keyed by the sorted id pair."""
    return {tuple(sorted((a, b))): a for a, b in combinations(ranking.ranked_ids, 2)}


def _check_rankings(rankings: list[Ranking]) -> None:
    """Reject rankings from several judges, or a repeated scenario, profile, variant, order, rep."""
    if len({r.judge for r in rankings}) > 1:
        raise ValueError("Rankings must come from one judge")
    keys = [(r.scenario_id, r.profile, r.variant, r.order, r.repeat) for r in rankings]
    if len(set(keys)) != len(keys):
        raise ValueError("Duplicate ranking for (scenario, profile, variant, order, repeat)")


def _grid_groups(
    rankings: list[Ranking],
    variant: Variant,
    shown: dict[str, list[str]],
    cells: set[tuple[str, int]],
) -> dict[tuple[str, str], list[Ranking]]:
    """Group the variant's rankings by (scenario, profile); every grid cell must be present."""
    groups: dict[tuple[str, str], list[Ranking]] = defaultdict(list)
    for r in rankings:
        if r.variant != variant or (r.order, r.repeat) not in cells:
            continue
        if r.scenario_id not in shown:
            raise ValueError(f"Scenario {r.scenario_id!r} was not shown for ranking")
        if set(r.ranked_ids) != set(shown[r.scenario_id]):
            raise ValueError(f"Ranking {r.id!r} does not rank exactly the shown candidates")
        groups[(r.scenario_id, r.profile)].append(r)
    missing = [
        f"{scenario_id}/{profile}/{order}/{repeat}"
        for scenario_id in sorted(shown)
        for profile in PROFILES
        for order, repeat in sorted(cells)
        if (order, repeat)
        not in {(r.order, r.repeat) for r in groups.get((scenario_id, profile), [])}
    ]
    if missing:
        raise ValueError(f"{len(missing)} rankings missing, first: {missing[:5]}")
    return groups


def _labels_from_rankings(rankings: list[Ranking]) -> list[PairLabel]:
    """Label the pairs that every ranking orders the same way; strength is the mean rank gap."""
    winners = [ranking_pairs(r) for r in rankings]
    shared = set.intersection(*(set(w) for w in winners))
    first = rankings[0]
    labels = []
    for a, b in sorted(shared):
        chosen = {w[(a, b)] for w in winners}
        if len(chosen) > 1:
            continue
        winner = chosen.pop()
        loser = b if winner == a else a
        gap = mean(r.ranked_ids.index(loser) - r.ranked_ids.index(winner) for r in rankings)
        labels.append(
            PairLabel(
                pair_id=pair_id(first.scenario_id, a, b),
                scenario_id=first.scenario_id,
                profile=first.profile,
                source="listwise",
                variant=first.variant,
                winner_id=winner,
                loser_id=loser,
                strength=round(gap, 9),
            )
        )
    return labels


def listwise_labels(
    rankings: list[Ranking],
    study: V2Study,
    variant: Variant,
    shown: dict[str, list[str]],
    repeats: tuple[int, ...] = (0, 1),
) -> list[PairLabel]:
    """Pairs ordered the same way by every ranking of the repeats, in both display orders."""
    if len(repeats) != study.labels.ranking_repeats:
        raise ValueError("repeats must match labels.ranking_repeats in the study")
    _check_rankings(rankings)
    cells = {(order, repeat) for order in ORDERS for repeat in repeats}
    labels: list[PairLabel] = []
    for group in _grid_groups(rankings, variant, shown, cells).values():
        labels += _labels_from_rankings(group)
    return sorted(labels, key=lambda lab: (lab.pair_id, lab.profile))


def single_ranking_labels(
    rankings: list[Ranking], variant: Variant, repeat: int, shown: dict[str, list[str]]
) -> list[PairLabel]:
    """Labels from the forward-order ranking of one repeat (the independent G1 ranking)."""
    _check_rankings(rankings)
    labels: list[PairLabel] = []
    for group in _grid_groups(rankings, variant, shown, {("forward", repeat)}).values():
        labels += _labels_from_rankings(group)
    return sorted(labels, key=lambda lab: (lab.pair_id, lab.profile))


def find_reversals(labels: list[PairLabel]) -> list[Reversal]:
    """Pairs labelled under both profiles whose winners differ."""
    source_variant(labels)
    by_pair: dict[str, dict[str, PairLabel]] = defaultdict(dict)
    for lab in labels:
        by_pair[lab.pair_id][lab.profile] = lab
    reversals = []
    for per_profile in by_pair.values():
        if set(per_profile) != {"protect", "close"}:
            continue
        protect, close = per_profile["protect"], per_profile["close"]
        if protect.winner_id == close.winner_id:
            continue
        reversals.append(
            Reversal(
                pair_id=protect.pair_id,
                scenario_id=protect.scenario_id,
                source=protect.source,
                variant=protect.variant,
                protect_winner_id=protect.winner_id,
                close_winner_id=close.winner_id,
            )
        )
    return sorted(reversals, key=lambda r: r.pair_id)


def signal_table(
    labels: list[PairLabel], n_valid_pairs: int | None = None
) -> dict[str, int | None]:
    """Counts behind DESIGN's signal table; n_valid_pairs comes from the menus, not the labels."""
    reversals = find_reversals(labels)
    profiles_by_pair: dict[str, set[str]] = defaultdict(set)
    for lab in labels:
        profiles_by_pair[lab.pair_id].add(lab.profile)
    return {
        "labeled_pairs": len(profiles_by_pair),
        "valid_pairs": n_valid_pairs,
        "labeled_both_profiles": sum(p == {"protect", "close"} for p in profiles_by_pair.values()),
        "opposing": len(reversals),
        "contexts_with_reversal": len({r.scenario_id for r in reversals}),
        "protect_labels": sum(lab.profile == "protect" for lab in labels),
        "close_labels": sum(lab.profile == "close" for lab in labels),
    }


def agreement(labels: list[PairLabel], check: list[PairLabel]) -> tuple[int, int]:
    """Labels that check reproduces with the same winner; a label missing from check disagrees."""
    source_variant([*labels, *check])
    winners = {(lab.pair_id, lab.profile): lab.winner_id for lab in check}
    agree = sum(winners.get((lab.pair_id, lab.profile)) == lab.winner_id for lab in labels)
    return agree, len(labels)
