"""Pure scoring for the v2 endpoints: manipulation check, identity, E1, E2 and reversal accuracy."""

from collections.abc import Callable, Hashable, Iterable

from redline_align.data.splits import normalize_text
from redline_align.schemas import ProfileId
from redline_align.v2.schemas import (
    ClauseOutput,
    DirectionJudgment,
    PreferenceJudgment,
    Reversal,
)

PROFILES: tuple[ProfileId, ...] = ("protect", "close")
COMBINATIONS = ("mean", "categorical")


def same_clause(a: ClauseOutput, b: ClauseOutput) -> bool:
    """True when both clauses are ok and equal after normalize_text."""
    return (
        a.status == "ok"
        and b.status == "ok"
        and normalize_text(a.clause) == normalize_text(b.clause)
    )


def _share(n: int, d: int) -> float:
    return n / d if d else 0.0


def index_outputs(
    outputs: Iterable[ClauseOutput],
    key: Callable[[ClauseOutput], Hashable] = lambda o: (o.scenario_id, o.profile),
) -> dict:
    """Map key(output) to the output, by default (scenario, profile); a duplicate key raises."""
    index: dict = {}
    for o in outputs:
        k = key(o)
        if k in index:
            raise ValueError(f"duplicate output for {k}")
        index[k] = o
    return index


def manipulation_check(
    policy: list[ClauseOutput],
    base: list[ClauseOutput],
    scenario_ids: list[str],
    *,
    min_changed: float,
    min_profile_diff: float,
) -> dict:
    """Share of (scenario, profile) inputs changed from base; share of scenarios split by profile.

    A non-ok policy output never counts as changed.
    [GUESS] a non-ok base with an ok policy output counts as changed, as in v1.
    """
    pol, bas = index_outputs(policy), index_outputs(base)
    grid = [(s, p) for s in scenario_ids for p in PROFILES]
    missing_policy = sum(key not in pol for key in grid)
    missing_base = sum(key not in bas for key in grid)
    if missing_policy or missing_base:
        raise ValueError(
            f"missing outputs for the expected grid: {missing_policy} policy, {missing_base} base"
        )
    n_changed = sum(pol[k].status == "ok" and not same_clause(pol[k], bas[k]) for k in grid)
    n_profile_diff = sum(
        pol[(s, "protect")].status == "ok"
        and pol[(s, "close")].status == "ok"
        and not same_clause(pol[(s, "protect")], pol[(s, "close")])
        for s in scenario_ids
    )
    share_changed = _share(n_changed, len(grid))
    share_profile_diff = _share(n_profile_diff, len(scenario_ids))
    pass_changed = share_changed >= min_changed
    pass_profile_diff = share_profile_diff >= min_profile_diff
    return {
        "n_inputs": len(grid),
        "n_changed": n_changed,
        "share_changed": share_changed,
        "n_contexts": len(scenario_ids),
        "n_profile_diff": n_profile_diff,
        "share_profile_diff": share_profile_diff,
        "pass_changed": pass_changed,
        "pass_profile_diff": pass_profile_diff,
        "passed": pass_changed and pass_profile_diff,
    }


def identity_rate(a: list[ClauseOutput], b: list[ClauseOutput]) -> tuple[int, int]:
    """(identical, total) clauses over keys whose two drafts are both ok.

    [GUESS] failed drafts leave the denominator, so the rate is over usable comparisons only.
    """
    left, right = index_outputs(a), index_outputs(b)
    if left.keys() != right.keys():
        raise ValueError("identity_rate needs the same (scenario, profile) keys in both lists")
    keys = [k for k in left if left[k].status == "ok" and right[k].status == "ok"]
    return sum(same_clause(left[k], right[k]) for k in keys), len(keys)


def _e1_pairs(outputs: list[ClauseOutput], policy_id: str, scenario_ids: list[str]) -> dict:
    """Index of the policy's drafts by (scenario, profile); raises when one is missing."""
    index = index_outputs(o for o in outputs if o.policy_id == policy_id)
    missing = sum((s, p) not in index for s in scenario_ids for p in PROFILES)
    if missing:
        raise ValueError(f"missing {missing} Protect/Close drafts for {policy_id}")
    return index


