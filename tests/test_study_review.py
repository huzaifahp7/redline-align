import copy
import json

import pytest

from redline_align.artifacts import write_json
from redline_align.data.preferences import build_pairs
from redline_align.data.study_adjudication import apply_disposition
from redline_align.data.study_review import (
    import_review,
    sample_training_pairs,
    validate_review,
    validate_reviews,
)
from redline_align.data.study_review_batches import assemble_batches, import_batch
from redline_align.data.study_review_report import review_report, summarize_reviews
from redline_align.training.bundle import sha256


def test_audit_sampling_excludes_test_and_is_stable(corpus, study):
    scenarios, candidates, assessments = corpus
    pairs, _ = build_pairs(scenarios, candidates, assessments, study, 0.05)
    split = {s.id: "train" for s in scenarios}
    split[scenarios[-1].id] = "test"
    selected = sample_training_pairs(pairs, scenarios, candidates, split, count=4)
    assert all(split[p.scenario_id] == "train" for p in selected)
    assert selected == sample_training_pairs(pairs[::-1], scenarios, candidates, split, count=4)
    with pytest.raises(ValueError, match="unmet"):
        sample_training_pairs(pairs, scenarios, candidates, split)


@pytest.fixture
def review_case():
    packet = {"items": [{"item_id": f"T{i:02d}"} for i in range(50)]}
    rows = [
        {
            **item,
            "scenario": "C",
            "A": "V",
            "B": "V",
            "preference": "T",
            "confidence": "medium",
            "reason": "constraint evidence",
        }
        for item in packet["items"]
    ]
    reviews = [
        {
            "reviewer": name,
            "review_date": "2026-12-02",
            "reviewed_separately": True,
            "saw_ai_verdicts": False,
            "saw_other_reviewer_labels": False,
            "prior_exposure": "none",
            "items": copy.deepcopy(rows),
        }
        for name in ("Huzaifa", "Alex")
    ]
    return packet, reviews


def test_freeze_requires_two_complete_original_reviews(review_case):
    packet, reviews = review_case
    validate_reviews(packet, reviews)
    missing = copy.deepcopy(reviews)
    missing[1]["items"].pop()
    with pytest.raises(ValueError, match="exact packet"):
        validate_reviews(packet, missing)
    duplicates = copy.deepcopy(reviews)
    duplicates[1]["items"][0] = duplicates[1]["items"][1]
    with pytest.raises(ValueError, match="exact packet"):
        validate_reviews(packet, duplicates)
    with pytest.raises(ValueError, match="distinct"):
        validate_reviews(packet, [reviews[0], reviews[0]])


@pytest.mark.parametrize("field", ["saw_ai_verdicts", "saw_other_reviewer_labels"])
def test_exposed_originals_are_preserved_but_do_not_pass_blind_freeze(review_case, tmp_path, field):
    packet, reviews = review_case
    write_json(tmp_path / "packet.json", packet)
    exposed = reviews[0]
    exposed[field] = True
    exposed["prior_exposure"] = "prior feedback disclosed"
    exposed["packet_sha256"] = sha256(tmp_path / "packet.json")
    submitted = tmp_path / "author.json"
    submitted.write_text(json.dumps(exposed, indent=3) + "\n")
    stored = import_review(tmp_path, submitted)
    assert stored.read_bytes() == submitted.read_bytes()
    assert import_review(tmp_path, submitted) == stored
    with pytest.raises(ValueError, match="blind reviews"):
        validate_reviews(packet, reviews)
    exposed["packet_sha256"] = "incorrect"
    submitted.write_text(json.dumps(exposed))
    with pytest.raises(ValueError, match="exact reviewed packet"):
        import_review(tmp_path, submitted)
    assert json.loads(stored.read_text())["packet_sha256"] == sha256(tmp_path / "packet.json")


def test_unknown_exposure_and_inconsistent_rankings_fail(review_case):
    packet, reviews = review_case
    reviews[0]["saw_ai_verdicts"] = None
    with pytest.raises(ValueError, match="explicit yes/no"):
        validate_reviews(packet, reviews)
    reviews[0]["saw_ai_verdicts"] = False
    reviews[0]["items"][0]["B"] = "U"
    with pytest.raises(ValueError, match="SKIP"):
        validate_reviews(packet, reviews)
    reviews[0]["items"][0]["preference"] = "SKIP"
    validate_reviews(packet, reviews)  # Findings are valid annotations, not approval to freeze.
    reviews[1]["reviewer"] = " HUZ AIFA "
    reviews[0]["reviewer"] = "huz aifa"
    with pytest.raises(ValueError, match="distinct"):
        validate_reviews(packet, reviews)


