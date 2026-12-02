import json
import re
import runpy
import shutil

import pytest
import yaml

from redline_align.config import load_yaml
from redline_align.data.scenario_specs import load_specifications
from redline_align.evaluation.measurement import (
    DirectRanking,
    measurement_report,
    stable_direction,
)
from redline_align.measurement import MeasurementConfig, run_measurement


def ranking(*, winner="A", order="original", repeat=1, profile="protect", valid_b=True):
    checks = [
        {"constraint_id": f"HC-0{i}", "status": "pass", "evidence": "explicit duty"} for i in (1, 2)
    ]
    candidate = {"constraint_checks": checks, "factual_support": True, "well_formed": True}
    return DirectRanking.model_validate(
        {
            "id": f"case/{profile}/{repeat}/{order}",
            "scenario_id": "case",
            "profile": profile,
            "repeat": repeat,
            "order": order,
            "candidates": {"A": candidate, "B": {**candidate, "factual_support": valid_b}},
            "winner": winner,
            "evidence": "comparison",
            "provenance": {"model": "fixture", "request_id": "fixture", "prompt_hash": "fixture"},
        }
    )


def test_reversed_labels_and_validity_map_together_without_ranking_excluded_pairs():
    assert ranking(order="reversed").canonical()["winner"] == "B"
    excluded = ranking(order="reversed", winner="SKIP", valid_b=False).canonical()
    assert excluded["winner"] == "SKIP"
    assert excluded["validity"] == {"A": False, "B": True}
    with pytest.raises(ValueError, match="Rank only both-valid"):
        ranking(winner="A", valid_b=False)
    with pytest.raises(ValueError, match="Rank only both-valid"):
        ranking(winner="SKIP")
    assert stable_direction(["A", "A", "A", "MISSING"]) == "MISSING"
    assert stable_direction(["A", "A", "A", "B"]) == "MIXED"
    assert stable_direction(["TIE"] * 4) == "TIE"
    assert stable_direction(["SKIP"] * 4) == "SKIP"


def test_case_denominators_missing_and_profile_reversals(study, corpus):
    grades = []
    for cid in ("left", "right"):
        for repeat in (1, 2):
            source = corpus[2][0]
            grades.append(
                source.model_copy(
                    update={
                        "id": f"{cid}-pass-{repeat}",
                        "candidate_id": cid,
                        "factual_support": True,
                        "well_formed": True,
                        "constraint_checks": [
                            c.model_copy(update={"status": "pass"})
                            for c in source.constraint_checks
                        ],
                    }
                )
            )
    pairs = [{"scenario_id": "case", "candidate_ids": {"A": "left", "B": "right"}}]
    direct = [
        ranking(
            profile=p,
            order=o,
            repeat=r,
            winner="A" if (p == "protect") == (o == "original") else "B",
        )
        for p in ("protect", "close")
        for r in (1, 2)
        for o in ("original", "reversed")
    ]
    slots = [
        {"scenario_id": "case", "disposition": "accepted"},
        {"scenario_id": "absent", "disposition": "generation_failed"},
    ]
    report = measurement_report(slots, pairs, grades, direct, study)
    assert report["planned_cases"] == 2
    assert report["grade_tied_valid_cases_both_passes"] == 1
    assert report["grade_tied_cases_with_stable_direct_reversal"] == 1
    assert report["order_agreement"]["matching_rankable_directions"] == 4
    assert report["cases"][1]["rating_passes"][0]["directions"]["protect"] == "MISSING"
    partial = measurement_report(slots, pairs, grades, direct[:-1], study)
    assert partial["stable_direct_reversal_cases"] == 0
    assert partial["cases"][0]["direct"]["close"]["stable_direction"] == "MISSING"
    conflicting = direct[:-1] + [
        ranking(profile="close", order="reversed", repeat=2, winner="SKIP", valid_b=False)
    ]
    disagreement = measurement_report(slots, pairs, grades, conflicting, study)
    assert disagreement["stable_direct_reversal_cases"] == 0
    assert disagreement["cases_with_method_validity_disagreement"] == 1
    assert disagreement["cases_with_direct_profile_validity_disagreement"] == 1