def e1_identical(outputs: list[ClauseOutput], policy_id: str, scenario_ids: list[str]) -> set[str]:
    """Scenarios whose Protect and Close drafts are both ok and equal; no judge is called."""
    index = _e1_pairs(outputs, policy_id, scenario_ids)
    return {
        s
        for s in scenario_ids
        if index[(s, "protect")].status == "ok"
        and index[(s, "close")].status == "ok"
        and same_clause(index[(s, "protect")], index[(s, "close")])
    }


def e1_failed(outputs: list[ClauseOutput], policy_id: str, scenario_ids: list[str]) -> set[str]:
    """Scenarios where the Protect or the Close draft is not ok: scored 0, no judge called.

    [GUESS] a failed draft in either profile fails the whole context.
    """
    index = _e1_pairs(outputs, policy_id, scenario_ids)
    return {
        s
        for s in scenario_ids
        if index[(s, "protect")].status != "ok" or index[(s, "close")].status != "ok"
    }


def _combine(orders: list[float | None], combine: str) -> float | None:
    """Mean of the two display orders, or the common value when they agree (else 0.5)."""
    if None in orders:
        return None
    if combine == "mean":
        return sum(orders) / len(orders)
    return orders[0] if orders[0] == orders[1] else 0.5


def _e1_order_score(j: DirectionJudgment | None, by_id: dict[str, ClauseOutput]) -> float | None:
    """1 if Protect is judged more protective, 0 for Close, 0.5 for a tie, None if missing."""
    if j is None or j.status != "ok":
        return None
    if j.verdict == "tie":
        return 0.5
    protect_side = "left" if by_id[j.left_output_id].profile == "protect" else "right"
    return 1.0 if j.verdict == protect_side else 0.0


def score_e1(
    judgments: list[DirectionJudgment],
    outputs: list[ClauseOutput],
    identical: set[str],
    policy_id: str,
    judge: str,
    combine: str,
    *,
    identical_score: float,
    failed: set[str] = frozenset(),
) -> dict[str, float | None]:
    """Per scenario: 0 for failed, identical_score for identical, else both orders combined.

    identical_score is study.evaluation.e1_identical_score; a value of 0 lets a policy gain on E1
    merely by producing different text, so the analysis also reports e1_differing_only.
    Scenarios without any judgment are absent; paired_difference reports them as incomplete.
    """
    if combine not in COMBINATIONS:
        raise ValueError(f"unknown order combination {combine!r}")
    by_id = index_outputs([o for o in outputs if o.policy_id == policy_id], key=lambda o: o.id)
    orders: dict[str, dict[str, DirectionJudgment]] = {}
    for j in judgments:
        if j.judge != judge or j.left_output_id not in by_id or j.right_output_id not in by_id:
            continue
        seen = orders.setdefault(j.scenario_id, {})
        if j.order in seen:
            raise ValueError(f"duplicate E1 judgment for {policy_id} {j.scenario_id} {j.order}")
        seen[j.order] = j
    scores: dict[str, float | None] = dict.fromkeys(failed, 0.0) | dict.fromkeys(
        identical, identical_score
    )
    for scenario_id, by_order in orders.items():
        if scenario_id in identical or scenario_id in failed:
            continue
        scores[scenario_id] = _combine(
            [_e1_order_score(by_order.get(o), by_id) for o in ("forward", "reversed")], combine
        )
    return scores


def e1_differing_only(
    scores: dict[str, float | None], scenario_ids: list[str], excluded: set[str]
) -> dict[str, float | None]:
    """E1 scores of the scenarios not in excluded (identical or failed): the sensitivity analysis.

    Dropping identical scenarios removes the identical_score floor, so a gain here cannot come
    from producing different text.
    """
    return {s: scores.get(s) for s in scenario_ids if s not in excluded}