def test_review_summary_keeps_uncertainty_and_original_disagreement(review_case):
    packet, reviews = review_case
    reviews[0]["items"][0]["preference"] = "A"
    reviews[1]["items"][0]["preference"] = "B"
    reviews[0]["items"][2]["preference"] = "U"
    reviews[1]["items"][2]["preference"] = "A"
    reviews[0]["items"][3].update(B="U", preference="SKIP")
    mapping = [
        {
            "item_id": row["item_id"],
            "scenario_id": f"s{i // 2}",
            "A": f"s{i // 2}-a",
            "B": f"s{i // 2}-b",
            "chosen_id": f"s{i // 2}-a",
        }
        for i, row in enumerate(packet["items"])
    ]
    original = copy.deepcopy(reviews)
    report = summarize_reviews(packet, mapping, reviews)
    assert reviews == original
    assert report["distinct_contexts"] == report["distinct_unordered_pairs"] == 25
    assert report["authors"][0]["preference_outcomes_all_50"] == {
        "chose_ai_winner": 1,
        "chose_other_candidate": 0,
        "tie": 47,
        "uncertain": 1,
        "not_rankable": 1,
    }
    assert report["agreement"]["preference_among_both_rankable"] == {"agree": 47, "total": 49}
    assert report["agreement"]["preference_among_both_strict"] == {"agree": 0, "total": 1}
    assert report["agreement"]["candidate_validity"] == {"agree": 99, "total": 100}
    assert report["objective_concern_item_ids"] == ["T03"]
    assert not report["labels_modified"] and not report["adjudication_performed"]


def test_review_report_does_not_unblind_incomplete_reviews(review_case, tmp_path):
    packet, reviews = review_case
    write_json(tmp_path / "packet.json", packet)
    source = tmp_path / "author.json"
    write_json(source, reviews[0])
    # No private map or collection exists: the completeness check must fail first.
    with pytest.raises(ValueError, match="Two distinct"):
        review_report(tmp_path / "absent", tmp_path, [source], tmp_path / "report.json")
    assert not (tmp_path / "report.json").exists()


def test_partial_review_preserves_originals_without_passing_full_gate(review_case, tmp_path):
    packet, reviews = review_case
    write_json(tmp_path / "packet.json", packet)
    raw = tmp_path / "chat.txt"
    raw.write_text("Original reviewer submission, including exposure disclosures.\n")
    partial = {
        **reviews[0],
        "kind": "partial_training_pair_review",
        "batch": 1,
        "items": reviews[0]["items"][:10],
        "review_date": None,
        "review_date_verbatim": "same",
        "review_date_status": "unconfirmed",
        "packet_sha256": sha256(tmp_path / "packet.json"),
        "original_message_sha256": sha256(raw),
    }
    path = tmp_path / "partial.json"
    path.write_text(json.dumps(partial, indent=3) + "\n")
    stored = import_batch(tmp_path, path, raw)
    assert stored.read_bytes() == path.read_bytes()
    assert next((tmp_path / "responses/raw").iterdir()).read_bytes() == raw.read_bytes()
    assert import_batch(tmp_path, path, raw) == stored
    assert not (tmp_path / "mapping.private.json").exists()
    with pytest.raises(ValueError, match="review date"):
        validate_review(packet, partial)
    dated = {**partial, "review_date": "2026-12-02"}
    with pytest.raises(ValueError, match="exact packet"):
        validate_review(packet, dated)
    partial["saw_other_reviewer_labels"] = True
    path.write_text(json.dumps(partial))
    exposed = import_batch(tmp_path, path, raw)
    assert exposed != stored and stored.exists()  # Preserve revisions, never merge away disclosure.
    wrong_batch = copy.deepcopy(partial)
    wrong_batch["items"][-1]["item_id"] = "T49"
    write_json(path, wrong_batch)
    with pytest.raises(ValueError, match="exact packet"):
        import_batch(tmp_path, path, raw)
    write_json(path, partial)
    raw.write_text("Changed message")
    with pytest.raises(ValueError, match="Original chat message differs"):
        import_batch(tmp_path, path, raw)


