import importlib
import inspect
import json
from pathlib import Path

from redline_align.artifacts import write_json
from redline_align.v2 import cli

ROOT = Path(__file__).resolve().parents[2]


def test_paid_step_refuses_without_the_paid_flag(tmp_path, capsys):
    code = cli.main(["judge_test", "--root", str(ROOT), "--output", str(tmp_path)])
    out = json.loads(capsys.readouterr().out)
    assert code == 2
    assert out["step"] == "judge_test"
    assert out["paid"] is True
    assert "--paid" in out["message"]
    assert not (tmp_path / "budget.sqlite3").exists()  # no store was built


def test_offline_step_dispatches_and_prints_its_result(tmp_path, capsys):
    write_json(tmp_path / "stage_gate.json", {"passed": True, "run_id": "r"})
    code = cli.main(["stage_gate", "--root", str(ROOT), "--output", str(tmp_path)])
    out = json.loads(capsys.readouterr().out)
    assert code == 0
    assert out["step"] == "stage_gate"
    assert out["result"] == {"passed": True, "run_id": "r"}


def test_a_missing_required_option_is_reported(tmp_path, capsys):
    code = cli.main(["manipulation", "--root", str(ROOT), "--output", str(tmp_path)])
    assert code == 2
    assert "--run-id" in capsys.readouterr().err


def test_a_step_missing_from_its_module_is_reported(monkeypatch):
    monkeypatch.setitem(cli.STEPS, "score", ("evaluate", []))
    monkeypatch.setattr(cli.importlib, "import_module", lambda name: object())
    try:
        cli._step("score")
    except RuntimeError as exc:
        assert "renamed or removed" in str(exc)
    else:
        raise AssertionError("expected RuntimeError")


# Public functions that the pipeline calls itself: run helpers and loaders, not CLI steps.
HELPERS = {
    ("pipeline", name)
    for name in (
        "check_fingerprint",
        "load_scenarios",
        "load_splits",
        "load_menu",
        "load_assessments",
        "load_rankings",
        "aggregated",
        "shown_sets",
        "compute_labels",
    )
} | {
    ("collect", name)
    for name in (
        "request_seed",
        "request_ok",
        "write_failures",
        "stored",
        "merge_records",
        "coverage_slots",
        "ranking_reply",
        "collect_assessments",
        "collect_rankings",
    )
}


def _public(module_name: str) -> dict:
    """Public functions defined in one v2 module, by name."""
    module = importlib.import_module(f"redline_align.v2.{module_name}")
    return {
        name: fn
        for name, fn in vars(module).items()
        if (inspect.isfunction(fn) or hasattr(fn, "cache_info"))  # functools.cache wrappers too
        and fn.__module__ == module.__name__
        and not name.startswith("_")
    }


def test_every_public_step_is_a_cli_step_and_every_argument_can_be_supplied():
    for module_name in ("pipeline", "evaluate", "collect"):
        for name, fn in _public(module_name).items():
            if (module_name, name) in HELPERS:
                continue
            assert cli.STEPS.get(name, (None,))[0] == module_name, f"{name} is not a CLI step"
            assert cli._step(name) is fn
            options = set(cli.STEPS[name][1])
            required = {
                p
                for p, param in inspect.signature(fn).parameters.items()
                if param.default is inspect.Parameter.empty and p not in cli.CONTEXT
            }
            assert required <= options, f"{name} needs {required - options} from the command line"
    stale = {(m, n) for m, n in HELPERS if n not in _public(m)}
    assert not stale, f"helpers no longer defined: {stale}"


def test_collection_steps_are_paid_and_refuse_without_the_flag(tmp_path, capsys):
    for step in ("collect_scenarios", "collect_menu"):
        assert cli.main([step, "--root", str(ROOT), "--output", str(tmp_path)]) == 2
        assert json.loads(capsys.readouterr().out)["paid"] is True


def test_no_seed_store_drops_seed_only_for_listed_roles(tmp_path):
    from redline_align.v2.cli import NoSeedRequestStore

    calls = []

    class Client:
        def complete_json(self, *, model, messages, request_id, parameters):
            calls.append((model, dict(parameters)))
            return {"content": {"verdict": "A", "evidence": "e"}, "usage": {}}

    from redline_align.schemas import Record, Text

    class Reply(Record):
        verdict: Text
        evidence: Text

    models = {"roles": {"evaluation_judge": "m-eval", "training_judge": "m-train"}}
    config = {
        "parameters": {"evaluation_judge": {"max_tokens": 8}, "training_judge": {"max_tokens": 8}}
    }
    store = NoSeedRequestStore(tmp_path, Client(), models, config)
    store.no_seed = {"evaluation_judge"}
    first = store.request("r1", "evaluation_judge", Reply, "p", {}, 123)
    store.request("r2", "training_judge", Reply, "p", {}, 456)
    assert "seed" not in calls[0][1] and calls[1][1]["seed"] == 456
    assert first["provenance"]["seed"] is None
