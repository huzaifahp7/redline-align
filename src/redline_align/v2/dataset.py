"""Training rows, the no-reversal control and per-arm prompt views (DESIGN section 7)."""

import random
from collections import Counter, defaultdict
from collections.abc import Callable
from pathlib import Path

from redline_align.artifacts import digest
from redline_align.prompts import context_payload, render_prompt
from redline_align.schemas import Scenario
from redline_align.v2.config import V2Study
from redline_align.v2.schemas import PairLabel, Reversal, TrainingRow, source_variant

POOLED_TEXT = "Client priorities are unspecified."


def build_rows(
    labels: list[PairLabel],
    reversals: list[Reversal],
    assignments: dict[str, str],
    study: V2Study,
    *,
    split: str,
) -> list[TrainingRow]:
    """At most the cap of pairs per (scenario, profile): reversals first, then non-reversals.

    [GUESS] A reversal's strength is the weaker of its two labels. A reversal takes one slot in
    every profile of its context and is kept or dropped whole, so both of its rows stay together.
    Pairs beyond the cap are dropped and their pair ids never return as non-reversal rows.
    """
    labels, reversals = _scope(labels, reversals, assignments, split)
    by_key = {(lab.pair_id, lab.profile): lab for lab in labels}
    cap = study.labels.max_pairs_per_context_profile
    strength = {
        rev.pair_id: min(lab.strength for lab in _reversal_labels(rev, by_key)) for rev in reversals
    }
    kept_reversals: list[Reversal] = []
    per_context: Counter[str] = Counter()
    for rev in sorted(reversals, key=lambda r: (r.scenario_id, -strength[r.pair_id], r.pair_id)):
        if per_context[rev.scenario_id] < cap:
            per_context[rev.scenario_id] += 1
            kept_reversals.append(rev)

    rows: list[TrainingRow] = []
    for rev in kept_reversals:
        sides = (
            ("protect", rev.protect_winner_id, rev.close_winner_id),
            ("close", rev.close_winner_id, rev.protect_winner_id),
        )
        for profile, winner, loser in sides:
            rows.append(_row(rev, profile, winner, loser, is_reversal=True))

    reversal_ids = {rev.pair_id for rev in reversals}
    groups: dict[tuple[str, str], list[PairLabel]] = defaultdict(list)
    for lab in labels:
        if lab.pair_id not in reversal_ids:
            groups[(lab.scenario_id, lab.profile)].append(lab)
    for (scenario_id, _), group in groups.items():
        group.sort(key=_strongest_first)
        room = cap - per_context[scenario_id]
        rows.extend(
            _row(lab, lab.profile, lab.winner_id, lab.loser_id, False) for lab in group[:room]
        )
    if not rows:
        raise ValueError(f"no rows for split {split!r} after scope and exclusions")
    return _ordered(rows)


def no_reversal_rows(
    labels: list[PairLabel],
    reversals: list[Reversal],
    assignments: dict[str, str],
    study: V2Study,
    *,
    split: str,
    main_rows: list[TrainingRow],
    seed: int,
) -> tuple[list[TrainingRow], int]:
    """Size-matched non-reversal control: every non-reversal main row, then round-robin fill.

    Fill draws from the split's other non-reversal labels, over (scenario, profile) groups in a
    seeded shuffled order, strongest first within a group, and never past the cap per group.
    Never padded: returns the shortfall.
    """
    source_variant([*labels, *reversals, *main_rows])
    labels, reversals = _scope(labels, reversals, assignments, split)
    cap = study.labels.max_pairs_per_context_profile
    kept = [row for row in main_rows if not row.is_reversal]
    taken = {(row.pair_id, row.profile) for row in kept}
    used = Counter((row.scenario_id, row.profile) for row in kept)
    reversal_ids = {rev.pair_id for rev in reversals}
    groups: dict[tuple[str, str], list[PairLabel]] = defaultdict(list)
    for lab in labels:
        if lab.pair_id not in reversal_ids and (lab.pair_id, lab.profile) not in taken:
            groups[(lab.scenario_id, lab.profile)].append(lab)
    keys = sorted(groups)
    random.Random(seed).shuffle(keys)
    queues = [sorted(groups[key], key=_strongest_first)[: cap - used[key]] for key in keys]
    depth = max((len(queue) for queue in queues), default=0)
    order = [queue[i] for i in range(depth) for queue in queues if i < len(queue)]
    target = len(main_rows)
    filled = [
        _row(lab, lab.profile, lab.winner_id, lab.loser_id, False)
        for lab in order[: target - len(kept)]
    ]
    rows = [*kept, *filled]
    return _ordered(rows), target - len(rows)


def reversal_share(rows: list[TrainingRow]) -> float:
    """Share of rows that come from reversal pairs (0.0 for no rows)."""
    if not rows:
        return 0.0
    return sum(row.is_reversal for row in rows) / len(rows)