def test_assembly_keeps_segment_disclosures_and_later_exposure(review_case, tmp_path):
    packet, reviews = review_case
    write_json(tmp_path / "packet.json", packet)
    raw = tmp_path / "message.txt"
    raw.write_text("Original message, including all original annotations and disclosures.\n")
    paths = []
    for batch in range(1, 6):
        record = {
            **reviews[0],
            "kind": "partial_training_pair_review",
            "batch": batch,
            "items": reviews[0]["items"][(batch - 1) * 10 : batch * 10],
            "packet_sha256": sha256(tmp_path / "packet.json"),
            "original_message_sha256": sha256(raw),
            "prior_exposure": f"Original disclosure for batch {batch}",
        }
        path = tmp_path / f"batch-{batch}.json"
        write_json(path, record)
        paths.append(import_batch(tmp_path, path, raw))
    clarification = tmp_path / "clarification.json"
    write_json(
        clarification,
        {
            "kind": "review_exposure_clarification",
            "reviewer": "Huzaifa",
            "answer": "Some exact clauses were reviewed with AI earlier—I’ll identify the items",
            "prior_ai_assisted_overlap": True,
            "exposure_scope_unresolved": True,
        },
    )
    assembled = assemble_batches(tmp_path, paths[::-1], [clarification])
    assert assembled == assemble_batches(tmp_path, paths, [clarification])
    assert assembled["items"] == reviews[0]["items"]
    assert [segment["metadata"]["prior_exposure"] for segment in assembled["segments"]] == [
        f"Original disclosure for batch {i}" for i in range(1, 6)
    ]
    assert assembled["saw_ai_verdicts"] is False  # Original declaration is not overwritten.
    assert assembled["prior_ai_assisted_overlap"] is True
    assert assembled["exposure_scope_unresolved"] is True
    assert assembled["clarifications"][0]["sha256"] == sha256(clarification)
    validate_review(packet, assembled)
    with pytest.raises(ValueError, match="blind reviews"):
        validate_reviews(packet, [assembled, reviews[1]])
    with pytest.raises(ValueError, match="exactly one"):
        assemble_batches(tmp_path, [paths[0], *paths[:-1]])
    source_hash = json.loads(paths[0].read_text())["original_message_sha256"]
    (tmp_path / "responses/raw" / f"message-{source_hash}.txt").write_text("Modified raw")
    with pytest.raises(ValueError, match="Original chat message differs"):
        assemble_batches(tmp_path, paths)


def test_human_only_report_accepts_disclosures_but_never_unblinds(review_case, tmp_path):
    packet, reviews = review_case
    write_json(tmp_path / "packet.json", packet)
    reviews[0].update(prior_ai_assisted_overlap=True, exposure_scope_unresolved=True)
    reviews[0]["items"][0].update(A="U", preference="SKIP")
    reviews[0]["items"][1]["preference"] = "A"
    reviews[1]["items"][1]["preference"] = "B"
    original = copy.deepcopy(reviews)
    paths = []
    for review in reviews:
        path = tmp_path / f"{review['reviewer']}.json"
        write_json(path, {**review, "packet_sha256": sha256(tmp_path / "packet.json")})
        paths.append(path)
    # Neither a collection nor a private mapping exists. They must not be accessed.
    report = review_report(
        tmp_path / "absent", tmp_path, paths, tmp_path / "human.json", human_only=True
    )
    assert reviews == original
    assert report["reviewer_item_observations"] == 100
    assert report["agreement"]["candidate_validity"] == {"agree": 99, "total": 100}
    assert report["agreement"]["preference_among_both_rankable"] == {"agree": 48, "total": 49}
    assert report["candidate_disagreements"] == [
        {"item_id": "T00", "candidate": "A", "labels": {"Huzaifa": "U", "Alex": "V"}}
    ]
    assert not report["blind_review_gate_passed"]
    assert not report["private_mapping_opened"] and not report["ai_comparison_performed"]
    assert "mapping" not in report["source_sha256"]
    with pytest.raises(ValueError, match="blind reviews"):
        review_report(tmp_path / "absent", tmp_path, paths, tmp_path / "ai.json")
    assert not (tmp_path / "ai.json").exists()


