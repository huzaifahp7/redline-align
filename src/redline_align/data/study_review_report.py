"""Describe original reviews, separating human agreement from blind-gated AI comparisons."""

import argparse
import json
from collections import Counter
from pathlib import Path

from redline_align.data.study_review import (
    make_packet,
    preserve_json,
    validate_review,
    validate_reviews,
)
from redline_align.training.bundle import sha256


def summarize_human_reviews(packet: dict, reviews: list[dict]) -> dict:
    """Describe complete originals without an AI map or an independence assumption."""
    names = {str(review.get("reviewer", "")).strip().casefold() for review in reviews}
    if len(reviews) != 2 or len(names) != 2:
        raise ValueError("Two distinct author submissions are required")
    for review in reviews:
        validate_review(packet, review)
    expected = {item["item_id"] for item in packet["items"]}
    left, right = [{row["item_id"]: row for row in review["items"]} for review in reviews]
    rankable = [
        rid
        for rid in expected
        if left[rid]["preference"] != "SKIP" and right[rid]["preference"] != "SKIP"
    ]
    strict = [
        rid
        for rid in rankable
        if left[rid]["preference"] in {"A", "B"} and right[rid]["preference"] in {"A", "B"}
    ]
    try:
        validate_reviews(packet, reviews)
        gate_reason = None
    except ValueError as exc:
        gate_reason = str(exc)
    return {
        "kind": "descriptive_human_training_review_summary",
        "reviewed_profile_pairs": len(expected),
        "reviewer_item_observations": sum(len(review["items"]) for review in reviews),
        "blind_review_gate_passed": gate_reason is None,
        "blind_review_gate_reason": gate_reason,
        "authors": [
            {
                "reviewer": review["reviewer"],
                "review_date": review["review_date"],
                "reported_exposure": {
                    key: review.get(key)
                    for key in (
                        "reviewed_separately",
                        "saw_ai_verdicts",
                        "saw_other_reviewer_labels",
                        "prior_exposure",
                        "prior_ai_assisted_overlap",
                        "exposure_scope_unresolved",
                        "exposure_resolution",
                    )
                },
                "scenario_labels": dict(Counter(row["scenario"] for row in review["items"])),
                "candidate_labels": dict(
                    Counter(row[key] for row in review["items"] for key in ("A", "B"))
                ),
                "preference_labels": dict(Counter(row["preference"] for row in review["items"])),
            }
            for review in reviews
        ],
        "agreement": {
            "scenario": {
                "agree": sum(left[r]["scenario"] == right[r]["scenario"] for r in expected),
                "total": len(expected),
            },
            "candidate_validity": {
                "agree": sum(left[r][key] == right[r][key] for r in expected for key in ("A", "B")),
                "total": 2 * len(expected),
            },
            "preference_among_both_rankable": {
                "agree": sum(left[r]["preference"] == right[r]["preference"] for r in rankable),
                "total": len(rankable),
            },
            "preference_among_both_strict": {
                "agree": sum(left[r]["preference"] == right[r]["preference"] for r in strict),
                "total": len(strict),
            },
        },
        "objective_concern_item_ids": sorted(
            rid
            for rid in expected
            if any(
                rows[rid]["scenario"] != "C" or rows[rid]["A"] != "V" or rows[rid]["B"] != "V"
                for rows in (left, right)
            )
        ),
        "candidate_disagreements": [
            {
                "item_id": rid,
                "candidate": key,
                "labels": {
                    reviews[0]["reviewer"]: left[rid][key],
                    reviews[1]["reviewer"]: right[rid][key],
                },
            }
            for rid in sorted(expected)
            for key in ("A", "B")
            if left[rid][key] != right[rid][key]
        ],
        "preference_disagreement_item_ids_among_both_rankable": sorted(
            rid for rid in rankable if left[rid]["preference"] != right[rid]["preference"]
        ),
        "private_mapping_opened": False,
        "unassisted_review_claim": False,
        "ai_comparison_performed": False,
        "adjudication_performed": False,
        "labels_modified": False,
        "interpretation_note": (
            "Agreement summarizes the submitted labels. Independence is self-reported. "
            "The fixed coverage sample repeats contexts and clauses and supports descriptive "
            "comparisons. Candidate rationales were available. Disclosed AI-assisted overlap "
            "is retained. These counts do not authorize a freeze or resolve any finding."
        ),
    }


