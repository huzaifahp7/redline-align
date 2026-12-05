import json
import shutil

import pytest
import yaml

from redline_align.artifacts import build_manifest, write_json, write_jsonl
from redline_align.collection import collect_scenarios, coverage_slots, run_collection
from redline_align.config import load_study, load_yaml
from redline_align.data.collection_handoff import (
    load_precollected_scenarios,
    prepare_handoff,
    sha256,
)
from redline_align.data.scenario_specs import load_specifications


@pytest.fixture
def handoff(root, tmp_path, corpus):
    origin, destination = tmp_path / "origin", tmp_path / "source"
    snapshot = origin / "snapshot"
    for name in ("configs", "prompts", "src"):
        shutil.copytree(root / name, snapshot / name, ignore=shutil.ignore_patterns("__pycache__"))
    for name in ("pyproject.toml", "uv.lock"):
        shutil.copyfile(root / name, snapshot / name)
    inputs = [
        snapshot / "configs/collection.yaml",
        snapshot / "configs/study.yaml",
        snapshot / "configs/collection_models.yaml",
        snapshot / "pyproject.toml",
        snapshot / "uv.lock",
        *sorted((snapshot / "src").rglob("*.py")),
        *sorted((snapshot / "prompts").glob("*.jinja")),
    ]
    manifest = build_manifest(snapshot, inputs, kind="study_collection")
    manifest.update(
        configuration=load_yaml(snapshot / "configs/collection.yaml"),
        study=load_study(snapshot / "configs/study.yaml").model_dump(),
        config_path="configs/collection.yaml",
    )
    write_json(origin / "manifest.json", manifest)
    rows, dispositions = [], []
    for i, slot in enumerate(coverage_slots()):
        row = (
            corpus[0][0].model_copy(
                update={
                    "id": f"scenario-{i}",
                    "transaction_id": f"transaction-{i}",
                    "duplicate_group": f"group-{i}",
                    "issue_family": slot["issue_family"],
                    "original_clause": f"Distinct test clause {i}",
                }
            )
            if i >= 4
            else None
        )
        attempts = (
            [{"scenario_id": row.id, "disposition": "accepted"}]
            if row
            else [
                {"scenario_id": f"failed-{i}-{a}", "disposition": "audit_flagged"} for a in range(3)
            ]
        )
        dispositions.append(
            {"slot": slot, "attempts": attempts, "scenario": row.model_dump() if row else None}
        )
        if row:
            rows.append(row)
    write_json(origin / "scenario_dispositions.json", dispositions)
    write_jsonl(origin / "scenarios.jsonl", rows)
    write_json(origin / "budget_summary.json", {"accounted_cost_usd": 4.123})
    prepare_handoff(origin, destination, root, rationale="Fixture: preserve bounded shortfall.")
    return origin, destination


def test_handoff_preserves_all_cases_and_bounds_combined_spend(handoff):
    origin, source = handoff
    config = load_yaml(source / "configs/collection.yaml")
    study = load_study(source / "configs/study.yaml")
    rows, inputs = load_precollected_scenarios(source, config, study, coverage_slots())
    assert len(rows) == 196
    assert study.split_counts == {"train": 136, "validation": 30, "test": 30}
    assert (source / "construction_import/scenarios.jsonl").read_bytes() == (
        origin / "scenarios.jsonl"
    ).read_bytes()
    assert len(inputs) == 5
    assert config["budget_usd"] == 20.34
    assert config["budget_usd"] + 4.123 <= 24.47


@pytest.mark.parametrize(
    "change,match",
    [
        ("hash", "Imported input changed"),
        ("path", "escapes"),
        ("omit_case", "every accepted scenario"),
        ("missing_slot", "Every original construction slot"),
        ("threshold", "all other study rules"),
        ("parameters", "request settings"),
        ("budget", "exceed the original cap"),
        ("prompt", "label dependency changed"),
        ("post_labels", "pre-label shortfall amendment"),
    ],
)
def test_handoff_rejects_silent_design_or_corpus_changes(handoff, change, match):
    _, source = handoff
    config = load_yaml(source / "configs/collection.yaml")
    study = load_study(source / "configs/study.yaml")
    if change == "hash":
        (source / "construction_import/scenarios.jsonl").write_text("changed")
    elif change == "path":
        config["precollected_scenarios"]["scenarios"]["path"] = "../outside.jsonl"
    elif change in {"omit_case", "missing_slot", "post_labels"}:
        key = {
            "omit_case": "scenarios",
            "missing_slot": "dispositions",
            "post_labels": "amendment",
        }[change]
        item = config["precollected_scenarios"][key]
        path = source / item["path"]
        if change == "omit_case":
            path.write_text("\n".join(path.read_text().splitlines()[1:]) + "\n")
        else:
            value = json.loads(path.read_text())
            if change == "missing_slot":
                value.pop()
            else:
                value["labels_observed"] = True
            write_json(path, value)
        item["sha256"] = sha256(path)
    elif change == "threshold":
        study = study.model_copy(
            update={"preferences": study.preferences.model_copy(update={"agreement_target": 0.5})}
        )
    elif change == "parameters":
        config["parameters"]["training_judge"]["max_tokens"] += 1
    elif change == "budget":
        config["budget_usd"] = 24.47
    elif change == "prompt":
        (source / "prompts/score.jinja").write_text("changed")
    with pytest.raises(ValueError, match=match):
        load_precollected_scenarios(source, config, study, coverage_slots())


