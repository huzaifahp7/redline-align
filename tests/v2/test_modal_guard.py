import sys
import types
from pathlib import Path

import pytest

from redline_align.config import load_yaml
from redline_align.v2 import modal_guard
from redline_align.v2.modal_guard import WrongWorkspace

ROOT = Path(__file__).resolve().parents[2]


def config(**changes):
    return {**load_yaml(ROOT / "configs/v2/modal.yaml"), "gpu_budget_usd": 50, **changes}


class FakeWorkspace:
    def __init__(self, name):
        self._name = name

    def hydrate(self):
        return self

    @property
    def name(self):
        return self._name


def fake_modal(monkeypatch, *, name=None, error=None):
    """Install a fake `modal` whose Workspace lookup returns `name` or raises `error`."""

    def from_context(**_):
        if error is not None:
            raise error
        return FakeWorkspace(name)

    module = types.ModuleType("modal")
    module.Workspace = types.SimpleNamespace(from_context=from_context)
    monkeypatch.setitem(sys.modules, "modal", module)


def test_azq_passes():
    assert modal_guard.require_workspace("azq-64607", config()) == "azq-64607"


@pytest.mark.parametrize("name", ["cs312", " CS312 ", "Cs312\n", "cs312-f26", "cs312-other"])
def test_cs312_refused(name):
    with pytest.raises(WrongWorkspace):
        modal_guard.require_workspace(name, config())


def test_cs312_refused_even_when_the_config_lists_no_forbidden_names():
    with pytest.raises(WrongWorkspace, match="forbidden"):
        modal_guard.require_workspace("cs312-f26", config(forbidden_workspaces=[]))


@pytest.mark.parametrize("workspace", ["cs312", "cs312-f26", " CS312-F26"])
def test_cs312_listed_as_workspace_is_config_error(workspace):
    with pytest.raises(ValueError, match="forbidden"):
        modal_guard.require_workspace("azq-64607", config(workspace=workspace))


def test_config_workspace_with_cs312_prefix_refused_without_forbidden_list():
    with pytest.raises(ValueError, match="forbidden"):
        modal_guard.require_workspace("cs312x", config(workspace="cs312x", forbidden_workspaces=[]))


def test_real_config_names_the_azq_server_workspace():
    real = load_yaml(ROOT / "configs/v2/modal.yaml")
    assert real["workspace"] == "azq-64607"
    assert {"cs312", "cs312-f26"} <= set(real["forbidden_workspaces"])
    assert modal_guard.require_workspace("azq-64607", real) == "azq-64607"


@pytest.mark.parametrize("name", ["AZQ-other", "azq2", "default", "azq"])
def test_other_workspace_refused(name):
    with pytest.raises(WrongWorkspace, match="requires 'azq-64607'"):
        modal_guard.require_workspace(name, config())


@pytest.mark.parametrize("name", [None, "", "   "])
def test_unknown_workspace_refused(name):
    with pytest.raises(WrongWorkspace, match="could not determine"):
        modal_guard.require_workspace(name, config())


def test_config_without_workspace_is_config_error():
    with pytest.raises(ValueError):
        modal_guard.require_workspace("azq-64607", config(workspace=None))


def test_null_budget_refused():
    with pytest.raises(ValueError, match="gpu_budget_usd"):
        modal_guard.require_budget(config(gpu_budget_usd=None))


def test_check_launch_needs_budget_before_probing(monkeypatch):
    def probe():
        raise AssertionError("workspace probed before budget check")

    monkeypatch.setattr(modal_guard, "active_workspace", probe)
    with pytest.raises(ValueError, match="gpu_budget_usd"):
        modal_guard.check_launch(config(gpu_budget_usd=None))


def test_active_workspace_is_the_server_name(monkeypatch):
    fake_modal(monkeypatch, name="azq-64607\n")
    assert modal_guard.active_workspace() == "azq-64607"


@pytest.mark.parametrize("error", [RuntimeError("no credentials"), AttributeError("Workspace")])
def test_active_workspace_none_when_lookup_raises(monkeypatch, error):
    fake_modal(monkeypatch, error=error)
    assert modal_guard.active_workspace() is None


def test_active_workspace_none_when_modal_has_no_workspace(monkeypatch):
    monkeypatch.setitem(sys.modules, "modal", types.ModuleType("modal"))
    assert modal_guard.active_workspace() is None


@pytest.mark.parametrize("name", [None, "", "  "])
def test_active_workspace_none_when_server_name_empty(monkeypatch, name):
    fake_modal(monkeypatch, name=name)
    assert modal_guard.active_workspace() is None


def test_check_launch_passes_only_for_server_azq(monkeypatch):
    fake_modal(monkeypatch, name="azq-64607")
    assert modal_guard.check_launch(config()) == "azq-64607"


@pytest.mark.parametrize("name", ["cs312", "cs312-f26", None, "AZQ-other", "azq"])
def test_check_launch_refuses_other_server_workspaces(monkeypatch, name):
    fake_modal(monkeypatch, name=name)
    with pytest.raises(WrongWorkspace):
        modal_guard.check_launch(config())


def test_profile_name_is_not_consulted(monkeypatch):
    import subprocess

    def run(*args, **kwargs):
        raise AssertionError("the profile CLI must not be used to name the workspace")

    monkeypatch.setattr(subprocess, "run", run)
    fake_modal(monkeypatch, error=RuntimeError("no credentials"))
    assert modal_guard.active_workspace() is None
