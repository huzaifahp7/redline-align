import json
from pathlib import Path
from types import SimpleNamespace

import pytest

from redline_align.training.bundle import load_bundle
from redline_align.v2 import bundle as bundle_module
from redline_align.v2.bundle import export
from redline_align.v2.schemas import RunSpec

ROOT = Path(__file__).resolve().parents[2]
RUN = RunSpec(
    run_id="regime3_domain__conditional__seed17__lr5e-06",
    source="regime3_domain",
    arm="conditional",
    seed=17,
    learning_rate=5e-6,
    purpose="lr_selection",
)


@pytest.fixture(autouse=True)
def no_trl_length_check(monkeypatch):
    """Length checks need the pinned TRL; these tests cover the bundle format only."""
    monkeypatch.setattr(bundle_module, "validate_lengths", lambda rows, tokenizer, maximum: None)


def row(i: int, scenario: str = "scenario-1", prompt_profile: str = "protect") -> dict:
    return {
        "row_id": f"row-{i}",
        "pair_id": f"pair-{i}",
        "scenario_id": scenario,
        "label_profile": "protect",
        "is_reversal": False,
        "prompt_profile": prompt_profile,
        "prompt": [{"role": "user", "content": f"Negotiation context {i}."}],
        "chosen": [{"role": "assistant", "content": "Payment is due within 30 days."}],
        "rejected": [{"role": "assistant", "content": "Payment may be deferred."}],
    }


def tokenizer():
    return SimpleNamespace(
        backend_tokenizer=SimpleNamespace(to_str=lambda: '{"fake": true}'),
        chat_template="{{ messages }}",
    )


def export_run(output: Path, v2_study, *, run: RunSpec = RUN, rows=None, validation=None) -> dict:
    return export(
        ROOT,
        output,
        run,
        rows if rows is not None else [row(0), row(1)],
        validation if validation is not None else [row(2, "scenario-2")],
        v2_study,
        tokenizer(),
        variant="base",
        source_digest="source-digest",
    )


def test_export_round_trips_through_load_bundle(tmp_path, v2_study) -> None:
    output = tmp_path / "bundle"
    manifest = export_run(output, v2_study)
    assert load_bundle(output) == manifest
    assert manifest["study_interpretation"] == "v2"
    assert manifest["source_digest"] == "source-digest"
    assert {p.name for p in output.iterdir()} >= {
        f"{RUN.run_id}-train.jsonl",
        f"{RUN.run_id}-validation.jsonl",
        "training.json",
        "manifest.json",
    }


def test_single_job_carries_the_run_rate_and_seed(tmp_path, v2_study) -> None:
    output = tmp_path / "bundle"
    manifest = export_run(output, v2_study)
    (job,) = manifest["jobs"]
    assert job == {
        "run_id": RUN.run_id,
        "arm": "conditional",
        "seed": 17,
        "data_file": f"{RUN.run_id}-train.jsonl",
        "rows": 2,
        "validation_file": f"{RUN.run_id}-validation.jsonl",
        "validation_rows": 1,
        "learning_rate": 5e-6,
        "beta": 0.1,
        "source": "regime3_domain",
        "variant": "base",
    }
    settings = json.loads((output / "training.json").read_text())
    assert settings["learning_rate"] == 5e-6
    assert settings["beta"] == 0.1
    assert settings["seed_values"] == [17]


def test_a_run_beta_overrides_the_training_yaml_beta(tmp_path, v2_study) -> None:
    output = tmp_path / "bundle"
    run = RUN.model_copy(update={"beta": 0.03})
    manifest = export_run(output, v2_study, run=run)
    assert manifest["jobs"][0]["beta"] == 0.03
    assert json.loads((output / "training.json").read_text())["beta"] == 0.03


def test_refuses_a_run_without_a_learning_rate(tmp_path, v2_study) -> None:
    run = RUN.model_copy(update={"learning_rate": None})
    with pytest.raises(ValueError, match="no learning rate"):
        export_run(tmp_path / "bundle", v2_study, run=run)


def test_refuses_a_non_empty_output_directory(tmp_path, v2_study) -> None:
    output = tmp_path / "bundle"
    output.mkdir()
    (output / "stale.txt").write_text("old")
    with pytest.raises(ValueError, match="empty bundle directory"):
        export_run(output, v2_study)


def test_refuses_zero_training_rows_without_writing(tmp_path, v2_study) -> None:
    output = tmp_path / "bundle"
    with pytest.raises(ValueError, match="at least one training row"):
        export_run(output, v2_study, rows=[])
    assert not output.exists()


def test_refuses_empty_validation_rows_without_writing(tmp_path, v2_study) -> None:
    output = tmp_path / "bundle"
    with pytest.raises(ValueError, match="validation rows"):
        export_run(output, v2_study, validation=[])
    assert not output.exists()


def test_refuses_scenarios_shared_by_train_and_validation(tmp_path, v2_study) -> None:
    with pytest.raises(ValueError, match="share scenarios"):
        export_run(tmp_path / "bundle", v2_study, validation=[row(2)])


def test_refuses_training_rows_that_do_not_show_the_run_arm(tmp_path, v2_study) -> None:
    pooled = RUN.model_copy(update={"arm": "pooled", "run_id": "pooled-run"})
    with pytest.raises(ValueError, match="'pooled' arm"):
        export_run(tmp_path / "bundle", v2_study, run=pooled)


def test_refuses_rows_failing_the_length_check(tmp_path, v2_study, monkeypatch) -> None:
    def too_long(rows, tokenizer, maximum):
        raise ValueError("Empty/overlength frozen pair")

    monkeypatch.setattr(bundle_module, "validate_lengths", too_long)
    output = tmp_path / "bundle"
    with pytest.raises(ValueError, match="overlength"):
        export_run(output, v2_study)
    assert not output.exists()
