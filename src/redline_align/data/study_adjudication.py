"""Validate recorded objective exclusions without changing any original label."""

import json
from datetime import date
from pathlib import Path

from redline_align.artifacts import read_jsonl
from redline_align.prompts import context_payload
from redline_align.schemas import Candidate, PreferencePair, Scenario
from redline_align.training.bundle import sha256


def apply_disposition(
    source: Path, packet_path: Path, review_paths: list[Path], decision_path: Path
) -> tuple[list[PreferencePair], list[dict]]:
    """Apply recorded objective exclusions while preserving original labels."""

    decision = json.loads(decision_path.read_text())
    if (
        decision.get("kind") != "author_objective_disposition"
        or decision.get("status") != "approved"
    ):
        raise ValueError("An explicit recorded author disposition is required")
    reviews = [json.loads(path.read_text()) for path in review_paths]
    if decision.get("decision_maker") not in {review["reviewer"] for review in reviews}:
        raise ValueError("Record the deciding author; do not infer another reviewer's agreement")
    date.fromisoformat(decision["decision_date"])
    if not decision.get("answer", "").strip():
        raise ValueError("Preserve the author's original disposition answer")
    if (
        decision.get("packet_sha256") != sha256(packet_path)
        or decision.get("source_pairs_sha256") != sha256(source / "pairs.jsonl")
        or decision.get("review_sha256") != [sha256(path) for path in review_paths]
    ):
        raise ValueError("Disposition must bind the exact packet, pairs and review versions")
    packet = json.loads(packet_path.read_text())
    items = {item["item_id"]: item for item in packet["items"]}
    contexts = {
        scenario.id: context_payload(scenario)
        for scenario in read_jsonl(source / "scenarios.jsonl", Scenario)
    }
    candidates = read_jsonl(source / "candidates.jsonl", Candidate)
    concerns: dict[str, set[str]] = {}
    for review in reviews:
        for row in review["items"]:
            if row["scenario"] != "C":
                raise ValueError("Scenario concerns need a separate scenario disposition")
            for letter in ("A", "B"):
                if row[letter] == "V":
                    continue
                item = items[row["item_id"]]
                matches = [
                    candidate.id
                    for candidate in candidates
                    if contexts[candidate.scenario_id] == item["context"]
                    and candidate.revision.replacement_clause == item[letter]["replacement_clause"]
                ]
                if len(matches) != 1:
                    raise ValueError(
                        "Each reviewed clause must resolve to exactly one source candidate"
                    )
                concerns.setdefault(matches[0], set()).add(f"{row['item_id']} {letter}")
    cases = decision.get("cases", [])
    excluded = [candidate for case in cases for candidate in case.get("candidate_ids", [])]
    if len(excluded) != len(set(excluded)) or set(excluded) != set(concerns):
        raise ValueError(
            "Disposition must cover exactly the objective concerns, without extra exclusions"
        )
    if any(
        case.get("disposition") != "exclude_candidate" or not case.get("reason") for case in cases
    ):
        raise ValueError("This path requires explicit, reasoned candidate exclusions")
    pairs = read_jsonl(source / "pairs.jsonl", PreferencePair)
    retained, removed = [], []
    reasons = {candidate: case for case in cases for candidate in case["candidate_ids"]}
    for pair in pairs:
        affected = sorted({pair.chosen_id, pair.rejected_id} & set(excluded))
        if affected:
            removed.append(
                {
                    "pair_id": pair.id,
                    "scenario_id": pair.scenario_id,
                    "excluded_candidate_ids": affected,
                    "case_ids": [reasons[candidate]["case_id"] for candidate in affected],
                    "review_occurrences": sorted({ref for c in affected for ref in concerns[c]}),
                }
            )
        else:
            retained.append(pair)
    if not removed:
        raise ValueError("The approved exclusions must affect at least one existing pair")
    return retained, removed
