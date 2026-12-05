import json
import shutil
from collections import Counter

import pytest

from redline_align.collection import (
    calibration_ids,
    collect_labels,
    coverage_slots,
    run_collection,
)
from redline_align.config import load_yaml
from redline_align.data.scenario_specs import load_specifications
from redline_align.data.splits import assign_splits
from redline_align.providers import (
    ProviderError,
    ProviderHTTPError,
    ProviderTransportError,
    RequestStore,
)
from redline_align.schemas import Provenance, Revision


def test_prospective_coverage_and_calibration(study, corpus):
    slots = coverage_slots()
    assert len(slots) == len({slot["id"] for slot in slots}) == 200
    assert Counter(slot["issue_family"] for slot in slots) == dict.fromkeys(
        study.issue_families, 50
    )
    assert set(Counter((s["issue_family"], s["represented_role"]) for s in slots).values()) == {25}
    assert all(
        len({s["represented_role"] for s in slots if s["topic"] == topic}) == 2
        for topic in {s["topic"] for s in slots}
    )
    template = corpus[0][0]
    scenarios = [
        template.model_copy(
            update={
                "id": slot["id"],
                "transaction_id": slot["id"],
                "duplicate_group": slot["id"],
                "issue_family": slot["issue_family"],
                "original_clause": str(index),
            }
        )
        for index, slot in enumerate(slots)
    ]
    assignments = assign_splits(scenarios, study.split_counts, study.split_seed)
    selected = calibration_ids(scenarios, assignments, study)
    assert len(selected) == 12
    assert all(assignments[sid] == "validation" for sid in selected)
    assert Counter(s.issue_family for s in scenarios if s.id in selected) == dict.fromkeys(
        study.issue_families, 3
    )
    assert selected == calibration_ids(scenarios[::-1], assignments, study)


def test_task_failure_is_preserved_without_content_regeneration(tmp_path):
    class Client:
        calls = 0

        def complete_json(self, **kwargs):
            self.calls += 1
            raise ProviderError("bounded transport failure")

    client = Client()
    store = RequestStore(
        tmp_path,
        client,
        {"roles": {"generator": "example/model"}},
        {"parameters": {"generator": {"max_tokens": 64}}},
    )
    first = store.request("one", "generator", Revision, "prompt", {}, 17)
    assert first["status"] == "failed"
    assert store.request("one", "generator", Revision, "prompt", {}, 17) == first
    assert client.calls == 1
    with pytest.raises(ValueError, match="inputs changed"):
        store.request("one", "generator", Revision, "different prompt", {}, 17)


def test_initial_batch_is_resumable_and_does_not_label(root, tmp_path):
    repo, output = tmp_path / "repo", tmp_path / "run"
    for directory in ("configs", "prompts"):
        shutil.copytree(root / directory, repo / directory)
    for name in ("pyproject.toml", "uv.lock"):
        shutil.copyfile(root / name, repo / name)
    specs = load_specifications(root / "data/fixtures/scenario_specs.json")
    models = load_yaml(root / "configs/models.yaml")
    calls = []

    class Fake:
        def __init__(self, **kwargs):
            pass

        def __enter__(self):
            return self

        def __exit__(self, *args):
            pass

        def catalog(self):
            return [
                {
                    "id": name,
                    "supported_parameters": [
                        "max_tokens",
                        "temperature",
                        "reasoning",
                        "seed",
                        "response_format",
                    ],
                }
                for name in models["roles"].values()
            ]

        def check_key(self):
            return True

        def complete_json(self, **kwargs):
            rid = kwargs["request_id"]
            calls.append(rid)
            assert "json" in kwargs["messages"][0]["content"].lower()
            if rid.endswith("/specification"):
                spec = next(s for s in specs if f"-{s.issue_family}-" in rid)
                value = spec.model_dump(mode="json", exclude={"id", "issue_family"})
                value["represented_party"] = next(
                    p.id for p in spec.parties if p.role == "supplier"
                )
                return {"content": value}
            assert rid.endswith("/audit")
            return {
                "content": {"coherent": True, "in_scope": True, "feasible": True, "concerns": []}
            }

    run_collection(
        repo,
        output,
        repo / "configs/collection.yaml",
        initialize_only=True,
        client_factory=lambda **kwargs: pytest.fail("Initialization must remain offline"),
    )
    assert not (output / "scenario_slots").exists()
    run_collection(repo, output, repo / "configs/collection.yaml", limit=4, client_factory=Fake)
    assert len(calls) == 8
    assert not (output / "candidates.jsonl").exists()
    assert json.loads((output / "scenario_screen.json").read_text())["complete"] is False
    run_collection(repo, output, repo / "configs/collection.yaml", limit=4, client_factory=Fake)
    assert len(calls) == 8
    (repo / "prompts/scenario_spec.jinja").write_text("changed")
    with pytest.raises(ValueError, match="inputs changed"):
        run_collection(repo, output, repo / "configs/collection.yaml", limit=4, client_factory=Fake)


