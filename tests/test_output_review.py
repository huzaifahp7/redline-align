import copy

import pytest

from redline_align.evaluation.human import parse_review, summarize


def submission(name, labels):
    return f"Reviewer: {name}\nReview date: 2026-12-03\n\n" + "\n\n".join(
        f"H{i:02d}: validity={label}\nConfidence: medium\n"
        "Reason and profile fit:\nHC-01 wording is unclear."
        for i, label in enumerate(labels, 1)
    )


def test_uncertainty_and_original_disagreement_are_preserved():
    reviews = [parse_review(submission("Alex", "VIU")), parse_review(submission("Huzaifa", "VII"))]
    original = copy.deepcopy(reviews)
    mapping = [
        {"display_id": f"H{i:02d}", "transaction_id": "one-repeated-context"} for i in range(1, 4)
    ]
    report = summarize(reviews, mapping)
    assert report["agreement"] == {"matching": 2, "total": 3}
    assert report["joint_labels"] == {"V": 1, "I": 1, "U": 0}
    assert report["disagreement_ids"] == ["H03"]
    assert report["reviewer_counts"]["Alex"] == {"V": 1, "I": 1, "U": 1}
    assert report["transactions"] == 1
    assert reviews == original
    assert report["adjudicated"] is False


def test_review_preserves_original_date_and_reason():
    text = submission("Alex", "V")
    parsed = parse_review(text)
    assert parsed["original_date_text"] == "2026-12-03"
    assert parsed["items"]["H01"]["reason"] == "HC-01 wording is unclear."


@pytest.mark.parametrize("change", ["duplicate", "malformed", "missing_reason"])
def test_bad_review_items_fail(change):
    text = submission("Alex", "VI")
    if change == "duplicate":
        text = text.replace("H02:", "H01:")
    elif change == "malformed":
        text = text.replace("validity=I", "validity=X")
    else:
        text = text.replace("HC-01 wording is unclear.", "")
    with pytest.raises(ValueError):
        parse_review(text)


def test_missing_items_and_duplicate_reviewers_fail():
    reviews = [parse_review(submission("Alex", "V")), parse_review(submission("Huzaifa", "VI"))]
    mapping = [{"display_id": f"H{i:02d}", "transaction_id": "t"} for i in (1, 2)]
    with pytest.raises(ValueError, match="exact packet"):
        summarize(reviews, mapping)
    with pytest.raises(ValueError, match="distinct reviewers"):
        summarize([reviews[1], reviews[1]], mapping)
