import json
import sys
import types
from decimal import Decimal
from pathlib import Path

import pytest
import yaml

from redline_align.config import load_yaml
from redline_align.v2 import policy
from redline_align.v2.modal_guard import WrongWorkspace

ROOT = Path(__file__).resolve().parents[2]
LAUNCHER = ROOT / "scripts/v2_modal.py"
REAL_CONFIG = ROOT / "configs/v2/modal.yaml"
CONFIG_LINE = 'CONFIG_PATH = ROOT / "configs/v2/modal.yaml"'
WS = "azq-64607"


class FakeModal:
    """A stand-in `modal` module that records every App, Volume and image call."""

    def __init__(self, *, local, name=None, files=None):
        self.local = local
        self.name = name
        self.calls = []
        self.files = files or {}

    def install(self, monkeypatch):
        module = types.ModuleType("modal")
        module.is_local = lambda: self.local
        module.App = self._app
        module.Volume = types.SimpleNamespace(from_name=self._volume)
        module.Image = types.SimpleNamespace(from_registry=self._image)
        module.Workspace = types.SimpleNamespace(from_context=self._workspace)
        module.exception = types.SimpleNamespace(NotFoundError=LookupError)
        monkeypatch.setitem(sys.modules, "modal", module)

    def _app(self, name):
        self.calls.append(("App", name))
        return types.SimpleNamespace(
            function=lambda **_: lambda func: func,
            local_entrypoint=lambda **_: lambda func: func,
        )

    def _volume(self, name, **_):
        self.calls.append(("Volume.from_name", name))
        return types.SimpleNamespace(read_file=self._read_file)

    def _read_file(self, path):
        if path not in self.files:
            raise FileNotFoundError(path)
        yield self.files[path]

    def _image(self, *_):
        self.calls.append(("Image.from_registry",))
        return _Chain()

    def _workspace(self, **_):
        self.calls.append(("Workspace.from_context",))
        return types.SimpleNamespace(hydrate=lambda: None, name=self.name)


class _Chain:
    """Any method call returns the same chain, enough for an image definition."""

    def __getattr__(self, _):
        return lambda *_, **__: self


def config_file(tmp_path, **changes):
    path = tmp_path / "modal.yaml"
    path.write_text(yaml.safe_dump({**load_yaml(REAL_CONFIG), **changes}))
    return path


def load_launcher(config_path):
    """Execute scripts/v2_modal.py with its config path redirected to config_path."""

    source = LAUNCHER.read_text()
    assert source.count(CONFIG_LINE) == 1
    source = source.replace(CONFIG_LINE, f"CONFIG_PATH = Path({str(config_path)!r})")
    namespace = {"__file__": str(LAUNCHER), "__name__": "v2_modal_under_test"}
    exec(compile(source, str(LAUNCHER), "exec"), namespace)
    return namespace


def record_for(*runs):
    return {"runs": {run: f"bundles/{run}" for run in runs}}


def test_wrong_workspace_refused_before_any_modal_object(monkeypatch, tmp_path):
    fake = FakeModal(local=True, name="cs312-f26")
    fake.install(monkeypatch)
    with pytest.raises(WrongWorkspace):
        load_launcher(config_file(tmp_path))
    assert [call[0] for call in fake.calls] == ["Workspace.from_context"]


def test_null_budget_refused_before_any_modal_object(monkeypatch, tmp_path):
    fake = FakeModal(local=True, name=WS)
    fake.install(monkeypatch)
    with pytest.raises(ValueError, match="gpu_budget_usd"):
        load_launcher(config_file(tmp_path, gpu_budget_usd=None))
    assert fake.calls == []


def test_azq_with_budget_builds_the_app(monkeypatch, tmp_path):
    fake = FakeModal(local=True, name=WS)
    fake.install(monkeypatch)
    namespace = load_launcher(config_file(tmp_path))
    assert namespace["WORKSPACE"] == WS
    assert ("App", "redline-align-v2") in fake.calls


