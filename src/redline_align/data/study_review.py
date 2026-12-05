"""Blinded author audit packets and an explicit, provenance-preserving study freeze."""

import argparse
import json
import random
import shutil
from datetime import date
from pathlib import Path

import yaml

from redline_align.artifacts import canonical_json, digest, read_jsonl, write_json, write_jsonl
from redline_align.config import load_study
from redline_align.prompts import context_payload
from redline_align.schemas import Candidate, PreferencePair, Scenario
from redline_align.training.bundle import sha256

AUDIT_INPUTS = (
    "scenarios.jsonl",
    "candidates.jsonl",
    "assessments.jsonl",
    "pairs.jsonl",
    "splits.json",
    "calibration.json",
    "calibration_ids.json",
    "scenario_screen.json",
    "label_summary.json",
    "snapshot/configs/study.yaml",
)


def preserve_json(path: Path, value) -> None:
    """Write a new JSON record or verify an identical existing record."""

    if path.exists():
        if json.loads(path.read_text()) != value:
            raise ValueError(f"Use a new version; existing artifact differs: {path.name}")
        return
    write_json(path, value)


def render_item(item: dict) -> str:
    """Present every substantive field verbatim, without private IDs or AI verdicts."""
    context = item["context"]
    fields = (
        ("issue_family", "Issue"),
        ("represented_party", "Represented party"),
        ("deal_facts", "Deal facts"),
        ("history", "History"),
        ("negotiation_stage", "Negotiation stage"),
        ("original_clause", "Original clause"),
        ("counterparty_edit", "Counterparty proposal"),
    )
    if set(context) != {key for key, _ in fields} | {"hard_constraints"}:
        raise ValueError("Render every context field; do not silently omit new information")

    def quote(text):
        return "\n".join("> " + line for line in text.split("\n")) + "\n\n"

    blocks = [
        f"## {item['item_id']}: {item['profile']}\n\n",
        f"**Client priorities:** {item['profile_description']}\n\n",
    ]
    for key, label in fields:
        blocks.extend([f"**{label}**\n\n", quote(context[key])])
    blocks.append("**Mandatory constraints**\n\n")
    for constraint in context["hard_constraints"]:
        blocks.extend([f"**{constraint['id']}**\n\n", quote(constraint["text"])])
    for letter in ("A", "B"):
        blocks.extend(
            [
                f"### Candidate {letter}\n\n",
                quote(item[letter]["replacement_clause"]),
                "**Candidate's rationale**\n\n",
                quote(item[letter]["rationale"]),
            ]
        )
    blocks.append(
        "```text\n"
        f"{item['item_id']}: scenario=__; A=__; B=__; preference=__; confidence=__\n"
        "Evidence (cite constraint IDs): __\n```\n\n"
    )
    return "".join(blocks)


def sample_training_pairs(pairs, scenarios, candidates, assignments, *, seed=20261207, count=50):
    """Cover observed profile/issue/generator/margin categories, then fill with a fixed shuffle."""
    contexts, outputs = {s.id: s for s in scenarios}, {c.id: c for c in candidates}
    eligible = sorted(
        (p for p in pairs if assignments[p.scenario_id] == "train"), key=lambda p: p.id
    )
    if len(eligible) < count:
        raise ValueError(
            f"Only {len(eligible)} eligible training pairs; the {count}-pair audit is unmet"
        )
    rng = random.Random(seed)
    rng.shuffle(eligible)

    def features(pair):
        models = tuple(
            sorted(
                [
                    outputs[pair.chosen_id].provenance.model,
                    outputs[pair.rejected_id].provenance.model,
                ]
            )
        )
        band = (
            "0.05-0.10"
            if pair.score_gap <= 0.10
            else "0.10-0.20"
            if pair.score_gap <= 0.20
            else ">0.20"
        )
        return {
            ("profile", pair.profile),
            ("issue", contexts[pair.scenario_id].issue_family),
            ("generators", models),
            ("gap_band", band),
        }

    selected, covered = [], set()
    while len(selected) < count:
        # Fixed randomized tie order; no human verdict or test outcome enters selection.
        best = max(range(len(eligible)), key=lambda index: len(features(eligible[index]) - covered))
        pair = eligible.pop(best)
        selected.append(pair)
        covered.update(features(pair))
    return selected