def arm_views(
    rows: list[TrainingRow],
    scenarios: dict[str, Scenario],
    clause_of: dict[str, str],
    study: V2Study,
    prompt_dir: Path,
    *,
    seed: int,
    variant: str = "base",
    drop: frozenset[str] = frozenset(),
) -> dict[str, list[dict]]:
    """Render the conditional, pooled and shuffled arms over the same rows in one seeded order."""
    rows = [row for row in rows if row.id not in drop]
    random.Random(seed).shuffle(rows)
    shuffled = [row.profile for row in rows]
    random.Random(seed + 1).shuffle(shuffled)
    arms: dict[str, list[dict]] = {"conditional": [], "pooled": [], "shuffled": []}
    for row, shuffled_profile in zip(rows, shuffled, strict=True):
        shown = {"conditional": row.profile, "pooled": "unspecified", "shuffled": shuffled_profile}
        for arm, prompt_profile in shown.items():
            text = (
                POOLED_TEXT
                if prompt_profile == "unspecified"
                else study.profile_description(prompt_profile, variant)
            )
            arms[arm].append(
                {
                    "row_id": row.id,
                    "pair_id": row.pair_id,
                    "scenario_id": row.scenario_id,
                    "label_profile": row.profile,
                    "prompt_profile": prompt_profile,
                    "prompt": _policy_prompt(scenarios[row.scenario_id], prompt_dir, text),
                    "chosen": _completion(clause_of[row.chosen_id]),
                    "rejected": _completion(clause_of[row.rejected_id]),
                }
            )
    return arms


def overlength_row_ids(
    rows: list[TrainingRow],
    scenarios: dict[str, Scenario],
    clause_of: dict[str, str],
    study: V2Study,
    prompt_dir: Path,
    sequence_length: Callable[[list[dict], list[dict]], int],
    maximum: int,
    *,
    variant: str = "base",
) -> list[str]:
    """Ids of rows whose chosen or rejected completion exceeds maximum under any policy prompt.

    Any profile prompt may appear on any row (the shuffled arm), so the protect, close and
    pooled prompts all count, whatever the row's own profile. Independent of any seed.
    """
    texts = [
        study.profile_description("protect", variant),
        study.profile_description("close", variant),
        POOLED_TEXT,
    ]
    too_long = set()
    for row in rows:
        completions = [
            _completion(clause_of[row.chosen_id]),
            _completion(clause_of[row.rejected_id]),
        ]
        if any(
            sequence_length(
                _policy_prompt(scenarios[row.scenario_id], prompt_dir, text), completion
            )
            > maximum
            for text in texts
            for completion in completions
        ):
            too_long.add(row.id)
    return sorted(too_long)


def _policy_prompt(scenario: Scenario, prompt_dir: Path, profile_text: str) -> list[dict]:
    """Render the policy prompt for one context and one profile description as a user message."""
    return [
        {
            "role": "user",
            "content": render_prompt(
                prompt_dir,
                "policy.jinja",
                context=context_payload(scenario),
                profile_description=profile_text,
            ),
        }
    ]


def _completion(clause: str) -> list[dict]:
    """Wrap a clause as the assistant message of a training pair."""
    return [{"role": "assistant", "content": clause}]


def _scope(
    labels: list[PairLabel],
    reversals: list[Reversal],
    assignments: dict[str, str],
    split: str,
) -> tuple[list[PairLabel], list[Reversal]]:
    """Keep the records of the requested split's scenarios; one source only."""
    if split not in ("train", "validation"):
        raise ValueError(f"split must be 'train' or 'validation', got {split!r}")
    source_variant([*labels, *reversals])

    def keep(record: PairLabel | Reversal) -> bool:
        return assignments.get(record.scenario_id) == split

    return [lab for lab in labels if keep(lab)], [rev for rev in reversals if keep(rev)]


def _reversal_labels(rev: Reversal, by_key: dict[tuple[str, str], PairLabel]) -> list[PairLabel]:
    """The protect and close labels of a reversal, each naming the winner the reversal records."""
    found = []
    for profile, winner in (("protect", rev.protect_winner_id), ("close", rev.close_winner_id)):
        lab = by_key.get((rev.pair_id, profile))
        if lab is None or lab.winner_id != winner:
            raise ValueError(f"reversal pair {rev.pair_id!r} lacks a matching {profile} label")
        found.append(lab)
    return found


def _strongest_first(lab: PairLabel) -> tuple[float, str]:
    return (-lab.strength, lab.pair_id)


def _row(
    record: PairLabel | Reversal, profile: str, chosen: str, rejected: str, is_reversal: bool
) -> TrainingRow:
    return TrainingRow(
        id=digest([record.source, record.variant, record.pair_id, profile])[:24],
        pair_id=record.pair_id,
        scenario_id=record.scenario_id,
        profile=profile,
        source=record.source,
        variant=record.variant,
        chosen_id=chosen,
        rejected_id=rejected,
        is_reversal=is_reversal,
    )


def _ordered(rows: list[TrainingRow]) -> list[TrainingRow]:
    rows.sort(key=lambda row: row.id)
    if len({row.id for row in rows}) != len(rows):
        raise ValueError("duplicate training row ids: a pair has more than one label per profile")
    return rows
