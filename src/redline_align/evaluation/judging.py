"""Randomized presentation with stable mappings back to model identities."""

import random

from redline_align.schemas import Judgment


def balanced_orders(case_ids: list[str], seed: int) -> dict[str, bool]:
    """Return swap flags with at most one extra case in either presentation order."""
    if len(set(case_ids)) != len(case_ids):
        raise ValueError("Comparison case IDs must be unique")
    ids = sorted(case_ids)
    random.Random(seed).shuffle(ids)
    return {case_id: i < len(ids) // 2 for i, case_id in enumerate(ids)}


def canonical_judgment(
    *, swapped: bool, a_valid: bool, b_valid: bool, winner: str, **metadata: object
) -> Judgment:
    """Undo blinding, then enforce validity precedence independent of judge preference."""
    if winner not in {"A", "B", "tie"}:
        raise ValueError("Judge winner must be A, B, or tie")
    # Apply hard constraints before comparing preferences.
    if a_valid != b_valid:
        winner = "A" if a_valid else "B"
    elif not a_valid:
        winner = "tie"
    mapping = {"A": "right" if swapped else "left", "B": "left" if swapped else "right"}
    return Judgment(
        **metadata,
        status="ok",
        winner="tie" if winner == "tie" else mapping[winner],
        left_valid=b_valid if swapped else a_valid,
        right_valid=a_valid if swapped else b_valid,
    )
