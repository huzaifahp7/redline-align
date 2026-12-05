import json
import shutil
import sys
from types import SimpleNamespace

import pytest
import yaml

from redline_align.artifacts import write_json, write_jsonl
from redline_align.data.preferences import build_pairs
from redline_align.data.splits import assign_splits
from redline_align.training import bundle


@pytest.fixture
def frozen_case(root, tmp_path, corpus, study, monkeypatch):
    repo, source = tmp_path / "repo", tmp_path / "freeze"
    shutil.copytree(root / "configs", repo / "configs")
    shutil.copytree(root / "prompts", repo / "prompts")
    source.mkdir()
    scenarios, candidates, assessments = corpus
    names = {s.id: s.id.replace("fixture-", "study-") for s in scenarios}
    scenarios = [s.model_copy(update={"id": names[s.id]}) for s in scenarios]
    candidates = [c.model_copy(update={"scenario_id": names[c.scenario_id]}) for c in candidates]
    assignments = assign_splits(scenarios, {"train": 4, "validation": 4, "test": 4}, 17)
    pairs, _ = build_pairs(scenarios, candidates, assessments, study, 0.05)
    pairs = [p for p in pairs if assignments[p.scenario_id] != "test"]
    for name, data in (("scenarios", scenarios), ("candidates", candidates), ("pairs", pairs)):
        write_jsonl(source / f"{name}.jsonl", data)
    write_json(source / "splits.json", assignments)
    config = study.model_dump()
    config["status"] = "frozen"
    config["preferences"]["selected_margin"] = 0.05
    (source / "study.yaml").write_text(yaml.safe_dump(config))
    freeze = {
        "status": "reviewed",
        "interpretation": "exploratory_only",
        "files_sha256": {p.name: bundle.sha256(p) for p in source.iterdir()},
        "protocol_inputs_sha256": {
            name: bundle.sha256(repo / name)
            for name in ("configs/training.yaml", "prompts/policy.jinja")
        },
    }
    write_json(source / "freeze.json", freeze)
    calls = []

    def load_tokenizer(name, **kwargs):
        calls.append((name, kwargs))
        return SimpleNamespace(
            init_kwargs={},  # Actual fast tokenizers need not expose _commit_hash.
            backend_tokenizer=SimpleNamespace(to_str=lambda: "test tokenizer state"),
            chat_template="test chat template",
        )

    monkeypatch.setitem(
        sys.modules,
        "transformers",
        SimpleNamespace(AutoTokenizer=SimpleNamespace(from_pretrained=load_tokenizer)),
    )
    monkeypatch.setattr(bundle, "sequence_length", lambda tokenizer: lambda prompt, completion: 100)
    return repo, source, calls


def test_bundle_pins_tokenizer_and_matches_all_six_jobs(frozen_case, tmp_path):
    root, source, calls = frozen_case
    output = tmp_path / "bundle"
    manifest = bundle.export_bundle(root, source, output)
    assert calls == [
        (
            "Qwen/Qwen3-4B-Instruct-2507",
            {"revision": "cdbee75f17c01a7cc42f958dc650907174af0554", "trust_remote_code": False},
        )
    ]
    assert len(manifest["jobs"]) == 6
    assert manifest["tokenizer_sha256"] and manifest["chat_template_sha256"]
    rows = [
        [json.loads(line) for line in (output / job["data_file"]).read_text().splitlines()]
        for job in manifest["jobs"]
    ]
    expected_pairs = sorted(row["pair_id"] for row in rows[0])
    assert expected_pairs
    assert all(sorted(row["pair_id"] for row in job) == expected_pairs for job in rows)
    assert bundle.load_bundle(output) == manifest
    (output / manifest["jobs"][0]["data_file"]).write_text("modified")
    with pytest.raises(ValueError, match="Training bundle changed"):
        bundle.load_bundle(output)


@pytest.mark.parametrize("target", ["protocol", "source"])
def test_bundle_rejects_changed_inputs_before_tokenizer_load(frozen_case, tmp_path, target):
    root, source, calls = frozen_case
    path = root / "prompts/policy.jinja" if target == "protocol" else source / "pairs.jsonl"
    path.write_text(path.read_text() + "\nchanged")
    with pytest.raises(ValueError, match="changed"):
        bundle.export_bundle(root, source, tmp_path / "bundle")
    assert calls == []
