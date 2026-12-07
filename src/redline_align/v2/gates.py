"""Pilot gates G1 and G2, the repair-or-stop decision and pilot selection (DESIGN section 6)."""

import random
from collections import defaultdict
from collections.abc import Collection
from itertools import zip_longest
from typing import Literal

from redline_align.schemas import Record, Scenario
from redline_align.v2.config import V2Study
from redline_align.v2.labels import find_reversals
from redline_align.v2.schemas import PairLabel, Source


class PilotResult(Record):
    """Record G1 reliability and G2 reversal coverage over one set of pilot contexts."""

    source: Source
    n_contexts: int
    g1_agree: int
    g1_total: int
    g1_rate: float
    g1_pass: bool
    n_reversals: int
    reversals_per_context: float
    share_contexts_with_reversal: float
    g2_pass: bool


def evaluate_pilot(
    labels: list[PairLabel],
    n_contexts: int,
    g1_agree: int,
    g1_total: int,
    study: V2Study,
    *,
    source: Source,
) -> PilotResult:
    """G1 and G2 over the pilot contexts; the denominator is n_contexts, not labelled contexts."""
    if n_contexts <= 0:
        raise ValueError("n_contexts must be positive")
    if any(lab.source != source for lab in labels):
        raise ValueError(f"labels must all come from source {source!r}")
    if len({lab.scenario_id for lab in labels}) > n_contexts:
        raise ValueError("labels cover more contexts than n_contexts; pass only pilot labels")
    reversals = find_reversals(labels)
    gates = study.gates
    g1_rate = g1_agree / g1_total if g1_total else 0.0
    per_context = len(reversals) / n_contexts
    share = len({r.scenario_id for r in reversals}) / n_contexts
    return PilotResult(
        source=source,
        n_contexts=n_contexts,
        g1_agree=g1_agree,
        g1_total=g1_total,
        g1_rate=g1_rate,
        g1_pass=g1_total > 0 and g1_rate >= gates.g1_min_agreement,
        n_reversals=len(reversals),
        reversals_per_context=per_context,
        share_contexts_with_reversal=share,
        g2_pass=(
            per_context >= gates.g2_min_reversals_per_context
            and share >= gates.g2_min_share_contexts
        ),
    )


def next_action(
    first: PilotResult,
    repair: PilotResult | None = None,
    *,
    repairable: bool = True,
) -> Literal["train", "repair", "stop"]:
    """Train, run the one prespecified repair after a G2 miss, or stop; G1 failure always stops."""
    if not first.g1_pass:
        return "stop"
    latest = repair if repair is not None else first
    if not latest.g1_pass:
        return "stop"
    if latest.g2_pass:
        return "train"
    return "repair" if repair is None and repairable else "stop"


class StudyStopped(RuntimeError):
    """Stop the study: the required source did not pass the pilot."""


def study_action(actions: dict[str, str], study: V2Study) -> tuple[list[str], list[str]]:
    """Return (sources to train, dropped sources); a source not marked "train" is dropped."""
    train = [source for source, action in actions.items() if action == "train"]
    dropped = [source for source, action in actions.items() if action != "train"]
    if study.gates.required_source not in train:
        raise StudyStopped(
            f"Required source {study.gates.required_source!r} did not pass the pilot"
        )
    return train, dropped


def deal_round_robin(by_family: dict[str, list[str]]) -> list[str]:
    """Ids dealt one per family in turn, families in sorted order."""
    return [
        cid
        for row in zip_longest(*(by_family[f] for f in sorted(by_family)))
        for cid in row
        if cid is not None
    ]


def select_pilot_contexts(
    scenarios: list[Scenario],
    assignments: dict[str, str],
    n: int,
    seed: int,
    exclude: Collection[str] = (),
) -> list[str]:
    """Pick n pilot-split scenarios, round-robin over issue families of a seeded shuffle."""
    excluded = set(exclude)
    by_family: dict[str, list[str]] = defaultdict(list)
    for s in scenarios:
        if assignments.get(s.id) == "pilot" and s.id not in excluded:
            by_family[s.issue_family].append(s.id)
    available = sum(len(ids) for ids in by_family.values())
    if available < n:
        raise ValueError(f"need {n} pilot scenarios, only {available} available")
    rng = random.Random(seed)
    for family in sorted(by_family):
        by_family[family].sort()
        rng.shuffle(by_family[family])
    return deal_round_robin(by_family)[:n]