def test_container_import_in_other_workspace_creates_nothing(monkeypatch):
    fake = FakeModal(local=False, name="cs312-f26")
    fake.install(monkeypatch)
    monkeypatch.setenv("REDLINE_MODAL_CONFIG", json.dumps(load_yaml(REAL_CONFIG)))
    with pytest.raises(WrongWorkspace):
        load_launcher(REAL_CONFIG)
    assert [call[0] for call in fake.calls] == ["Workspace.from_context"]


def test_container_verify_refuses_when_lookup_returns_none(monkeypatch):
    fake = FakeModal(local=False, name=WS)
    fake.install(monkeypatch)
    monkeypatch.setenv("REDLINE_MODAL_CONFIG", json.dumps(load_yaml(REAL_CONFIG)))
    namespace = load_launcher(REAL_CONFIG)
    fake.name = None
    with pytest.raises(WrongWorkspace):
        namespace["verify_workspace"]()


def test_container_passes_only_for_server_azq(monkeypatch):
    fake = FakeModal(local=False, name=WS)
    fake.install(monkeypatch)
    monkeypatch.setenv("REDLINE_MODAL_CONFIG", json.dumps(load_yaml(REAL_CONFIG)))
    namespace = load_launcher(REAL_CONFIG)
    assert namespace["verify_workspace"]() == WS


def test_stage_is_required_with_no_default(monkeypatch, tmp_path):
    import inspect

    fake = FakeModal(local=True, name=WS)
    fake.install(monkeypatch)
    namespace = load_launcher(config_file(tmp_path))
    parameter = inspect.signature(namespace["main"]).parameters["stage"]
    assert parameter.default is inspect.Parameter.empty


def test_unknown_stage_is_refused_and_lists_the_stages(monkeypatch, tmp_path):
    fake = FakeModal(local=True, name=WS)
    fake.install(monkeypatch)
    namespace = load_launcher(config_file(tmp_path))
    with pytest.raises(ValueError, match="fetch, billing"):
        namespace["main"]("launch-everything")


def test_policy_commands_parse_with_the_real_parser_and_carry_the_root(monkeypatch, tmp_path):
    fake = FakeModal(local=True, name=WS)
    fake.install(monkeypatch)
    namespace = load_launcher(config_file(tmp_path))
    bundle, adapter = Path("/opt/x/bundles/run-a"), Path("/results/in/run-a/work/adapter")
    scenarios, rows = Path("/opt/x/scenarios.jsonl"), Path("/opt/x/rows.jsonl")

    generate = namespace["policy_generate_args"](
        "run-a", bundle, adapter, scenarios, Path("/out/clauses.jsonl")
    )
    parsed = policy.build_parser().parse_args(generate)
    assert parsed.root == Path("/opt/redline-align")
    assert parsed.policy_id == "run-a"
    assert parsed.adapter == adapter
    assert parsed.profiles == ["protect", "close"]

    base = namespace["policy_generate_args"]("base", bundle, None, scenarios, Path("/o.jsonl"))
    parsed = policy.build_parser().parse_args(base)
    assert (parsed.policy_id, parsed.adapter, parsed.root) == (
        "base",
        None,
        Path("/opt/redline-align"),
    )
    policy._check_policy_id(parsed.policy_id, parsed.adapter)

    rewards = namespace["policy_rewards_args"]("run-a", bundle, adapter, rows, Path("/o.jsonl"))
    parsed = policy.build_parser().parse_args(rewards)
    assert parsed.root == Path("/opt/redline-align")
    assert parsed.policy_id == "run-a"
    assert parsed.rows == rows


def test_task_paths_and_fetch_plan_share_one_layout(monkeypatch, tmp_path):
    fake = FakeModal(local=True, name=WS)
    fake.install(monkeypatch)
    namespace = load_launcher(config_file(tmp_path))
    task_dir = namespace["task_dir"]
    assert task_dir("in", "run-a", "train") == "in/run-a"
    assert task_dir("in", "run-a", "generate", "test") == "in/run-a/generation-test"
    assert task_dir("in", "smoke", "smoke") == "in/smoke"

    plan = dict(namespace["fetch_plan"]("in", "run-a", "test", tmp_path))
    out = tmp_path
    assert plan["/in/run-a/work/result.json"] == out / "results/run-a/result.json"
    assert plan["/in/run-a/generation-test/work/clauses.jsonl"] == (
        out / "generations/run-a__test.jsonl"
    )
    assert plan["/in/run-a/generation-test/work/rewards.jsonl"] == out / "rewards/run-a.jsonl"
    assert not any("adapter" in remote or "checkpoint" in remote for remote in plan)