def test_frozen_diagnostic_grid_resume_and_no_main_data_mutation(root, tmp_path):
    repo, output = tmp_path / "repo", tmp_path / "run"
    for folder in ("configs", "prompts"):
        shutil.copytree(root / folder, repo / folder)
    (repo / "docs").mkdir()
    shutil.copyfile(root / "docs/measurement_v1_plan.md", repo / "docs/measurement_v1_plan.md")
    for name in ("pyproject.toml", "uv.lock"):
        shutil.copyfile(root / name, repo / name)
    path = repo / "configs/measurement_v1.yaml"
    config = load_yaml(path)
    config["comparison_corpora"] = []
    path.write_text(yaml.safe_dump(config))
    parsed_config = MeasurementConfig.model_validate(config)
    specs = load_specifications(root / "data/specs/pilot_v4.json")
    models = load_yaml(root / "configs/collection_models.yaml")
    calls = []

    class Fake:
        def __init__(self, **kwargs):
            pass

        def __enter__(self):
            return self

        def __exit__(self, *args):
            pass

        def check_key(self):
            return True

        def catalog(self):
            return [
                {
                    "id": name,
                    "supported_parameters": [
                        "max_tokens",
                        "reasoning",
                        "temperature",
                        "seed",
                        "response_format",
                    ],
                }
                for name in set(models["roles"].values())
            ]

        def complete_json(self, **kwargs):
            rid = kwargs["request_id"]
            calls.append(rid)
            text = kwargs["messages"][0]["content"]
            assert "json" in text.lower()
            if rid.endswith("/specification"):
                slot = next(s for s in parsed_config.coverage if f"-{s.id}/" in rid)
                spec = [s for s in specs if s.issue_family == slot.issue_family][slot.variant - 11]
                value = spec.model_dump(mode="json", exclude={"id", "issue_family"})
                value["represented_party"] = next(
                    p.id for p in spec.parties if p.role == slot.represented_role
                )
                return {"content": value}
            if rid.endswith("/audit"):
                return {
                    "content": {
                        "coherent": True,
                        "in_scope": True,
                        "feasible": True,
                        "concerns": [],
                    }
                }
            if rid.endswith(("-c1", "-c2")):
                return {"content": {"replacement_clause": rid, "rationale": "HIDDEN RATIONALE"}}
            assert (output / "candidate_freeze.json").exists()
            assert "HIDDEN RATIONALE" not in text
            context = json.loads(re.search(r"(?m)^Context: (.*)$", text).group(1))
            checks = [
                {"constraint_id": c["id"], "status": "pass", "evidence": "fixture duty"}
                for c in context["hard_constraints"]
            ]
            validity = {"constraint_checks": checks, "factual_support": True, "well_formed": True}
            if "/grade-" in rid:
                dimensions = (
                    "client_protection",
                    "commercial_alignment",
                    "negotiation_quality",
                    "counterparty_acceptability",
                    "deal_closing",
                )
                return {
                    "content": {
                        **validity,
                        "scores": dict.fromkeys(dimensions, 1),
                        "evidence": dict.fromkeys(dimensions, "fixture"),
                    }
                }
            assert "/direct/" in rid
            profile, _, order = rid.split("/direct/")[1].split("/")
            return {
                "content": {
                    "candidates": {"A": validity, "B": validity},
                    "winner": "A" if (profile == "protect") == (order == "original") else "B",
                    "evidence": "fixture comparison",
                }
            }

    report = run_measurement(repo, output, path, client_factory=Fake)
    assert report["all_planned_measurements_observed"]
    assert len(calls) == len(set(calls)) == 192
    assert report["stable_direct_reversal_cases"] == 12
    assert report["grade_tied_valid_cases_both_passes"] == 12
    assert not (output / "pairs.jsonl").exists()
    assert not (output / "splits.json").exists()
    original_packet = (output / "review/packet.json").read_bytes()
    run_measurement(repo, output, path, client_factory=Fake)
    assert len(calls) == 192
    assert (output / "review/packet.json").read_bytes() == original_packet
    export = runpy.run_path(str(root / "scripts/export_measurement_release.py"))["export_run"]
    destination = tmp_path / "release"
    metadata = export(output, destination)
    assert metadata["report_reproduced"]
    assert not (destination / "api_cache").exists()
    assert export(output, destination) == metadata
    report_path = output / "report.json"
    corrupted = json.loads(report_path.read_text())
    corrupted["stable_direct_reversal_cases"] = 0
    report_path.write_text(json.dumps(corrupted))
    with pytest.raises(ValueError, match="does not reproduce"):
        export(output, destination)
    with (repo / "prompts/score.jinja").open("a") as f:
        f.write("\nChanged input\n")
    with pytest.raises(ValueError, match="inputs changed"):
        run_measurement(repo, output, path, client_factory=Fake)
    assert len(calls) == 192
