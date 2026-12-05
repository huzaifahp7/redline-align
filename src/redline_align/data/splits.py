"""Deterministic, stratified splitting of distinct transaction briefs."""

import random
import re
from collections import Counter, defaultdict
from difflib import SequenceMatcher

from redline_align.artifacts import digest
from redline_align.schemas import Scenario, Split


def normalize_text(text: str) -> str:
    """Normalize clause text for deterministic duplicate screening."""

    return re.sub(r"\s+", " ", text.casefold()).strip()


def scenario_fingerprint(scenario: Scenario) -> str:
    """Ignore identifiers when identifying duplicated experimental inputs."""
    content = scenario.model_dump(exclude={"id", "transaction_id", "duplicate_group"})
    return digest(content)


def find_near_duplicates(scenarios: list[Scenario], threshold: float = 0.92) -> list[dict]:
    """Flag text similarity for review before splitting; never silently delete a brief."""
    if not 0 < threshold <= 1:
        raise ValueError("Similarity threshold must lie in (0, 1]")
    text = {
        s.id: normalize_text(" ".join([s.original_clause, s.counterparty_edit, s.deal_facts]))
        for s in scenarios
    }
    matches = []
    for i, left in enumerate(scenarios):
        for right in scenarios[i + 1 :]:
            matcher = SequenceMatcher(None, text[left.id], text[right.id], autojunk=False)
            # Both are guaranteed upper bounds on the same ordered ratio. They only
            # skip pairs that cannot reach the threshold; the screening rule is unchanged.
            if matcher.real_quick_ratio() < threshold or matcher.quick_ratio() < threshold:
                continue
            similarity = matcher.ratio()
            if similarity >= threshold:
                matches.append({"left": left.id, "right": right.id, "similarity": similarity})
    return matches


def validate_partitions(scenarios: list[Scenario], assignments: dict[str, Split]) -> None:
    """Reject omissions, unknown IDs, and transaction/duplicate leakage across splits."""
    if len({s.id for s in scenarios}) != len(scenarios):
        raise ValueError("Scenario IDs must be unique")
    if set(assignments) != {s.id for s in scenarios}:
        raise ValueError("Assignments must cover exactly the scenario IDs")
    if set(assignments.values()) - {"train", "validation", "test"}:
        raise ValueError("Unknown split")
    for key in (lambda s: s.transaction_id, lambda s: s.duplicate_group, scenario_fingerprint):
        seen: dict[str, Split] = {}
        for scenario in scenarios:
            group = key(scenario)
            split = assignments[scenario.id]
            if group in seen and seen[group] != split:
                raise ValueError(f"Related scenarios cross partitions: {scenario.id}")
            seen[group] = split


def assign_splits(
    scenarios: list[Scenario], counts: dict[Split, int], seed: int
) -> dict[str, Split]:
    """Split a deduplicated corpus with one decision per transaction.

    Allocate each split proportionally across the remaining issue-family strata,
    using largest remainders and a stable family ordering for rounding ties.
    """
    if set(counts) != {"train", "validation", "test"} or any(n < 0 for n in counts.values()):
        raise ValueError("Provide nonnegative train, validation, and test counts")
    if sum(counts.values()) != len(scenarios) or not scenarios:
        raise ValueError("Split counts must sum to the nonempty corpus size")
    for key in (lambda s: s.id, lambda s: s.transaction_id, lambda s: s.duplicate_group):
        values = [key(s) for s in scenarios]
        if len(set(values)) != len(values):
            raise ValueError("Resolve repeated transactions/duplicate groups before splitting")
    if len({scenario_fingerprint(s) for s in scenarios}) != len(scenarios):
        raise ValueError("Resolve exact duplicate scenarios before splitting")
    rng = random.Random(seed)
    strata: dict[str, list[str]] = defaultdict(list)
    for scenario in sorted(scenarios, key=lambda s: s.id):
        strata[scenario.issue_family].append(scenario.id)
    for family in sorted(strata):
        rng.shuffle(strata[family])
    assignments: dict[str, Split] = {}
    for split in ("train", "validation", "test"):
        total = sum(len(items) for items in strata.values())
        if total == 0:
            break
        targets = {family: counts[split] * len(items) / total for family, items in strata.items()}
        quotas = {family: int(target) for family, target in targets.items()}
        remainder = counts[split] - sum(quotas.values())
        ranked = sorted(targets, key=lambda f: (-(targets[f] - quotas[f]), f))
        for family in ranked[:remainder]:
            quotas[family] += 1
        for family in sorted(strata):
            n = quotas[family]
            for scenario_id in strata[family][:n]:
                assignments[scenario_id] = split
            strata[family] = strata[family][n:]
    validate_partitions(scenarios, assignments)
    if any(Counter(assignments.values())[split] != n for split, n in counts.items()):
        raise ValueError("Unable to satisfy declared split sizes")
    return assignments