def test_imported_collection_screens_and_splits_without_regeneration(
    handoff, tmp_path, monkeypatch
):
    _, source = handoff
    output = tmp_path / "run"
    models = load_yaml(source / "configs/collection_models.yaml")

    class Client:
        def __init__(self, **kwargs):
            pass

        def __enter__(self):
            return self

        def __exit__(self, *args):
            pass

        def catalog(self):
            return [
                {
                    "id": model,
                    "supported_parameters": [
                        "max_tokens",
                        "temperature",
                        "reasoning",
                        "seed",
                        "response_format",
                    ],
                }
                for model in models["roles"].values()
            ]

        def check_key(self):
            return True

        def complete_json(self, **kwargs):
            pytest.fail("Imported scenarios must not dispatch generation or audit requests")

    # This fixture repeats clause templates; duplicate semantics have independent tests.
    monkeypatch.setattr("redline_align.collection.find_near_duplicates", lambda rows: [])
    run_collection(source, output, source / "configs/collection.yaml", client_factory=Client)
    split = json.loads((output / "splits.json").read_text())
    assert list(split.values()).count("test") == 30
    assert list(split.values()).count("validation") == 30
    assert len(split) == 196
    assert not (output / "candidates.jsonl").exists()
    assert json.loads((output / "budget_summary.json").read_text())["http_attempts"] == 0
    # Resume remains bound to the imported artifacts, not a mutable external path.
    run_collection(source, output, source / "configs/collection.yaml", client_factory=Client)
    with pytest.raises(ValueError, match="partial batch"):
        run_collection(source, output, source / "configs/collection.yaml", limit=4)
    config = load_yaml(source / "configs/collection.yaml")
    del config["precollected_scenarios"]
    (source / "configs/collection.yaml").write_text(yaml.safe_dump(config))
    with pytest.raises(ValueError, match="200 contexts"):
        run_collection(source, tmp_path / "unamended", source / "configs/collection.yaml")


@pytest.mark.parametrize("blocker", ["collection.lock", "candidates.jsonl"])
def test_handoff_requires_finished_pre_label_construction(handoff, root, tmp_path, blocker):
    origin, _ = handoff
    (origin / blocker).touch()
    with pytest.raises(ValueError, match="active construction|precede candidate"):
        prepare_handoff(origin, tmp_path / "blocked", root, rationale="Cannot proceed.")


def test_refill_retains_accepted_cases_and_requests_only_exhausted_slots(handoff, root, tmp_path):
    origin, _ = handoff
    source, output = tmp_path / "refill-source", tmp_path / "refill-run"
    amendment = prepare_handoff(origin, source, root, rationale="Clock direction fix.", refill=True)
    config = load_yaml(source / "configs/collection.yaml")
    study = load_study(source / "configs/study.yaml")
    inherited, _ = load_precollected_scenarios(source, config, study, coverage_slots(), refill=True)
    assert len(inherited) == 196
    assert study.split_counts == {"train": 140, "validation": 30, "test": 30}
    assert amendment["additional_attempts_per_exhausted_slot"] == 3
    specs = load_specifications(root / "data/fixtures/scenario_specs.json")
    calls = []

    class Store:
        def request(self, rid, role, schema, prompt, local, seed):
            calls.append(rid)
            if rid.endswith("/specification"):
                spec = next(s for s in specs if s.issue_family == local["issue_family"])
                value = spec.model_dump(mode="json")
                value.update(local)
                value["represented_party"] = next(
                    p.id for p in spec.parties if p.role == "supplier"
                )
            else:
                value = {
                    **local,
                    "coherent": True,
                    "feasible": True,
                    "in_scope": True,
                    "concerns": [],
                    "provenance": {
                        "model": "fixture/model",
                        "request_id": rid,
                        "prompt_hash": "fixture",
                        "seed": seed,
                    },
                }
            return {"status": "ok", "record": value}

    scenarios = collect_scenarios(
        source, output, Store(), config, workers=2, inherited_slots=inherited
    )
    assert len(scenarios) == 200
    assert len(calls) == 8
    original = json.loads((origin / "scenario_dispositions.json").read_text())
    new = json.loads((output / "scenario_dispositions.json").read_text())
    assert new[4:] == original[4:]
    assert [row.id for row in scenarios[:4]] == [
        f"{config['collection_id']}-{slot['id']}-a1" for slot in coverage_slots()[:4]
    ]
    assert (
        collect_scenarios(source, output, Store(), config, workers=2, inherited_slots=inherited)
        == scenarios
    )
    assert len(calls) == 8


def test_refill_does_not_accept_scoring_or_split_changes(handoff, root, tmp_path):
    origin, _ = handoff
    source = tmp_path / "refill-source"
    prepare_handoff(origin, source, root, rationale="Clock direction fix.", refill=True)
    config = load_yaml(source / "configs/collection.yaml")
    study = load_study(source / "configs/study.yaml")
    changed = study.model_copy(
        update={"split_counts": {"train": 136, "validation": 30, "test": 30}}
    )
    with pytest.raises(ValueError, match="study rules stay fixed"):
        load_precollected_scenarios(source, config, changed, coverage_slots(), refill=True)
    (source / "prompts/score.jinja").write_text("changed")
    with pytest.raises(ValueError, match="label dependency changed"):
        load_precollected_scenarios(source, config, study, coverage_slots(), refill=True)