@pytest.mark.parametrize("missing_constraints", [False, True])
def test_labels_never_generate_or_score_test_candidates(
    root, tmp_path, study, corpus, missing_constraints
):
    scenarios, assignments = [], {}
    for family in study.issue_families:
        for index in range(5):
            sid = f"study-{family}-{index}"
            scenarios.append(
                corpus[0][0].model_copy(
                    update={
                        "id": sid,
                        "transaction_id": sid,
                        "duplicate_group": sid,
                        "issue_family": family,
                    }
                )
            )
            assignments[sid] = "validation" if index < 3 else "train" if index == 3 else "test"
    config = load_yaml(root / "configs/collection.yaml")
    calls = []

    class FakeStore:
        def request(self, rid, role, schema, prompt, local, seed):
            calls.append(rid)
            assert all(s.id not in rid for s in scenarios if assignments[s.id] == "test")
            provenance = {
                "model": "fake/model",
                "request_id": rid,
                "prompt_hash": "fixture",
                "seed": seed,
            }
            if schema is Revision:
                return {
                    "status": "ok",
                    "record": {"replacement_clause": rid, "rationale": "fixture"},
                    "provenance": provenance,
                }
            row = corpus[2][0].model_copy(update={**local, "provenance": Provenance(**provenance)})
            if missing_constraints:
                checks = [
                    *row.constraint_checks[:-1],
                    row.constraint_checks[-1].model_copy(update={"constraint_id": "unrelated"}),
                ]
                row = row.model_copy(update={"constraint_checks": checks})
            return {"status": "ok", "record": row.model_dump()}

    collect_labels(root, tmp_path, FakeStore(), config, study, scenarios, assignments, workers=2)
    assert len(calls) == 64 + 64 + 48
    calibration = json.loads((tmp_path / "calibration.json").read_text())
    assert calibration["reliability_met"] is False
    assert calibration["selected_margin"] == 0.2
    if missing_constraints:
        assert (tmp_path / "assessments.jsonl").read_text() == ""
        assert (tmp_path / "pairs.jsonl").read_text() == ""
        assert len(list((tmp_path / "invalid_assessments").glob("*.json"))) == 112


def test_permanent_request_error_stops_new_scenario_attempts(tmp_path):
    class Client:
        calls = 0

        def complete_json(self, **kwargs):
            self.calls += 1
            raise ProviderHTTPError(400)

    client = Client()
    models = {"roles": {"generator": "fixture/model"}}
    config = {"parameters": {"generator": {"max_tokens": 64}}}
    store = RequestStore(tmp_path, client, models, config)
    with pytest.raises(ProviderHTTPError):
        store.request("one", "generator", Revision, "prompt", {}, 17)
    with pytest.raises(ProviderError, match="halted"):
        store.request("two", "generator", Revision, "prompt", {}, 18)
    fresh = RequestStore(tmp_path, client, models, config)
    with pytest.raises(ProviderHTTPError):
        fresh.request("one", "generator", Revision, "prompt", {}, 17)
    assert client.calls == 1


def test_transport_interruption_stops_followup_dispatch_and_plain_resume(tmp_path):
    class Client:
        calls = 0

        def complete_json(self, **kwargs):
            self.calls += 1
            raise ProviderTransportError("connection interrupted")

    client = Client()
    models = {"roles": {"generator": "fixture/model"}}
    config = {"parameters": {"generator": {"max_tokens": 64}}}
    store = RequestStore(tmp_path, client, models, config)
    with pytest.raises(ProviderTransportError):
        store.request("one", "generator", Revision, "prompt", {}, 17)
    with pytest.raises(ProviderError, match="halted"):
        store.request("two", "generator", Revision, "prompt", {}, 18)
    fresh = RequestStore(tmp_path, client, models, config)
    with pytest.raises(ProviderTransportError, match="requires recovery"):
        fresh.request("one", "generator", Revision, "prompt", {}, 17)
    assert client.calls == 1
