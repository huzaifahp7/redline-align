import shutil

import pytest

from redline_align.artifacts import write_json, write_jsonl
from redline_align.training import sizing


@pytest.fixture
def sizing_case(root, tmp_path, corpus):
    source = tmp_path / "collection"
    (source / "snapshot/configs").mkdir(parents=True)
    (source / "snapshot/prompts").mkdir()
    for relative in ("configs/study.yaml", "prompts/policy.jinja"):
        shutil.copyfile(root / relative, source / "snapshot" / relative)
    scenarios, candidates, _ = corpus
    write_jsonl(source / "scenarios.jsonl", scenarios)
    write_jsonl(source / "candidates.jsonl", candidates)
    write_json(source / "splits.json", {s.id: "train" for s in scenarios})
    return source, scenarios, candidates


def test_sizing_records_any_view_overlength_without_truncation_or_selection(
    sizing_case, monkeypatch
):
    source, _, candidates = sizing_case
    before = {p: p.read_bytes() for p in source.rglob("*") if p.is_file()}

    def encode(row, tokenizer):
        # A different profile can push the same candidate beyond the training limit.
        n = 4 if "Client priorities are unspecified." in row["prompt"][0]["content"] else 2
        assert row["chosen"] == row["rejected"]
        assert row["chosen"][0]["content"]
        return {"prompt_input_ids": [0] * n, "chosen_input_ids": [1] * 8}

    monkeypatch.setattr(sizing, "encode_pair", encode)
    report = sizing.measure_candidates(source, object(), 10)
    assert report["candidates_overlength_in_any_view"] == len(candidates)
    assert report["profile_views"] == 3 * len(candidates)
    assert all(row["total_tokens"] == 12 for row in report["views"] if row["overlength"])
    assert report["is_training_export"] is False
    assert report["changes_data_selection"] is False
    assert all(path.read_bytes() == content for path, content in before.items())


def test_sizing_rejects_test_candidates_before_tokenization(sizing_case, monkeypatch):
    source, scenarios, _ = sizing_case
    write_json(source / "splits.json", {s.id: "test" for s in scenarios})
    monkeypatch.setattr(
        sizing, "encode_pair", lambda *a: pytest.fail("Do not tokenize test outputs")
    )
    with pytest.raises(ValueError, match="Test candidates"):
        sizing.measure_candidates(source, object(), 3072)