def make_packet(source: Path, output: Path) -> dict:
    """Prepare a blinded training review packet with fixed item identities."""

    screen = json.loads((source / "scenario_screen.json").read_text())
    if not screen["complete"] or not screen["label_collection_allowed"]:
        raise ValueError("Complete the scenario screen and labels before audit sampling")
    study = load_study(source / "snapshot/configs/study.yaml")
    scenarios = read_jsonl(source / "scenarios.jsonl", Scenario)
    candidates = read_jsonl(source / "candidates.jsonl", Candidate)
    pairs = read_jsonl(source / "pairs.jsonl", PreferencePair)
    assignments = json.loads((source / "splits.json").read_text())
    chosen = sample_training_pairs(pairs, scenarios, candidates, assignments)
    contexts, outputs = {s.id: s for s in scenarios}, {c.id: c for c in candidates}
    source_hashes = {name: sha256(source / name) for name in AUDIT_INPUTS}
    rng = random.Random(20261208)
    packet, mapping = [], []
    for number, pair in enumerate(chosen, 1):
        ids = [pair.chosen_id, pair.rejected_id]
        rng.shuffle(ids)
        rid = f"T{number:02d}"
        packet.append(
            {
                "item_id": rid,
                "profile": pair.profile,
                "profile_description": study.profiles[pair.profile].description,
                "context": context_payload(contexts[pair.scenario_id]),
                "A": outputs[ids[0]].revision.model_dump(),
                "B": outputs[ids[1]].revision.model_dump(),
            }
        )
        mapping.append(
            {
                "item_id": rid,
                "pair_id": pair.id,
                "scenario_id": pair.scenario_id,
                "A": ids[0],
                "B": ids[1],
                "chosen_id": pair.chosen_id,
            }
        )
    result = {
        "kind": "main_training_pair_audit",
        "seed": 20261207,
        "presentation_seed": 20261208,
        "profiles": {name: profile.model_dump() for name, profile in study.profiles.items()},
        "items": packet,
        "source_sha256": source_hashes,
    }
    path = output / "packet.json"
    preserve_json(path, result)
    preserve_json(output / "mapping.private.json", mapping)
    instructions = (
        "# Independent training-pair audit\n\nReview separately before discussing cases or viewing "
        "AI labels/private mappings. Record reviewer, prior exposure, date, and confidence. "
        "Scenario: C=coherent, A=ambiguous, X=contradictory. Candidates: V=valid, "
        "I=invalid, U=uncertain. Cite constraint IDs and unsupported facts. "
        "Judge scenario coherence from the supplied facts and jointly satisfiable mandatory "
        "requirements; a noncompliant counterparty proposal alone does not make the brief "
        "incoherent. Candidate validity requires supported facts, plausible well-formed drafting "
        "and every mandatory constraint, regardless of the stated profile. "
        "When scenario=C and both candidates=V, rank A/B/T/U (T=tie; U=uncertain) "
        "for the stated profile. Otherwise use preference=SKIP. "
        "A rationale cannot repair an invalid clause. Do not force a strict preference. "
        "Original reviews are preserved; subjective preferences are not relabeled. "
        "Evaluate obligations from the represented party's perspective. The profile "
        "descriptions and declared dimension weights below define this study's priorities.\n\n"
    )
    blocks = [instructions]
    for name, profile in study.profiles.items():
        blocks.append(f"**{name}:** {profile.description}\n\n")
        blocks.append(
            "Weights: " + ", ".join(f"{k}={v}" for k, v in profile.weights.items()) + ".\n\n"
        )
    guidance = "".join(blocks)
    (output / "packet.md").write_text(guidance + "".join(render_item(item) for item in packet))
    for start in range(0, len(packet), 10):
        batch = packet[start : start + 10]
        filename = f"batch-{start // 10 + 1}-{batch[0]['item_id']}-{batch[-1]['item_id']}.md"
        (output / filename).write_text(guidance + "".join(render_item(item) for item in batch))
    template = {
        "reviewer": "",
        "review_date": "",
        "reviewed_separately": None,
        "saw_ai_verdicts": None,
        "saw_other_reviewer_labels": None,
        "prior_exposure": "",
        "packet_sha256": sha256(path),
        "items": [
            {
                "item_id": item["item_id"],
                "scenario": "",
                "A": "",
                "B": "",
                "preference": "",
                "confidence": "",
                "reason": "",
            }
            for item in packet
        ],
    }
    preserve_json(output / "response_template.json", template)
    return result


