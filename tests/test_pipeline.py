import json

from redline_align.config import load_yaml
from redline_align.experiments import experiment_plan
from redline_align.quickstart import run_quickstart


def test_run_counts_include_audit_orders_and_reuse_base(root, study):
    plan = experiment_plan(
        study,
        load_yaml(root / "configs/experiments.yaml"),
        load_yaml(root / "configs/evaluation.yaml"),
    )
    assert plan["n_training_runs"] == 6
    assert plan["unique_policy_outputs"] == 420
    assert plan["original_judge_calls"] == 480
    assert plan["audit_transactions"] == 8
    assert plan["additional_audit_calls"] == 384
    assert plan["total_test_judge_calls"] == 864


def test_quickstart_is_offline_traceable_and_explicitly_a_demo(root, tmp_path, monkeypatch):
    def forbidden(*args, **kwargs):
        raise AssertionError("Quickstart attempted an HTTP request")

    monkeypatch.setattr("httpx.Client.send", forbidden)
    result = run_quickstart(root, tmp_path)
    assert result["api_calls"] == 0
    assert result["training_pairs"] == 8
    assert result["test_comparisons"] == 16
    summary = json.loads((tmp_path / "report/summary.json").read_text())
    assert summary["demonstration"] is True
    assert summary["n_transactions"] == 4
    manifest = json.loads((tmp_path / "manifest.json").read_text())
    assert manifest["settings"]["training_performed"] is False
    assert manifest["settings"]["token_lengths_checked"] is False
    assert not any(".env" in name for name in manifest["inputs"])
    assert (tmp_path / "report/comparison.png").is_file()
