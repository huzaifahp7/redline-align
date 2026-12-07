import importlib.util
import json
import zipfile
from pathlib import Path
from types import SimpleNamespace

import pytest

from redline_align.artifacts import write_jsonl
from redline_align.schemas import Scenario
from redline_align.training import tokenization
from redline_align.training.bundle import load_bundle
from redline_align.v2 import bundle as bundle_module
from redline_align.v2.config import load_v2_study
from redline_align.v2.schemas import ClauseOutput

ROOT = Path(__file__).resolve().parents[2]
ZIP = ROOT / "data/study/artifacts.zip"
FROZEN = "runs/study-frozen-20261203"

spec = importlib.util.spec_from_file_location("v2_stage0", ROOT / "scripts/v2_stage0.py")
stage0 = importlib.util.module_from_spec(spec)
spec.loader.exec_module(stage0)


def fake_tokenizer():
    return SimpleNamespace(
        backend_tokenizer=SimpleNamespace(to_str=lambda: '{"fake": true}'),
        chat_template="{{ messages }}",
    )


def zip_lines(name: str) -> list[dict]:
    with zipfile.ZipFile(ZIP) as archive:
        text = archive.read(f"{FROZEN}/{name}").decode()
    return [json.loads(line) for line in text.splitlines() if line.strip()]


def validation_scenarios() -> list[Scenario]:
    split = json.loads(zipfile.ZipFile(ZIP).read(f"{FROZEN}/splits.json"))
    return [
        Scenario.model_validate(r)
        for r in zip_lines("scenarios.jsonl")
        if split[r["id"]] == "validation"
    ]


@pytest.fixture(scope="module")
def prepared(tmp_path_factory):
    output = tmp_path_factory.mktemp("stage0") / "stage0"
    with pytest.MonkeyPatch.context() as patch:
        # Length checks need the pinned TRL; these tests cover the export and counts only.
        patch.setattr(bundle_module, "validate_lengths", lambda rows, tokenizer, maximum: None)
        patch.setattr(
            tokenization, "sequence_length", lambda tokenizer: lambda prompt, completion: 1
        )
        summary = stage0.prepare(ROOT, output, fake_tokenizer())
    return output, summary


def test_prepare_rebuilds_the_approved_follow_up(prepared) -> None:
    output, summary = prepared
    assert summary["pairs"] == {"train": 229, "validation": 19}
    assert summary["opposing_candidate_pairs"] == {"train": 9, "validation": 0}
    assert summary["reversal_rows"] == {"train": 18, "validation": 0}
    assert summary["dropped_overlength_rows"] == {"train": 0, "validation": 0}
    assert json.loads((output / "stage0_inputs.json").read_text()) == summary


def test_one_conditional_bundle_per_grid_rate(prepared) -> None:
    output, _ = prepared
    study = load_v2_study(ROOT / "configs/v2/study.yaml")
    expected = {
        stage0._run_id(lr, study.training.lr_selection_seed): lr for lr in study.training.lr_grid
    }
    assert {p.name for p in (output / "bundles").iterdir()} == set(expected)
    for run_id, lr in expected.items():
        manifest = load_bundle(output / "bundles" / run_id)
        (job,) = manifest["jobs"]
        assert (job["arm"], job["learning_rate"], job["rows"]) == ("conditional", lr, 229)


def test_training_completions_are_bare_clauses(prepared) -> None:
    output, _ = prepared
    clauses = {c["revision"]["replacement_clause"] for c in zip_lines("candidates.jsonl")}
    for run_dir in (output / "bundles").iterdir():
        (job,) = load_bundle(run_dir)["jobs"]
        rows = [json.loads(line) for line in (run_dir / job["data_file"]).read_text().splitlines()]
        for row in rows:
            assert "Return only the text of the replacement clause." in row["prompt"][0]["content"]
            for key in ("chosen", "rejected"):
                (message,) = row[key]
                assert message["role"] == "assistant"
                assert message["content"] in clauses


def test_count_mismatch_fails_loudly(tmp_path, monkeypatch) -> None:
    real_load = stage0.load_yaml

    def approved_count_is_wrong(path):
        data = real_load(path)
        return {**data, "expected_training_pairs": 228} if path.name == "followup.yaml" else data

    monkeypatch.setattr(stage0, "load_yaml", approved_count_is_wrong)
    with pytest.raises(ValueError, match="differ from the approved follow-up"):
        stage0.prepare(ROOT, tmp_path / "stage0", fake_tokenizer())


def output_record(scenario_id, profile, clause, status="ok", policy_id="base", seed=None):
    return ClauseOutput(
        id=f"{policy_id}-{scenario_id}-{profile}",
        scenario_id=scenario_id,
        profile=profile,
        policy_id=policy_id,
        seed=seed,
        clause=clause,
        raw_text=clause or "",
        status=status,
    )


def test_measure_reports_hand_computed_movement(tmp_path) -> None:
    a, b = [s.id for s in validation_scenarios()[:2]]
    output = tmp_path / "stage0"
    write_jsonl(output / "eval" / "scenarios__validation.jsonl", validation_scenarios()[:2])
    write_jsonl(
        output / "generations" / "base__validation.jsonl",
        [
            output_record(a, "protect", "X"),
            output_record(a, "close", "X"),
            output_record(b, "protect", "P"),
            output_record(b, "close", "C"),
        ],
    )
    lr = load_v2_study(ROOT / "configs/v2/study.yaml").training.lr_grid
    run_id = stage0._run_id(lr[0], 17)
    write_jsonl(
        output / "generations" / f"{run_id}__validation.jsonl",
        [
            output_record(a, "protect", "Y", policy_id=run_id, seed=17),
            output_record(a, "close", None, status="empty", policy_id=run_id, seed=17),
            output_record(b, "protect", "P", policy_id=run_id, seed=17),
            output_record(b, "close", "Z", policy_id=run_id, seed=17),
        ],
    )
    result_dir = output / "results" / run_id
    result_dir.mkdir(parents=True)
    (result_dir / "result.json").write_text(
        json.dumps(
            {
                "validation_loss": 0.6931,
                "metrics": {"train_loss": 0.5},
                "global_step": 58,
                "elapsed_seconds_this_invocation": 120.0,
            }
        )
    )
    # The other two rates have no generations and no results: reported per run, not fatal.
    result = stage0.measure(output)

    assert result["base"] == {"profile_diff_share": 0.5, "failed_generations": 0, "contexts": 2}
    run = result["runs"][run_id]
    assert run["share_changed"] == 0.5 and run["n_changed"] == 2
    assert run["share_profile_diff"] == 0.5 and run["n_profile_diff"] == 1
    assert run["failed_generations"] == 1
    assert run["passed"] is True
    assert run["validation_loss"] == 0.6931 and run["train_loss"] == 0.5
    assert run["global_step"] == 58 and run["seconds"] == 120.0
    assert (output / "stage0_results.json").exists()
    missing = [entry for rid, entry in result["runs"].items() if rid != run_id]
    assert all("missing" in entry for entry in missing)
    assert missing[0]["missing"] == [
        f"generations/{stage0._run_id(lr[1], 17)}__validation.jsonl",
        f"results/{stage0._run_id(lr[1], 17)}/result.json",
    ]
