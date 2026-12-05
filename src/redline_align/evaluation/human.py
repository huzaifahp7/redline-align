"""Summarize the two original output reviews without adjudicating their labels."""

import argparse
import json
import re
from collections import Counter
from pathlib import Path

from redline_align.artifacts import write_json
from redline_align.training.bundle import sha256


def parse_review(text):
    """Parse the thirty original output labels and confidence values."""

    header, *blocks = re.split(r"(?=^H\d{2}:)", text, flags=re.MULTILINE)
    reviewer = re.search(r"^Reviewer: (.+)$", header, re.MULTILINE)
    date = re.search(r"^Review date: (.+)$", header, re.MULTILINE)
    if not reviewer or not date:
        raise ValueError("Expected the original reviewer and review-date fields")
    items = {}
    for block in blocks:
        match = re.fullmatch(
            r"(H\d{2}): validity=([VIU])\s*"
            r"Confidence: (high|medium|low)\s*Reason and profile fit:\s*(.+)",
            block.strip(),
            re.DOTALL,
        )
        if not match:
            raise ValueError("Incomplete or malformed review item")
        item_id, validity, confidence, reason = match.groups()
        if item_id in items:
            raise ValueError(f"Duplicate review item: {item_id}")
        items[item_id] = {"validity": validity, "confidence": confidence, "reason": reason}
    return {
        "reviewer": reviewer.group(1),
        "original_date_text": date.group(1),
        "items": items,
    }


def summarize(reviews, mapping):
    """Count original author labels and preserve unresolved disagreements."""

    expected = {row["display_id"] for row in mapping}
    if len(expected) != len(mapping) or not expected:
        raise ValueError("Expected a nonempty mapping with unique display IDs")
    names = [r["reviewer"] for r in reviews]
    if len(reviews) != 2 or len({n.strip().casefold() for n in names}) != 2:
        raise ValueError("Expected two distinct reviewers")
    if any(set(r["items"]) != expected for r in reviews):
        raise ValueError("Each review must cover the exact packet")
    joint = Counter()
    rows, disagreements = [], []
    for item_id in sorted(expected):
        labels = {r["reviewer"]: r["items"][item_id]["validity"] for r in reviews}
        values = set(labels.values())
        # Keep uncertainty as submitted and leave disagreements unresolved.
        if len(values) == 1:
            joint[next(iter(values))] += 1
        else:
            disagreements.append(item_id)
        rows.append(
            {
                "item_id": item_id,
                "labels": labels,
                "confidence": {r["reviewer"]: r["items"][item_id]["confidence"] for r in reviews},
            }
        )
    return {
        "outputs": len(expected),
        "transactions": len({row["transaction_id"] for row in mapping}),
        "reviewer_counts": {
            r["reviewer"]: {
                label: sum(item["validity"] == label for item in r["items"].values())
                for label in "VIU"
            }
            for r in reviews
        },
        "agreement": {"matching": sum(joint.values()), "total": len(expected)},
        "joint_labels": {label: joint[label] for label in "VIU"},
        "disagreement_ids": disagreements,
        "items": rows,
        "interpretation": "Descriptive coverage audit with repeated contexts and clauses.",
        "adjudicated": False,
        "primary_judgments_changed": False,
        "profile_fit": "Qualitative comments only; no numerical score inferred.",
    }


def build_report(packet_dir):
    """Recompute the report from preserved inputs and validate their provenance."""

    metadata_path = packet_dir / "reviews/metadata.json"
    metadata = json.loads(metadata_path.read_text())
    manifest = json.loads((packet_dir / "manifest.json").read_text())
    if sha256(packet_dir / "packet.md") != manifest["packet_sha256"]:
        raise ValueError("The original packet has changed")
    if metadata["packet_sha256"] != manifest["packet_sha256"]:
        raise ValueError("Review metadata refers to another packet")
    paths = [packet_dir / "reviews" / name for name in ("alex.txt", "huzaifa.txt")]
    reviews = [parse_review(path.read_text()) for path in paths]
    if {r["reviewer"] for r in reviews} != set(metadata["reviewers"]):
        raise ValueError("Reviewers differ from the recorded metadata")
    mapping_path = packet_dir / "mapping.private.json"
    mapping = json.loads(mapping_path.read_text())
    report = summarize(reviews, mapping)
    if any(report[key] != manifest[key] for key in ("outputs", "transactions")):
        raise ValueError("Review mapping differs from the packet manifest")
    report["metadata"] = metadata
    report["source_sha256"] = {
        str(p): sha256(p) for p in [*paths, metadata_path, mapping_path, packet_dir / "packet.md"]
    }
    report["status"] = "annotations_complete"
    return report


def main():
    """Parse command-line arguments and run this module's entry point."""

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--packet", type=Path, required=True)
    parser.add_argument("--results", type=Path, required=True)
    args = parser.parse_args()
    report = build_report(args.packet)
    results = json.loads(args.results.read_text())
    results["human_test_review"] = report
    write_json(args.results, results)
    print(json.dumps({k: report[k] for k in ("agreement", "reviewer_counts", "disagreement_ids")}))


if __name__ == "__main__":
    main()