def test_fetch_plan_has_no_rewards_for_validation_or_base(monkeypatch, tmp_path):
    fake = FakeModal(local=True, name=WS)
    fake.install(monkeypatch)
    namespace = load_launcher(config_file(tmp_path))
    validation = [r for r, _ in namespace["fetch_plan"]("in", "run-a", "validation", tmp_path)]
    assert not any("rewards" in remote for remote in validation)
    base = [r for r, _ in namespace["fetch_plan"]("in", "base", "test", tmp_path)]
    assert base == [
        "/in/base/generation-test/work/clauses.jsonl",
        "/in/base/generation-test/execution.log",
    ]


def test_fetch_copies_present_files_and_reports_missing_ones(monkeypatch, tmp_path):
    fake = FakeModal(local=True, name=WS)
    fake.files = {
        "/in/run-a/work/result.json": b'{"validation_loss": 0.5}',
        "/in/run-a/generation-validation/work/clauses.jsonl": b"{}\n",
    }
    fake.install(monkeypatch)
    namespace = load_launcher(config_file(tmp_path))
    report = namespace["fetch_runs"]("in", ["run-a"], "validation", tmp_path / "out")
    assert (tmp_path / "out/results/run-a/result.json").read_bytes() == b'{"validation_loss": 0.5}'
    assert (tmp_path / "out/generations/run-a__validation.jsonl").read_text() == "{}\n"
    assert "/in/run-a/work/trainer_state.json" in report["missing"]
    assert str(tmp_path / "out/results/run-a/result.json") in report["fetched"]
    assert not any("adapter" in path for path in report["fetched"])


def test_train_summary_reads_the_numbers_execute_returns(monkeypatch, tmp_path):
    fake = FakeModal(local=True, name=WS)
    fake.install(monkeypatch)
    namespace = load_launcher(config_file(tmp_path))
    (tmp_path / "result.json").write_text(
        json.dumps(
            {
                "metrics": {"train_loss": 0.7},
                "global_step": 40,
                "elapsed_seconds_this_invocation": 1234.5,
                "validation_loss": 0.6,
                "peak_cuda_memory_bytes": 99,
            }
        )
    )
    assert namespace["train_summary"](tmp_path) == {
        "training_loss": 0.7,
        "global_step": 40,
        "training_seconds": 1234.5,
        "validation_loss": 0.6,
        "peak_cuda_memory_bytes": 99,
    }


def test_billing_reports_the_summary_and_prints_errors(monkeypatch, tmp_path):
    from datetime import UTC, datetime

    fake = FakeModal(local=True, name=WS)
    fake.install(monkeypatch)
    summary = types.SimpleNamespace(
        start=datetime(2026, 12, 1, tzinfo=UTC),
        end=datetime(2027, 1, 1, tzinfo=UTC),
        metered_cost=Decimal("12.50"),
        billed_cost=Decimal("12.00"),
        metered_cost_breakdown={"gpu": Decimal("12.50")},
        adjustments={"credit": Decimal("-0.50")},
    )
    workspace = types.SimpleNamespace(billing=types.SimpleNamespace(summary=lambda: summary))
    namespace = load_launcher(config_file(tmp_path))
    sys.modules["modal"].Workspace = types.SimpleNamespace(from_context=lambda **_: workspace)
    report = namespace["billing_report"]()
    assert report["metered_cost_usd"] == "12.50"
    assert report["billed_cost_usd"] == "12.00"
    assert report["workspace"] == WS

    def broken():
        raise RuntimeError("no billing access")

    sys.modules["modal"].Workspace = types.SimpleNamespace(from_context=lambda **_: broken())
    assert namespace["billing_report"]() == {
        "workspace": WS,
        "error": "RuntimeError: no billing access",
    }