def summarize_reviews(packet: dict, mapping: list[dict], reviews: list[dict]) -> dict:
    """Summarize eligible author reviews against the private preference mapping."""

    validate_reviews(packet, reviews)
    human = summarize_human_reviews(packet, reviews)
    expected = {item["item_id"] for item in packet["items"]}
    lookup = {item["item_id"]: item for item in mapping}
    if (
        len(mapping) != len(expected)
        or set(lookup) != expected
        or any(
            row["A"] == row["B"] or row["chosen_id"] not in {row["A"], row["B"]} for row in mapping
        )
    ):
        raise ValueError("The private mapping must cover the exact reviewed pair inventory")
    authors = []
    for review in reviews:
        rows = {row["item_id"]: row for row in review["items"]}
        outcomes = Counter()
        for rid, row in rows.items():
            preference = row["preference"]
            if preference in {"A", "B"}:
                outcomes[
                    "chose_ai_winner"
                    if lookup[rid][preference] == lookup[rid]["chosen_id"]
                    else "chose_other_candidate"
                ] += 1
            else:
                outcomes[{"T": "tie", "U": "uncertain", "SKIP": "not_rankable"}[preference]] += 1
        authors.append(
            {
                "reviewer": review["reviewer"],
                "scenario_labels": dict(Counter(row["scenario"] for row in rows.values())),
                "candidate_labels": dict(
                    Counter(row[key] for row in rows.values() for key in ("A", "B"))
                ),
                "preference_outcomes_all_50": {
                    key: outcomes[key]
                    for key in (
                        "chose_ai_winner",
                        "chose_other_candidate",
                        "tie",
                        "uncertain",
                        "not_rankable",
                    )
                },
            }
        )
    return {
        "kind": "main_training_review_summary",
        "reviewed_profile_pairs": len(expected),
        "distinct_contexts": len({row["scenario_id"] for row in mapping}),
        "distinct_unordered_pairs": len(
            {(row["scenario_id"], *sorted((row["A"], row["B"]))) for row in mapping}
        ),
        "authors": authors,
        "review_exposure": [author["reported_exposure"] for author in human["authors"]],
        "unassisted_review_claim": False,
        "agreement": human["agreement"],
        "objective_concern_item_ids": human["objective_concern_item_ids"],
        "adjudication_performed": False,
        "labels_modified": False,
        "interpretation_note": (
            "Sampling favors category coverage. Results apply to the reviewed packet. "
            "Repeated profile pairs may share contexts and candidates. "
            "All 50 items remain in each author's outcome counts, including ties, uncertainty "
            "and nonrankable cases. Human disagreements and AI disagreements are preserved."
        ),
    }


def review_report(
    collection: Path,
    audit: Path,
    submissions: list[Path],
    output: Path,
    *,
    human_only: bool = False,
) -> dict:
    """Validate original reviews and write their descriptive agreement report."""

    packet = json.loads((audit / "packet.json").read_text())
    reviews = [json.loads(path.read_text()) for path in submissions]
    # The human-only path validates completeness without certifying independence.
    human = summarize_human_reviews(packet, reviews)
    if any(review.get("packet_sha256") != sha256(audit / "packet.json") for review in reviews):
        raise ValueError("Both submissions must identify the original reviewed packet")
    if human_only:
        result = human
    else:
        # Do not open the mapping until completeness and exposure checks pass.
        validate_reviews(packet, reviews)
        make_packet(collection, audit)  # Reproduce selection, blinding and all source hashes.
        mapping = json.loads((audit / "mapping.private.json").read_text())
        result = summarize_reviews(packet, mapping, reviews)
    result["source_sha256"] = {
        "packet": sha256(audit / "packet.json"),
        "submissions": [sha256(path) for path in submissions],
    }
    if not human_only:
        result["source_sha256"]["mapping"] = sha256(audit / "mapping.private.json")
    preserve_json(output, result)
    return result


def main():
    """Parse command-line arguments and run this module's entry point."""

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--collection", type=Path, required=True)
    parser.add_argument("--audit", type=Path, required=True)
    parser.add_argument("--submission", type=Path, action="append", required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument(
        "--human-only", action="store_true", help="Never open the private AI mapping"
    )
    args = parser.parse_args()
    report = review_report(
        args.collection, args.audit, args.submission, args.output, human_only=args.human_only
    )
    print(
        json.dumps(
            {
                "report": str(args.output),
                "objective_concerns": len(report["objective_concern_item_ids"]),
            }
        )
    )


if __name__ == "__main__":
    main()