def validate_review_metadata(review: dict, *, require_date: bool = True) -> None:
    """Check reviewer identity, date and exposure declarations."""

    if any(
        not isinstance(review.get(key), str) or not review[key].strip()
        for key in ("reviewer", "prior_exposure")
    ):
        raise ValueError("Record reviewer identity and prior exposure (including none)")
    for key in ("reviewed_separately", "saw_ai_verdicts", "saw_other_reviewer_labels"):
        if type(review.get(key)) is not bool:
            raise ValueError(f"Record an explicit yes/no for {key}")
    if require_date or review.get("review_date") is not None:
        try:
            date.fromisoformat(review.get("review_date", ""))
        except (TypeError, ValueError) as exc:
            raise ValueError("Record the review date as YYYY-MM-DD") from exc


def validate_review_items(review: dict, expected: set[str]) -> None:
    """Check item coverage, label vocabulary and preference eligibility."""

    rows = review.get("items", [])
    if len(rows) != len(expected) or {row.get("item_id") for row in rows} != expected:
        raise ValueError("Each original review must cover the exact packet")
    for row in rows:
        if (
            row.get("scenario") not in {"C", "A", "X"}
            or row.get("A") not in {"V", "I", "U"}
            or row.get("B") not in {"V", "I", "U"}
            or row.get("preference") not in {"A", "B", "T", "U", "SKIP"}
            or row.get("confidence") not in {"low", "medium", "high"}
            or not isinstance(row.get("reason"), str)
            or not row["reason"].strip()
        ):
            raise ValueError("Incomplete annotation fields")
        rankable = row["scenario"] == "C" and row["A"] == row["B"] == "V"
        if (row["preference"] != "SKIP") != rankable:
            raise ValueError("Use SKIP for nonrankable cases and A/B/T/U for coherent valid pairs")


def validate_review(packet: dict, review: dict) -> None:
    """Validate one original submission against the fixed review packet."""

    expected = {item["item_id"] for item in packet["items"]}
    if len(expected) != 50 or len(packet["items"]) != 50:
        raise ValueError("The declared main audit requires 50 pairs")
    validate_review_metadata(review)
    validate_review_items(review, expected)


def validate_reviews(packet: dict, reviews: list[dict]) -> None:
    """Require separate complete reviews blinded to judgments; disclose wording assistance."""
    names = {str(r.get("reviewer", "")).strip().casefold() for r in reviews}
    if len(reviews) != 2 or len(names) != 2:
        raise ValueError("Two distinct author submissions are required")
    for review in reviews:
        validate_review(packet, review)
        resolution = review.get("exposure_resolution", {})
        # Wording assistance is not an unassisted review, but does not imply exposure
        # to a verdict. Require the explicit clarification and conservative scope.
        wording_only = (
            resolution.get("ai_assistance_type") == "wording_interpretation_only"
            and resolution.get("saw_ai_validity_or_preference_judgments") is False
            and resolution.get("scope_policy") == "all_candidates_in_reported_and_possible_items"
            and bool(resolution.get("conservative_item_ids"))
            and set(resolution["conservative_item_ids"])
            <= {item["item_id"] for item in packet["items"]}
        )
        if (
            not review["reviewed_separately"]
            or review["saw_ai_verdicts"]
            or review["saw_other_reviewer_labels"]
            or (
                (
                    review.get("prior_ai_assisted_overlap", False) is not False
                    or review.get("exposure_scope_unresolved", False) is not False
                )
                and not wording_only
            )
        ):
            raise ValueError(
                "Preserve exposed submissions separately; freeze requires blind reviews"
            )


def import_review(audit: Path, source: Path) -> Path:
    """Preserve a submitted JSON verbatim, including disclosed exposure or disagreement."""
    packet = json.loads((audit / "packet.json").read_text())
    review = json.loads(source.read_text())
    validate_review(packet, review)
    if review.get("packet_sha256") != sha256(audit / "packet.json"):
        raise ValueError("Submission must identify the exact reviewed packet hash")
    target = audit / "responses" / f"submission-{sha256(source)}.json"
    target.parent.mkdir(exist_ok=True)
    if target.exists() and target.read_bytes() != source.read_bytes():
        raise ValueError("Existing original submission differs")
    if not target.exists():
        shutil.copyfile(source, target)
    return target


