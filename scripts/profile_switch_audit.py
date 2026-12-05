"""Export the two prospectively selected profile-switch examples."""

import argparse
import json
from collections import Counter, defaultdict
from pathlib import Path

from redline_align.artifacts import write_json
from redline_align.evaluation.runner import load_inputs
from redline_align.training.bundle import sha256


def export(root, collection, design, generations, selection, destination):
    """Render the two prospectively selected examples and count profile-wise clause changes."""

    selected = json.loads(selection.read_text())
    if selected["design_sha256"] != sha256(design):
        raise ValueError("Example selection used a different evaluation design")
    plan, outputs, scenarios, study, hashes = load_inputs(root, collection, design, generations)
    paired = defaultdict(dict)
    for row in plan["outputs"]:
        paired[(row["transaction_id"], row["run_id"])][row["profile"]] = outputs[row["id"]]
    counts = Counter()
    for values in paired.values():
        if any(value.status != "ok" for value in values.values()):
            counts["pair_with_parse_failure"] += 1
        else:
            clauses = {value.revision.replacement_clause for value in values.values()}
            counts["identical_clause" if len(clauses) == 1 else "different_clause"] += 1
    text = [
        "# Profile-switch examples",
        "",
        "For each pair, assess whether the changed terms serve the stated priorities. "
        "Check both clauses against every common constraint. Record ties, ambiguity and "
        "drafting defects. Text changes alone do not establish useful control.",
    ]
    for index, row in enumerate(selected["examples"], 1):
        scenario = scenarios[row["scenario_id"]]
        text.extend(
            [
                "",
                f"## P{index:02d}",
                "",
                f"Represented party: {scenario.represented_party}",
                f"Original clause: {scenario.original_clause}",
                f"Counterparty edit: {scenario.counterparty_edit}",
                f"Deal facts: {scenario.deal_facts}",
                f"History: {scenario.history}",
                f"Negotiation stage: {scenario.negotiation_stage}",
                "",
                "Mandatory constraints:",
                "",
                *[f"- {c.id}: {c.text}" for c in scenario.hard_constraints],
            ]
        )
        for profile, oid in row["output_ids"].items():
            output = outputs[oid]
            if output.scenario_id != row["scenario_id"] or output.profile != profile:
                raise ValueError("Selected output identity changed")
            text.extend(
                [
                    "",
                    f"### {profile.capitalize()}",
                    "",
                    study.profiles[profile].description,
                    "",
                    "````text",
                    output.raw_text,
                    "````",
                ]
            )
    destination.mkdir(parents=True, exist_ok=True)
    packet = destination / "packet.md"
    content = "\n".join(text) + "\n"
    if packet.exists() and packet.read_text() != content:
        raise ValueError("Existing profile-switch packet differs")
    packet.write_text(content)
    write_json(
        destination / "manifest.json",
        {
            "selection_sha256": sha256(selection),
            "packet_sha256": sha256(packet),
            "output_sha256": hashes,
            "all_profile_pairs": len(paired),
            "clause_equality": dict(counts),
            "note": "Exact clause equality is descriptive. Substantive review remains separate.",
        },
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("collection", "design", "generations", "selection", "destination"):
        parser.add_argument(f"--{name}", type=Path, required=True)
    args = parser.parse_args()
    export(Path.cwd(), **vars(args))
