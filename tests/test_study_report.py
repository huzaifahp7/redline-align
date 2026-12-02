import json
import shutil

import pytest

from redline_align.artifacts import write_json, write_jsonl
from redline_align.collection import calibration_ids
from redline_align.data.preferences import build_pairs, calibrate_margin
from redline_align.data.study_report import (
    collection_report,
    pre_margin_summary,
    supervision_summary,
)
from redline_align.data.study_review import make_packet


@pytest.fixture
def collection_case(root, tmp_path, corpus, study):
    source = tmp_path / "collection"
    (source / "snapshot/configs").mkdir(parents=True)
    shutil.copyfile(root / "configs/study.yaml", source / "snapshot/configs/study.yaml")
    scenarios, candidates, first, repeat = [], [], [], []
    assignments = {}
    for split in ("train", "validation"):
        for scenario in corpus[0]:
            sid = f"{split}-{scenario.id}"
            scenarios.append(
                scenario.model_copy(
                    update={
                        "id": sid,
                        "transaction_id": sid,
                        "duplicate_group": sid,
                        "history": f"Synthetic test {sid}",
                    }
                )
            )
            assignments[sid] = split
            templates = [c for c in corpus[1] if c.scenario_id == scenario.id]
            for index in range(4):
                template = templates[index % 2]
                cid = f"{sid}-c{index}"
                candidate = template.model_copy(
                    update={
                        "id": cid,
                        "scenario_id": sid,
                        "revision": template.revision.model_copy(
                            update={
                                "replacement_clause": template.revision.replacement_clause
                                + str(index)
                            }
                        ),
                    }
                )
                candidates.append(candidate)
                assessment = next(a for a in corpus[2] if a.candidate_id == template.id)
                for number, rows in ((1, first), (2, repeat)):
                    if number == 2 and split != "validation":
                        continue
                    rows.append(
                        assessment.model_copy(
                            update={
                                "candidate_id": cid,
                                "id": f"{cid}-pass-{number}",
                                "provenance": assessment.provenance.model_copy(
                                    update={"request_id": f"{cid}/pass-{number}"}
                                ),
                            }
                        )
                    )
    selected = calibration_ids(scenarios, assignments, study)
    chosen = [c for c in candidates if c.scenario_id in selected]
    chosen_ids = {c.id for c in chosen}
    calibration = calibrate_margin(
        [s for s in scenarios if s.id in selected],
        chosen,
        [a for a in first if a.candidate_id in chosen_ids],
        repeat,
        study,
    )
    pairs, _ = build_pairs(scenarios, candidates, first, study, calibration["selected_margin"])
    for name, data in (
        ("scenarios", scenarios),
        ("candidates", candidates),
        ("assessments", first + repeat),
        ("pairs", pairs),
    ):
        write_jsonl(source / f"{name}.jsonl", data)
    for name, data in (
        ("splits", assignments),
        ("calibration_ids", selected),
        ("calibration", calibration),
        ("scenario_screen", {"complete": True, "label_collection_allowed": True}),
        (
            "label_summary",
            {"pairs": len(pairs), "status": "awaiting_author_pair_audit_and_tokenizer_freeze"},
        ),
    ):
        write_json(source / f"{name}.json", data)
    return source


def test_report_reproduces_gate_and_transaction_uncertainty(collection_case):
    report = collection_report(collection_case)
    assert report["calibration_grid_complete"]
    assert report["policy_outcomes_observed"] is False
    assert report["saved_calibration"]["reliability_met"]
    assert set(report["supervision_by_split"]) == {"train", "validation"}
    assert report["supervision_by_split"]["train"]["retained_profile_pairs"] > 0
    for row in report["calibration_diagnostics"]["margin_diagnostics"]:
        if row["retained_profile_pairs"]:
            assert row["repeat_direction_agreement"] == 1
            assert row["agreement_confidence_interval"] == [1, 1]
    assert report == collection_report(collection_case)
    saved = report["saved_calibration"]
    saved["selected_margin"] = 0.20
    write_json(collection_case / "calibration.json", saved)
    with pytest.raises(ValueError, match="does not reproduce"):
        collection_report(collection_case)