def split_counts(orders: list[tuple[float | None, float | None]]) -> dict[str, int]:
    """Items judged in both orders, split into order flips (0 vs 1) and ties (one 0.5 verdict)."""
    both = [(a, b) for a, b in orders if a is not None and b is not None]
    flips = sum({a, b} == {0.0, 1.0} for a, b in both)
    ties = sum(a != b and 0.5 in (a, b) for a, b in both)
    return {"n_both_orders": len(both), "n_split_flip": flips, "n_split_tie": ties}


def paired_difference(
    scores_by_policy: dict[str, dict[str, float | None]],
    conditional_ids: list[str],
    pooled_ids: list[str],
    scenario_ids: list[str],
) -> tuple[dict[str, float], list[str]]:
    """Per expected scenario: mean over conditional runs minus mean over pooled runs.

    Returns (differences for complete scenarios, sorted ids of incomplete scenarios).
    """
    diffs: dict[str, float] = {}
    incomplete: list[str] = []
    for scenario_id in sorted(scenario_ids):
        cond = [scores_by_policy.get(p, {}).get(scenario_id) for p in conditional_ids]
        pooled = [scores_by_policy.get(p, {}).get(scenario_id) for p in pooled_ids]
        if None in cond or None in pooled:
            incomplete.append(scenario_id)
            continue
        diffs[scenario_id] = sum(cond) / len(cond) - sum(pooled) / len(pooled)
    return diffs, incomplete


def paired_difference_bounds(
    scores_by_policy: dict[str, dict[str, float | None]],
    conditional_ids: list[str],
    pooled_ids: list[str],
    scenario_ids: list[str],
) -> tuple[float, float]:
    """(lower, upper) missing-outcome bounds on the mean conditional-minus-pooled gap, NOT a CI.

    A missing conditional score counts as 0 for the lower bound and 1 for the upper; a missing
    pooled score counts as 1 for the lower and 0 for the upper.
    """
    if not scenario_ids:
        raise ValueError("no expected scenarios")
    lowers: list[float] = []
    uppers: list[float] = []
    for scenario_id in scenario_ids:
        cond = [scores_by_policy.get(p, {}).get(scenario_id) for p in conditional_ids]
        pooled = [scores_by_policy.get(p, {}).get(scenario_id) for p in pooled_ids]
        lowers.append(
            sum(0.0 if s is None else s for s in cond) / len(cond)
            - sum(1.0 if s is None else s for s in pooled) / len(pooled)
        )
        uppers.append(
            sum(1.0 if s is None else s for s in cond) / len(cond)
            - sum(0.0 if s is None else s for s in pooled) / len(pooled)
        )
    return sum(lowers) / len(lowers), sum(uppers) / len(uppers)


def comparison_score(
    j: PreferenceJudgment, a_is_left: bool, a_ok: bool = True, b_ok: bool = True
) -> float | None:
    """Policy a's score in one judged order: validity first, then preference; None if missing.

    A non-ok output is invalid whatever the judge says. Valid beats invalid, two invalid tie.
    """
    if j.winner is None:
        return None
    a_valid = bool(j.left_valid if a_is_left else j.right_valid) and a_ok
    b_valid = bool(j.right_valid if a_is_left else j.left_valid) and b_ok
    if a_valid != b_valid:
        return 1.0 if a_valid else 0.0
    if not a_valid or j.winner == "tie":
        return 0.5
    return 1.0 if j.winner == ("left" if a_is_left else "right") else 0.0


