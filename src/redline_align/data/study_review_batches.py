"""Preserve ten-item review submissions without unblinding or passing the full audit gate."""

import argparse
import json
import shutil
from pathlib import Path

from redline_align.data.study_review import (
    validate_review,
    validate_review_items,
    validate_review_metadata,
)
from redline_align.training.bundle import sha256


def import_batch(audit: Path, submission: Path, original: Path) -> Path:
    """Merge an identified annotation batch without replacing earlier submissions."""

    packet = json.loads((audit / "packet.json").read_text())
    review = json.loads(submission.read_text())
    batch = review.get("batch")
    if (
        review.get("kind") != "partial_training_pair_review"
        or type(batch) is not int
        or not 1 <= batch <= 5
    ):
        raise ValueError("Provide a partial review for one of the five declared batches")
    if len(packet["items"]) != 50 or len({row["item_id"] for row in packet["items"]}) != 50:
        raise ValueError("The original audit must contain 50 distinct items")
    if review.get("packet_sha256") != sha256(audit / "packet.json"):
        raise ValueError("Batch must identify the original reviewed packet")
    if review.get("original_message_sha256") != sha256(original):
        raise ValueError("Original chat message differs from the transcription source")
    validate_review_metadata(review, require_date=False)
    expected = {row["item_id"] for row in packet["items"][(batch - 1) * 10 : batch * 10]}
    validate_review_items(review, expected)
    # Incomplete metadata remains explicit. Full review validation still requires a date
    # and all 50 items; neither report nor freeze accepts this partial submission.
    if review.get("review_date") is None and not review.get("review_date_status") == "unconfirmed":
        raise ValueError("Explicitly mark a missing review date as unconfirmed")
    destination = audit / "responses" / "partials" / f"batch-{batch}-{sha256(submission)}.json"
    raw = audit / "responses" / "raw" / f"message-{sha256(original)}.txt"
    for source, target in ((original, raw), (submission, destination)):
        target.parent.mkdir(parents=True, exist_ok=True)
        if target.exists():
            if target.read_bytes() != source.read_bytes():
                raise ValueError("Never overwrite an original review artifact")
        else:
            shutil.copyfile(source, target)
    return destination


def assemble_batches(
    audit: Path, submissions: list[Path], clarifications: list[Path] | None = None
) -> dict:
    """Assemble exact originals, retaining segment metadata and later exposure disclosures."""
    packet = json.loads((audit / "packet.json").read_text())
    batches = [json.loads(path.read_text()) for path in submissions]
    if len(batches) != 5 or {row.get("batch") for row in batches} != set(range(1, 6)):
        raise ValueError("Select exactly one original submission for each of the five batches")
    ordered = sorted(zip(submissions, batches, strict=True), key=lambda pair: pair[1]["batch"])
    batches = [batch for _, batch in ordered]
    names = {row.get("reviewer", "").strip().casefold() for row in batches}
    dates = {row.get("review_date") for row in batches}
    if len(names) != 1 or len(dates) != 1:
        raise ValueError("Batches must belong to one reviewer and one confirmed review date")
    segments, items = [], []
    for source, batch in ordered:
        validate_review_metadata(batch)
        raw = audit / "responses/raw" / f"message-{batch['original_message_sha256']}.txt"
        stored = import_batch(audit, source, raw)
        segments.append(
            {
                "source": str(stored),
                "sha256": sha256(stored),
                "item_ids": [item["item_id"] for item in batch["items"]],
                "metadata": {key: value for key, value in batch.items() if key != "items"},
            }
        )
        items.extend(batch["items"])
    # The original per-message declarations remain above, even when later clarified.
    result = {
        "kind": "assembled_training_pair_review",
        "reviewer": batches[0]["reviewer"],
        "review_date": batches[0]["review_date"],
        "reviewed_separately": all(row["reviewed_separately"] for row in batches),
        "saw_ai_verdicts": any(row["saw_ai_verdicts"] for row in batches),
        "saw_other_reviewer_labels": any(row["saw_other_reviewer_labels"] for row in batches),
        "prior_exposure": "\n\n".join(dict.fromkeys(row["prior_exposure"] for row in batches)),
        "packet_sha256": sha256(audit / "packet.json"),
        "segments": segments,
        "clarifications": [],
        "items": sorted(items, key=lambda row: row["item_id"]),
        "assembly_note": (
            "Administrative assembly of original chat transcriptions; labels, reasons and "
            "confidence are unchanged. Segment metadata preserves each original disclosure. "
            "Completeness does not establish independence or authorize a study freeze."
        ),
    }
    exposure_records = list(batches)
    for path in clarifications or []:
        clarification = json.loads(path.read_text())
        if (
            clarification.get("kind") != "review_exposure_clarification"
            or clarification.get("reviewer", "").strip().casefold() not in names
        ):
            raise ValueError("Exposure clarification must identify the same reviewer")
        result["clarifications"].append(
            {"source": str(path), "sha256": sha256(path), "record": clarification}
        )
        if "resolution" in clarification:
            previous = {entry["sha256"] for entry in result["clarifications"][:-1]}
            if (
                not previous
                or set(clarification.get("resolves_clarification_sha256", [])) != previous
            ):
                raise ValueError(
                    "An exposure resolution must reference every earlier clarification"
                )
            if "exposure_resolution" in result:
                raise ValueError("Preserve a new version before replacing an exposure resolution")
            result["exposure_resolution"] = clarification["resolution"]
        exposure_records.append(clarification)
    for key in ("prior_ai_assisted_overlap", "exposure_scope_unresolved"):
        values = [row[key] for row in exposure_records if key in row]
        if values:
            if any(type(value) is not bool for value in values):
                raise ValueError(f"Record an explicit yes/no for {key}")
            result[key] = any(values)
    if result.get("exposure_resolution", {}).get("scope_resolved_by_conservative_marking") is True:
        result["exposure_scope_unresolved"] = False
    validate_review(packet, result)
    return result


def main():
    """Parse command-line arguments and run this module's entry point."""

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--audit", type=Path, required=True)
    parser.add_argument("--submission", type=Path, required=True)
    parser.add_argument("--original", type=Path, required=True)
    args = parser.parse_args()
    path = import_batch(args.audit, args.submission, args.original)
    print(json.dumps({"preserved_partial_submission": str(path), "full_audit_complete": False}))


if __name__ == "__main__":
    main()