def freeze_study(
    root: Path,
    source: Path,
    audit: Path,
    review_paths: list[Path],
    output: Path,
    *,
    disposition: Path | None = None,
):
    """Freeze only objective-clear reviewed data; unresolved findings require adjudication."""
    packet = json.loads((audit / "packet.json").read_text())
    reviews = [json.loads(path.read_text()) for path in review_paths]
    validate_reviews(packet, reviews)
    if any(review.get("packet_sha256") != sha256(audit / "packet.json") for review in reviews):
        raise ValueError("Original reviews must identify the exact audit packet")
    if set(packet["source_sha256"]) != set(AUDIT_INPUTS):
        raise ValueError("Audit packet omits collection provenance inputs")
    for name, expected in packet["source_sha256"].items():
        if sha256(source / name) != expected:
            raise ValueError("Collection changed after author-audit sampling")
    # The initial freeze path accepts no unresolved objective issue. Any exclusions
    # require an explicit documented disposition and a newly reviewed freeze version.
    has_concerns = any(
        row["scenario"] != "C" or row["A"] != "V" or row["B"] != "V"
        for review in reviews
        for row in review["items"]
    )
    retained, exclusions = None, []
    if has_concerns and disposition is None:
        raise ValueError("Objective findings need recorded author adjudication before freeze")
    if disposition is not None:
        from redline_align.data.study_adjudication import apply_disposition

        retained, exclusions = apply_disposition(
            source, audit / "packet.json", review_paths, disposition
        )
    calibration = json.loads((source / "calibration.json").read_text())
    screen = json.loads((source / "scenario_screen.json").read_text())
    if not screen["label_collection_allowed"]:
        raise ValueError("Scenario screening is incomplete")
    if output.exists() and any(output.iterdir()):
        raise ValueError("Use a new empty freeze directory")
    study = load_study(source / "snapshot/configs/study.yaml")
    settings = study.model_dump()
    settings["status"] = "frozen"
    settings["preferences"]["selected_margin"] = calibration["selected_margin"]
    output.mkdir(parents=True)
    (output / "study.yaml").write_text(yaml.safe_dump(settings, sort_keys=False))
    names = [
        "scenarios.jsonl",
        "candidates.jsonl",
        "assessments.jsonl",
        "pairs.jsonl",
        "splits.json",
        "calibration.json",
        "calibration_ids.json",
        "scenario_screen.json",
        "label_summary.json",
        "manifest.json",
    ]
    for name in names:
        shutil.copyfile(source / name, output / name)
    if disposition is not None:
        shutil.copyfile(source / "pairs.jsonl", output / "pairs.before_objective_review.jsonl")
        shutil.copyfile(disposition, output / "author-objective-disposition.json")
        write_jsonl(output / "pairs.jsonl", retained)
    for index, path in enumerate(review_paths, 1):
        shutil.copyfile(path, output / f"author-review-{index}.json")
    shutil.copyfile(audit / "packet.json", output / "audit-packet.json")
    record = {
        "status": "reviewed",
        "interpretation": calibration["interpretation"],
        "files_sha256": {p.name: sha256(p) for p in output.iterdir()},
        "reviewer_ids": [r["reviewer"] for r in reviews],
        "objective_exclusions": exclusions,
        "review_exposure": [
            {
                "reviewer": review["reviewer"],
                "prior_exposure": review["prior_exposure"],
                "resolution": review.get("exposure_resolution"),
            }
            for review in reviews
        ],
        "unassisted_review_claim": False,
        "subjective_preferences_relabelled": False,
        "protocol_inputs_sha256": {
            str(p.relative_to(root)): sha256(p)
            for p in [
                root / "configs/training.yaml",
                root / "configs/evaluation.yaml",
                root / "configs/experiments.yaml",
                root / "prompts/policy.jinja",
                root / "prompts/compare.jinja",
                root / "training/requirements.txt",
            ]
        },
    }
    write_json(output / "freeze.json", record)
    return digest(record)


def main():
    """Parse command-line arguments and run this module's entry point."""

    parser = argparse.ArgumentParser(description="Create the blind 50-pair main training audit")
    parser.add_argument("--collection", type=Path)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--submission", type=Path, help="Import an original JSON into this audit")
    args = parser.parse_args()
    if args.submission:
        if args.collection:
            parser.error("Use either --collection or --submission")
        target = import_review(args.output, args.submission)
        print(canonical_json({"preserved_submission": str(target)}))
    else:
        if not args.collection:
            parser.error("Provide --collection to create a packet")
        packet = make_packet(args.collection, args.output)
        print(canonical_json({"items": len(packet["items"]), "output": str(args.output)}))


if __name__ == "__main__":
    main()