def test_supervision_counts_actual_matched_reversals_and_empty_contexts(corpus, study):
    scenarios, candidates, assessments = corpus
    pairs, _ = build_pairs(scenarios, candidates, assessments, study, 0.05)
    protect = next(p for p in pairs if p.profile == "protect")
    close = protect.model_copy(
        update={
            "id": "fixture-opposite",
            "profile": "close",
            "chosen_id": protect.rejected_id,
            "rejected_id": protect.chosen_id,
        }
    )
    assignments = {s.id: "train" for s in scenarios}
    report = supervision_summary(scenarios, candidates, assessments, [protect, close], assignments)
    train = report["train"]
    assert train["retained_profile_pairs"] == 2
    assert train["distinct_unordered_pairs"] == 1
    assert train["opposite_winners_under_both_profiles"] == 1
    assert train["reversal_contexts"] == 1
    assert train["contexts_without_pairs"] == len(scenarios) - 1
    assert report["validation"]["valid_fraction_of_assessed"] is None
    same = close.model_copy(
        update={
            "chosen_id": protect.chosen_id,
            "rejected_id": protect.rejected_id,
        }
    )
    assert (
        supervision_summary(scenarios, candidates, assessments, [protect, same], assignments)[
            "train"
        ]["opposite_winners_under_both_profiles"]
        == 0
    )


def test_report_rejects_altered_pair_selection(collection_case):
    path = collection_case / "pairs.jsonl"
    path.write_text("\n".join(path.read_text().splitlines()[1:]) + "\n")
    with pytest.raises(ValueError, match="pairs do not reproduce"):
        collection_report(collection_case)


def test_pre_margin_reversals_keep_ties_and_exclude_invalid_duplicates(corpus, study):
    scenario = corpus[0][0]
    template = next(c for c in corpus[1] if c.scenario_id == scenario.id)
    assessment = next(a for a in corpus[2] if a.candidate_id == template.id)
    candidates, scores = [], []
    for index, (clause, protection, closure) in enumerate(
        [
            ("one", 1, 0),
            ("two", 0, 1),
            ("three", 1, 0),
            ("one", 0, 1),
            ("bad", 2, 2),
            ("unassessed", 2, 2),
        ]
    ):
        cid = f"c{index}"
        candidates.append(
            template.model_copy(
                update={
                    "id": cid,
                    "revision": template.revision.model_copy(update={"replacement_clause": clause}),
                }
            )
        )
        if index == 5:
            continue
        grades = {key: 0 for key in type(assessment.scores).model_fields}
        grades.update(client_protection=protection, deal_closing=closure)
        scores.append(
            assessment.model_copy(
                update={
                    "id": f"{cid}-pass-1",
                    "candidate_id": cid,
                    "scores": assessment.scores.model_copy(update=grades),
                    "well_formed": True,
                    "factual_support": index != 4,
                    "constraint_checks": [
                        c.model_copy(update={"status": "pass"})
                        for c in assessment.constraint_checks
                    ],
                }
            )
        )
    assignments = {scenario.id: "train"}
    report = pre_margin_summary([scenario], candidates, scores, assignments, study)
    assert report == pre_margin_summary([scenario], candidates[::-1], scores, assignments, study)
    assert report["train"] == {
        "valid_distinct_unordered_pairs": 3,
        "tie_under_at_least_one_profile": 1,
        "strict_under_both_profiles": 2,
        "opposite_winners": 2,
        "same_winner": 0,
        "contexts_with_eligible_pairs": 1,
        "contexts_with_strict_pairs": 1,
        "reversal_contexts": 1,
        "reversal_fraction_among_strict_pairs": 1.0,
    }
    assert report["validation"]["reversal_fraction_among_strict_pairs"] is None
    # These genuine synthetic direction changes are below the fixed fallback margin.
    retained, _ = build_pairs([scenario], candidates[:-1], scores, study, 0.20)
    assert retained == []


def test_blind_packet_has_profile_guidance_and_no_ai_choice(collection_case, tmp_path):
    output = tmp_path / "audit"
    packet = make_packet(collection_case, output)
    assert len(packet["items"]) == 50
    assert all(item["profile_description"] for item in packet["items"])
    assert not any("chosen_id" in item or "score_gap" in item for item in packet["items"])
    assert all(set(item["A"]) == {"replacement_clause", "rationale"} for item in packet["items"])
    assert packet == make_packet(collection_case, output)
    template = json.loads((output / "response_template.json").read_text())
    assert template["saw_ai_verdicts"] is None
    assert all(not item["preference"] for item in template["items"])
    mapping = json.loads((output / "mapping.private.json").read_text())
    assert all(item["scenario_id"].startswith("train-") for item in mapping)
    batches = sorted(output.glob("batch-*.md"))
    assert len(batches) == 5
    combined = "".join(path.read_text() for path in batches)
    for item in packet["items"]:
        assert combined.count(f"## {item['item_id']} —") == 1
        for value in item["context"].values():
            if isinstance(value, str):
                assert all("> " + line in combined for line in value.split("\n"))
        for constraint in item["context"]["hard_constraints"]:
            assert constraint["text"] in combined
        for letter in ("A", "B"):
            for value in item[letter].values():
                assert all("> " + line in combined for line in value.split("\n"))
    (output / "mapping.private.json").write_text("[]")
    with pytest.raises(ValueError, match="existing artifact differs"):
        make_packet(collection_case, output)
