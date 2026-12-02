import json
import shutil

import pytest

from redline_align.artifacts import write_json, write_jsonl
from redline_align.collection import calibration_ids
from redline_align.data.preferences import build_pairs, calibrate_margin
from redline_align.data.study_report import collection_report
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
    (output / "mapping.private.json").write_text("[]")
    with pytest.raises(ValueError, match="existing artifact differs"):
        make_packet(collection_case, output)
