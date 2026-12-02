"""Describe original independent reviews without adjudicating or changing study labels."""

import argparse
import json
from collections import Counter
from pathlib import Path

from redline_align.data.study_review import make_packet, preserve_json, validate_reviews
from redline_align.training.bundle import sha256


def summarize_reviews(packet: dict, mapping: list[dict], reviews: list[dict]) -> dict:
    validate_reviews(packet, reviews)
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
    authors, rows_by_author = [], []
    concerns = set()
    for review in reviews:
        rows = {row["item_id"]: row for row in review["items"]}
        rows_by_author.append(rows)
        outcomes = Counter()
        for rid, row in rows.items():
            preference = row["preference"]
            if row["scenario"] != "C" or row["A"] != "V" or row["B"] != "V":
                concerns.add(rid)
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
    left, right = rows_by_author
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
    return {
        "kind": "independent_main_training_review_summary",
        "reviewed_profile_pairs": len(expected),
        "distinct_contexts": len({row["scenario_id"] for row in mapping}),
        "distinct_unordered_pairs": len(
            {(row["scenario_id"], *sorted((row["A"], row["B"]))) for row in mapping}
        ),
        "authors": authors,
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
        "objective_concern_item_ids": sorted(concerns),
        "adjudication_performed": False,
        "labels_modified": False,
        "interpretation_note": (
            "Descriptive audit of a fixed category-coverage sample, not a random-sample estimate "
            "of population accuracy. Repeated profile pairs may share contexts/candidates. "
            "All 50 items remain in each author's outcome counts, including ties, uncertainty "
            "and nonrankable cases. Human disagreements and AI disagreements are preserved."
        ),
    }


def review_report(collection: Path, audit: Path, submissions: list[Path], output: Path) -> dict:
    packet = json.loads((audit / "packet.json").read_text())
    reviews = [json.loads(path.read_text()) for path in submissions]
    # Do not reveal AI agreement to either reviewer before both original reviews are complete.
    validate_reviews(packet, reviews)
    if any(review.get("packet_sha256") != sha256(audit / "packet.json") for review in reviews):
        raise ValueError("Both submissions must identify the original reviewed packet")
    make_packet(collection, audit)  # Reproduce selection, blinding and all source hashes.
    mapping = json.loads((audit / "mapping.private.json").read_text())
    result = summarize_reviews(packet, mapping, reviews)
    result["source_sha256"] = {
        "packet": sha256(audit / "packet.json"),
        "mapping": sha256(audit / "mapping.private.json"),
        "submissions": [sha256(path) for path in submissions],
    }
    preserve_json(output, result)
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--collection", type=Path, required=True)
    parser.add_argument("--audit", type=Path, required=True)
    parser.add_argument("--submission", type=Path, action="append", required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    report = review_report(args.collection, args.audit, args.submission, args.output)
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
