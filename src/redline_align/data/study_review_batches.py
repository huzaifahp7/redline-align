"""Preserve ten-item review submissions without unblinding or passing the full audit gate."""

import argparse
import json
import shutil
from pathlib import Path

from redline_align.data.study_review import validate_review_items, validate_review_metadata
from redline_align.training.bundle import sha256


def import_batch(audit: Path, submission: Path, original: Path) -> Path:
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


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--audit", type=Path, required=True)
    parser.add_argument("--submission", type=Path, required=True)
    parser.add_argument("--original", type=Path, required=True)
    args = parser.parse_args()
    path = import_batch(args.audit, args.submission, args.original)
    print(json.dumps({"preserved_partial_submission": str(path), "full_audit_complete": False}))


if __name__ == "__main__":
    main()