def test_generate_targets_need_rows_only_for_test(monkeypatch, tmp_path):
    fake = FakeModal(local=True, name=WS)
    fake.install(monkeypatch)
    namespace = load_launcher(config_file(tmp_path))
    plan = namespace["plan_targets"]
    record = record_for("run-a", "run-b")
    assert plan("generate", ["run-a", "base"], "validation", "s.jsonl", "", record) == [
        "run-a",
        "base",
    ]
    with pytest.raises(ValueError, match="only for --split test"):
        plan("generate", ["run-a"], "validation", "s.jsonl", "rows.jsonl", record)
    with pytest.raises(ValueError, match="needs --rows"):
        plan("generate", ["run-a"], "test", "s.jsonl", "", record)
    assert plan("generate", ["base"], "test", "s.jsonl", "", record) == ["base"]


def test_dispatch_larger_than_max_containers_is_refused(monkeypatch, tmp_path):
    fake = FakeModal(local=True, name=WS)
    fake.install(monkeypatch)
    namespace = load_launcher(config_file(tmp_path))
    runs = [f"run-{i}" for i in range(namespace["CONFIG"]["max_containers"] + 1)]
    record = record_for(*runs)
    with pytest.raises(ValueError, match="in batches"):
        namespace["plan_targets"]("train", runs, "", "", "", record)
    batch = runs[: namespace["CONFIG"]["max_containers"]]
    assert namespace["plan_targets"]("train", batch, "", "", "", record) == batch


def test_smoke_targets_one_task(monkeypatch, tmp_path):
    fake = FakeModal(local=True, name=WS)
    fake.install(monkeypatch)
    namespace = load_launcher(config_file(tmp_path))
    assert namespace["plan_targets"]("smoke", [], "", "", "", record_for("run-a")) == ["smoke"]


def test_retry_plan_adds_a_new_key_and_refuses_completed_or_unreserved(monkeypatch, tmp_path):
    FakeModal(local=True, name=WS).install(monkeypatch)
    plan_retry = load_launcher(config_file(tmp_path))["plan_retry"]
    key = "in/train/-/run"
    ledger = {key: {"status": "failed_or_unknown", "reserved_usd": 2.4}}
    assert plan_retry(ledger, {"run": key}) == {"run": (key + "#retry1", 1)}
    ledger[key + "#retry1"] = {"status": "failed_or_unknown", "reserved_usd": 2.4}
    assert plan_retry(ledger, {"run": key}) == {"run": (key + "#retry2", 2)}
    ledger[key + "#retry1"]["status"] = "completed"
    with pytest.raises(ValueError, match="not failed"):
        plan_retry(ledger, {"run": key})
    with pytest.raises(ValueError, match="no earlier reservation"):
        plan_retry({}, {"run": key})


def test_move_attempt_copies_file_by_file_then_removes_and_keeps_earlier_folders(
    monkeypatch, tmp_path
):
    fake = FakeModal(local=True, name=WS)
    fake.install(monkeypatch)
    sys.modules["modal"].volume = types.SimpleNamespace(
        FileEntryType=types.SimpleNamespace(FILE="file", DIRECTORY="dir")
    )
    move_attempt = load_launcher(config_file(tmp_path))["move_attempt"]
    calls = []
    top = ["attempt.json", "work", "preempted-1", "generation-validation"]
    tree = {
        "/in/run": [types.SimpleNamespace(path=f"in/run/{n}", type="x") for n in top],
        "/in/run/attempt.json": [types.SimpleNamespace(path="in/run/attempt.json", type="file")],
        "/in/run/work": [
            types.SimpleNamespace(path="in/run/work/adapter", type="dir"),
            types.SimpleNamespace(path="in/run/work/adapter/model.bin", type="file"),
        ],
    }
    vol = types.SimpleNamespace(
        listdir=lambda path, recursive=False: tree[path],
        copy_files=lambda src, dst: calls.append(("copy", tuple(src), dst)),
        remove_file=lambda path, recursive: calls.append(("rm", path)),
    )
    assert move_attempt(vol, "in/run", 2) == ["attempt.json", "work"]
    assert calls == [
        ("copy", ("/in/run/attempt.json",), "/in/run/preempted-2"),
        ("copy", ("/in/run/work/adapter/model.bin",), "/in/run/preempted-2/work/adapter"),
        ("rm", "/in/run/attempt.json"),
        ("rm", "/in/run/work"),
    ]
