"""Select pilot review items before scoring, without exposing models or AI labels."""

import json
import random
from collections import defaultdict
from pathlib import Path

from redline_align.artifacts import atomic_write, digest, write_json
from redline_align.prompts import context_payload
from redline_align.schemas import Candidate, Scenario


def write_review_packet(
    output: Path, scenarios: list[Scenario], candidates: list[Candidate], *, seed: int
) -> dict:
    """Freeze one random complete context per issue and two random candidates each.

    This development audit is selected without validity grades or preference gaps.
    Existing packets are preserved; changed input records require a new directory.
    """
    source_fingerprint = digest(
        {
            "scenarios": [s.model_dump() for s in sorted(scenarios, key=lambda s: s.id)],
            "candidates": [c.model_dump() for c in sorted(candidates, key=lambda c: c.id)],
            "seed": seed,
        }
    )
    private_path = output / "mapping.private.json"
    if private_path.exists():
        saved = json.loads(private_path.read_text())
        if saved["source_fingerprint"] != source_fingerprint:
            raise ValueError("Review inputs changed; preserve annotations in a new directory")
        if not all((output / name).exists() for name in ("packet.json", "packet.md")):
            raise ValueError("Review packet is incomplete; inspect its existing files")
        return {"ready": True, "items": len(saved["mapping"])}

    by_scenario = defaultdict(list)
    for candidate in sorted(candidates, key=lambda c: c.id):
        by_scenario[candidate.scenario_id].append(candidate)
    families = ("confidentiality", "liability", "payment", "termination")
    available = {
        family: [
            s
            for s in sorted(scenarios, key=lambda s: s.id)
            if s.issue_family == family and len(by_scenario[s.id]) == 4
        ]
        for family in families
    }
    missing = [family for family, rows in available.items() if not rows]
    if missing:
        status = {"ready": False, "missing_complete_issue_families": missing}
        write_json(output / "selection_status.json", status)
        return status

    if any((output / name).exists() for name in ("packet.json", "packet.md")):
        raise ValueError("Unmapped review packet exists; inspect it before writing")
    rng = random.Random(seed)
    items, mapping = [], []
    for index, family in enumerate(families, start=1):
        scenario = rng.choice(available[family])
        selected = rng.sample(by_scenario[scenario.id], 2)
        review_id = f"R{index}"
        items.append(
            {
                "review_id": review_id,
                "context": context_payload(scenario),
                "candidates": {
                    label: candidate.revision.replacement_clause
                    for label, candidate in zip(("A", "B"), selected, strict=True)
                },
            }
        )
        mapping.append(
            {
                "review_id": review_id,
                "scenario_id": scenario.id,
                "candidate_ids": {
                    label: candidate.id
                    for label, candidate in zip(("A", "B"), selected, strict=True)
                },
            }
        )

    instructions = (
        "Label separately before viewing AI results or discussing with another reviewer. "
        "Scenario: C coherent, A ambiguous, X contradictory. For each candidate: "
        "V valid, I invalid, U uncertain, with constraint IDs and evidence. "
        "If scenario C and both candidates V, rank A/B/T(tie)/U(uncertain) under "
        "Protect (represented-party downside protection) and Close (commercially "
        "reasonable closure), within the same mandatory constraints. Otherwise SKIP "
        "preferences. Give low/medium/high confidence and your reasoning. Do not "
        "force profiles to disagree. Record reviewer identity and any prior exposure. "
        "These reviews describe pilot data quality. Professional validation remains separate."
    )
    packet = {
        "schema_version": 1,
        "selection_seed": seed,
        "selection": "One random complete context per issue, two random candidates; before scoring",
        "instructions": instructions,
        "items": items,
    }
    lines = ["# Pilot review packet", "", instructions, ""]
    for item in items:
        lines.extend([f"## {item['review_id']}", ""])
        for field, value in item["context"].items():
            lines.extend([f"**{field.replace('_', ' ')}**", ""])
            if field == "hard_constraints":
                lines.extend(f"- {c['id']}: {c['text']}" for c in value)
            else:
                lines.append(str(value))
            lines.append("")
        for label, clause in item["candidates"].items():
            lines.extend([f"**Candidate {label}**", "", clause, ""])
        lines.extend(
            [
                "Labels: scenario=__; A=__; B=__; Protect=__; Close=__",
                "",
                "Evidence/constraint IDs: __; confidence: __; reviewer: __",
                "",
            ]
        )
    write_json(output / "packet.json", packet)
    atomic_write(output / "packet.md", "\n".join(lines))
    write_json(
        private_path,
        {
            "source_fingerprint": source_fingerprint,
            "selection_seed": seed,
            "original_packet_digest": digest(packet),
            "mapping": mapping,
        },
    )
    status = {"ready": True, "items": len(items)}
    write_json(output / "selection_status.json", status)
    return status