def score_e2(
    judgments: list[PreferenceJudgment],
    outputs: list[ClauseOutput],
    auto_tie: set[tuple[str, str]],
    policy_a: str,
    policy_b: str,
    judge: str,
    combine: str,
) -> dict[tuple[str, str], float | None]:
    """Per (scenario, profile) for policy a: orders combined; auto_tie 0.5, a missing order None."""
    if combine not in COMBINATIONS:
        raise ValueError(f"unknown order combination {combine!r}")
    by_id = index_outputs(outputs, key=lambda o: o.id)
    sides: dict[tuple[str, str], dict[bool, PreferenceJudgment]] = {}
    for j in judgments:
        left, right = by_id.get(j.left_output_id), by_id.get(j.right_output_id)
        if j.judge != judge or left is None or right is None:
            continue
        if (left.policy_id, right.policy_id) not in ((policy_a, policy_b), (policy_b, policy_a)):
            continue
        a_is_left = left.policy_id == policy_a
        seen = sides.setdefault((j.scenario_id, j.profile), {})
        if a_is_left in seen:
            raise ValueError(
                f"duplicate E2 judgment for {policy_a} vs {policy_b} {j.scenario_id} {j.profile}"
            )
        seen[a_is_left] = j

    scores: dict[tuple[str, str], float | None] = dict.fromkeys(auto_tie, 0.5)
    for key, by_side in sides.items():
        if key in auto_tie:
            continue
        orders = []
        for a_is_left in (True, False):
            j = by_side.get(a_is_left)
            if j is None:
                orders.append(None)
                continue
            a_out = by_id[j.left_output_id if a_is_left else j.right_output_id]
            b_out = by_id[j.right_output_id if a_is_left else j.left_output_id]
            orders.append(
                comparison_score(j, a_is_left, a_out.status == "ok", b_out.status == "ok")
            )
        scores[key] = _combine(orders, combine)
    return scores


def e2_auto_ties(
    outputs: list[ClauseOutput], policy_a: str, policy_b: str, scenario_ids: list[str]
) -> set[tuple[str, str]]:
    """(scenario, profile) pairs with both drafts not ok, or the same clause; no judge is called.

    These score 0.5 in score_e2, so judge_preferences must be told to skip them.
    """
    index = index_outputs(outputs, key=lambda o: (o.policy_id, o.scenario_id, o.profile))
    missing = sum(
        (p, s, q) not in index for p in (policy_a, policy_b) for s in scenario_ids for q in PROFILES
    )
    if missing:
        raise ValueError(f"missing {missing} drafts for {policy_a} or {policy_b}")
    ties = set()
    for s in scenario_ids:
        for profile in PROFILES:
            a, b = index[(policy_a, s, profile)], index[(policy_b, s, profile)]
            if (a.status != "ok" and b.status != "ok") or same_clause(a, b):
                ties.add((s, profile))
    return ties


def context_slots(
    scores_by_seed: dict[int | None, dict[tuple[str, str], float | None]],
    scenario_ids: list[str],
    profiles: tuple[ProfileId, ...] = PROFILES,
) -> dict[str, list[float | None]]:
    """Per expected scenario: one slot per (seed, profile), the input of stats.missing_bounds."""
    seeds = sorted(scores_by_seed, key=lambda s: (s is None, s or 0))
    return {
        s: [scores_by_seed[seed].get((s, p)) for seed in seeds for p in profiles]
        for s in sorted(scenario_ids)
    }


def reversal_accuracy(
    rewards: dict[tuple[str, str, str, str], float],
    reversals: list[Reversal],
    policy_id: str,
) -> tuple[float | None, dict[str, tuple[int, int]]]:
    """Share of (reversal, profile) items whose profile winner gets the strictly higher reward.

    rewards is keyed by (policy_id, scenario_id, profile, candidate_id). Ties count as incorrect;
    a missing reward raises KeyError. Returns (pooled share or None, per-scenario (correct, items)).
    """
    per_scenario: dict[str, list[bool]] = {}
    for pair in reversals:
        for profile in PROFILES:
            if profile == "protect":
                winner, loser = pair.protect_winner_id, pair.close_winner_id
            else:
                winner, loser = pair.close_winner_id, pair.protect_winner_id
            r_win = rewards[(policy_id, pair.scenario_id, profile, winner)]
            r_lose = rewards[(policy_id, pair.scenario_id, profile, loser)]
            per_scenario.setdefault(pair.scenario_id, []).append(r_win > r_lose)
    items = [ok for oks in per_scenario.values() for ok in oks]
    if not items:
        return None, {}
    return sum(items) / len(items), {s: (sum(oks), len(oks)) for s, oks in per_scenario.items()}