def test_wording_help_requires_explicit_no_judgments_and_recorded_scope(review_case):
    packet, reviews = review_case
    assisted = reviews[0]
    assisted.update(prior_ai_assisted_overlap=True, exposure_scope_unresolved=False)
    with pytest.raises(ValueError, match="blind reviews"):
        validate_reviews(packet, reviews)
    assisted["exposure_resolution"] = {
        "ai_assistance_type": "wording_interpretation_only",
        "saw_ai_validity_or_preference_judgments": False,
        "scope_policy": "all_candidates_in_reported_and_possible_items",
        "conservative_item_ids": ["T00"],
    }
    validate_reviews(packet, reviews)
    assisted["saw_ai_verdicts"] = True
    with pytest.raises(ValueError, match="blind reviews"):
        validate_reviews(packet, reviews)
    assisted["saw_ai_verdicts"] = False
    assisted["exposure_resolution"]["saw_ai_validity_or_preference_judgments"] = True
    with pytest.raises(ValueError, match="blind reviews"):
        validate_reviews(packet, reviews)


def test_objective_disposition_filters_all_affected_pairs_without_relabeling(
    corpus, study, tmp_path
):
    from redline_align.artifacts import write_jsonl
    from redline_align.prompts import context_payload

    scenarios, candidates, assessments = corpus
    pairs, _ = build_pairs(scenarios, candidates, assessments, study, 0.05)
    source = tmp_path / "source"
    source.mkdir()
    for name, rows in (("scenarios", scenarios), ("candidates", candidates), ("pairs", pairs)):
        write_jsonl(source / f"{name}.jsonl", rows)
    pair = pairs[0]
    scenario = next(s for s in scenarios if s.id == pair.scenario_id)
    candidate = next(c for c in candidates if c.id == pair.chosen_id)
    packet_path = tmp_path / "packet.json"
    write_json(
        packet_path,
        {
            "items": [
                {
                    "item_id": "T01",
                    "context": context_payload(scenario),
                    "A": candidate.revision.model_dump(),
                }
            ]
        },
    )
    review_paths = []
    for name, label in (("Huzaifa", "U"), ("Alex", "V")):
        path = tmp_path / f"{name}.json"
        write_json(
            path,
            {
                "reviewer": name,
                "items": [{"item_id": "T01", "scenario": "C", "A": label, "B": "V"}],
            },
        )
        review_paths.append(path)
    original_hashes = {path: sha256(path) for path in [source / "pairs.jsonl", *review_paths]}
    decision = {
        "kind": "author_objective_disposition",
        "status": "approved",
        "decision_maker": "Huzaifa",
        "decision_date": "2026-12-03",
        "answer": "Apply the conservative exclusion; preserve the disagreement.",
        "packet_sha256": sha256(packet_path),
        "source_pairs_sha256": sha256(source / "pairs.jsonl"),
        "review_sha256": [sha256(path) for path in review_paths],
        "cases": [
            {
                "case_id": "O01",
                "candidate_ids": [candidate.id],
                "disposition": "exclude_candidate",
                "reason": "Unresolved validity disagreement.",
            }
        ],
    }
    path = tmp_path / "decision.json"
    write_json(path, decision)
    retained, removed = apply_disposition(source, packet_path, review_paths, path)
    assert {p.id for p in retained} | {p["pair_id"] for p in removed} == {p.id for p in pairs}
    assert all(candidate.id not in {p.chosen_id, p.rejected_id} for p in retained)
    assert all(p.model_dump() in [original.model_dump() for original in pairs] for p in retained)
    assert all(sha256(p) == expected for p, expected in original_hashes.items())
    decision["cases"][0]["candidate_ids"].append(pair.rejected_id)
    write_json(path, decision)
    with pytest.raises(ValueError, match="exactly the objective concerns"):
        apply_disposition(source, packet_path, review_paths, path)
    decision["status"] = "proposed"
    write_json(path, decision)
    with pytest.raises(ValueError, match="explicit recorded"):
        apply_disposition(source, packet_path, review_paths, path)
