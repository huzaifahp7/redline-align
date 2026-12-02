import json
import re
import runpy
import shutil

import httpx
import pytest
import yaml

from redline_align.budget import BudgetExceeded, RequestBudget
from redline_align.config import load_yaml
from redline_align.pilot import PilotConfig, pilot_plan, run_pilot
from redline_align.providers import OpenRouterClient


def prices():
    return {"fixture/model": {"prompt": 1.0, "completion": 10.0}}


def payload():
    return {
        "model": "fixture/model",
        "messages": [{"role": "user", "content": "hello"}],
        "max_tokens": 100,
    }


def test_budget_persists_unknown_costs_and_rejects_dispatch(tmp_path):
    path = tmp_path / "budget.sqlite3"
    budget = RequestBudget(path, limit_usd=0.004, max_attempts=10, prices=prices())
    budget.reserve("first", payload())
    budget.reconcile("first", None, status="timeout")
    reopened = RequestBudget(path, limit_usd=0.004, max_attempts=10, prices=prices())
    with pytest.raises(BudgetExceeded):
        reopened.reserve("second", payload())
    assert reopened.summary()["http_attempts"] == 1
    assert reopened.summary()["unsettled_attempts"] == 1


def test_budget_uses_actual_cost_and_never_exceeds_request_limit(tmp_path):
    budget = RequestBudget(
        tmp_path / "budget.sqlite3", limit_usd=0.01, max_attempts=1, prices=prices()
    )
    budget.reserve("first", payload())
    budget.reconcile("first", {"usage": {"cost": 0.0001}}, status="ok")
    assert budget.summary()["reported_cost_usd"] == 0.0001
    with pytest.raises(BudgetExceeded):
        budget.reserve("second", payload())
    with pytest.raises(BudgetExceeded):
        budget.reserve("first", payload())


def test_budget_limits_cannot_silently_change_on_resume(tmp_path):
    path = tmp_path / "budget.sqlite3"
    RequestBudget(path, limit_usd=1, max_attempts=10, prices=prices())
    with pytest.raises(ValueError, match="settings changed"):
        RequestBudget(path, limit_usd=2, max_attempts=10, prices=prices())


def test_pilot_plan_has_no_side_effects(root):
    plan = pilot_plan(PilotConfig.model_validate(load_yaml(root / "configs/pilot.yaml")))
    assert plan["logical_requests"] == 168
    assert plan["assessment_requests"] == 96
    assert plan["study_data"] is False


def fake_client_factory(
    corpus, models, monkeypatch, *, malformed=False, reject_scenarios=False, audit_http_402=False
):
    monkeypatch.setenv("OPENROUTER_API_KEY", "fixture-only-secret")
    calls = []

    def handler(request):
        if request.url.path.endswith("/models"):
            return httpx.Response(
                200,
                json={
                    "data": [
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
                        for model in set(models["roles"].values())
                    ]
                },
            )
        if request.url.path.endswith("/key"):
            return httpx.Response(200, json={"data": {}})
        body = json.loads(request.content)
        calls.append(body)
        assert "max_price" in body["provider"]
        text = body["messages"][0]["content"]
        if text.startswith("Construct"):
            family = re.search(r"issue family\s+(\w+)", text)[1]
            row = next(s for s in corpus[0] if s.issue_family == family)
            content = row.model_dump(exclude={"id", "transaction_id", "duplicate_group"})
        elif text.startswith("Check"):
            if audit_http_402:
                return httpx.Response(402, json={"error": {"code": 402, "message": "Fixture"}})
            content = {
                "coherent": not reject_scenarios,
                "in_scope": True,
                "feasible": True,
                "concerns": ["Conflicting mandatory instructions"] if reject_scenarios else [],
            }
        elif text.startswith("Propose"):
            content = {
                "replacement_clause": f"Fixture clause with request seed {body['seed']}.",
                "rationale": "Fixture",
            }
        else:
            content = corpus[2][0].model_dump(exclude={"id", "candidate_id", "provenance"})
            if malformed:
                content["scores"]["client_protection"] = 7
        return httpx.Response(
            200,
            json={
                "id": f"response-{len(calls)}",
                "model": body["model"],
                "provider": "fixture",
                "choices": [{"finish_reason": "stop", "message": {"content": json.dumps(content)}}],
                "usage": {"cost": 0.0001, "prompt_tokens": 100, "completion_tokens": 100},
            },
        )

    def factory(**kwargs):
        return OpenRouterClient(**kwargs, transport=httpx.MockTransport(handler))

    return factory, calls


def pilot_root(root, tmp_path):
    for name in ("configs", "prompts", "src"):
        shutil.copytree(root / name, tmp_path / name)
    for name in ("pyproject.toml", "uv.lock"):
        shutil.copy2(root / name, tmp_path / name)
    config = load_yaml(tmp_path / "configs/pilot.yaml")
    config["coverage"] = config["coverage"][::3]
    path = tmp_path / "configs/pilot.yaml"
    path.write_text(yaml.safe_dump(config))
    return path


def test_live_pipeline_contract_and_resume_make_no_duplicate_calls(
    root, tmp_path, corpus, monkeypatch
):
    config_path = pilot_root(root, tmp_path)
    models = load_yaml(tmp_path / "configs/models.yaml")
    factory, calls = fake_client_factory(corpus, models, monkeypatch)
    output = tmp_path / "runs/pilot"
    first = run_pilot(tmp_path, output, config_path, stop_after="scenarios", client_factory=factory)
    assert first["scenarios"] == 4
    assert len(calls) == 4
    candidate_stage = run_pilot(
        tmp_path, output, config_path, stop_after="candidates", client_factory=factory
    )
    assert candidate_stage["first_pass_assessments"] == 0
    assert len(calls) == 24
    packet_path = output / "blinded_review/packet.json"
    assert len(json.loads(packet_path.read_text())["items"]) == 4
    packet_before_scoring = packet_path.read_bytes()
    completed = run_pilot(tmp_path, output, config_path, client_factory=factory)
    assert len(calls) == 56
    assert completed["ready_for_human_review"] is True
    assert completed["budget"]["http_attempts"] == 56
    assert completed["calibration_preview"]["interpretation"] == "pilot_diagnostic_only"
    repeated = run_pilot(tmp_path, output, config_path, client_factory=factory)
    assert len(calls) == 56
    assert repeated["budget"] == completed["budget"]
    assert packet_path.read_bytes() == packet_before_scoring
    state = json.loads((output / "tasks.json").read_text())
    ids = [item["provenance"]["request_id"] for item in state.values()]
    assert len(set(ids)) == 56
    for path in output.rglob("*.json"):
        assert "fixture-only-secret" not in path.read_text()
    lock_path = tmp_path / "uv.lock"
    original_lock = lock_path.read_text()
    lock_path.write_text(original_lock + "\n# Changed environment lock\n")
    with pytest.raises(ValueError, match="changed"):
        run_pilot(tmp_path, output, config_path, client_factory=factory)
    lock_path.write_text(original_lock)
    (tmp_path / "prompts/score.jinja").write_text("Changed scoring prompt")
    with pytest.raises(ValueError, match="changed"):
        run_pilot(tmp_path, output, config_path, client_factory=factory)


def test_schema_failures_are_retained_and_not_used_as_validity_labels(
    root, tmp_path, corpus, monkeypatch
):
    config_path = pilot_root(root, tmp_path)
    models = load_yaml(tmp_path / "configs/models.yaml")
    factory, calls = fake_client_factory(corpus, models, monkeypatch, malformed=True)
    report = run_pilot(tmp_path, tmp_path / "runs/pilot", config_path, client_factory=factory)
    assert report["execution_status"] == "incomplete"
    assert report["request_statuses"]["schema_error"] == 32
    assert report["first_pass_assessments"] == 0
    assert report["first_pass_valid_fraction_of_assessed"] is None
    assert report["ready_for_human_review"] is False
    assert len(calls) == 56


def test_rejected_scenarios_cannot_generate_candidate_or_scoring_requests(
    root, tmp_path, corpus, monkeypatch
):
    config_path = pilot_root(root, tmp_path)
    models = load_yaml(tmp_path / "configs/models.yaml")
    factory, calls = fake_client_factory(corpus, models, monkeypatch, reject_scenarios=True)
    report = run_pilot(tmp_path, tmp_path / "runs/pilot", config_path, client_factory=factory)
    assert len(calls) == 8
    assert report["scenario_audits"]["accepted"] == 0
    assert report["candidates"] == 0
    assert report["request_statuses"]["skipped_missing_parent"] == 48
    assert report["execution_status"] == "incomplete"
    state = json.loads((tmp_path / "runs/pilot/tasks.json").read_text())
    assert sum(item["status"] == "skipped_missing_parent" for item in state.values()) == 48
    replay = run_pilot(tmp_path, tmp_path / "runs/pilot", config_path, client_factory=factory)
    assert replay == report
    assert len(calls) == 8


def test_concurrent_budget_reservations_do_not_overdispatch(tmp_path):
    from concurrent.futures import ThreadPoolExecutor

    budget = RequestBudget(
        tmp_path / "budget.sqlite3", limit_usd=1, max_attempts=1, prices=prices()
    )

    def reserve(i):
        try:
            budget.reserve(str(i), payload())
            return True
        except BudgetExceeded:
            return False

    with ThreadPoolExecutor(max_workers=4) as pool:
        assert sum(pool.map(reserve, range(8))) == 1
    assert budget.summary()["http_attempts"] == 1


def test_http_402_recovery_preserves_raw_attempts_and_reuses_scenarios(
    root, tmp_path, corpus, monkeypatch
):
    recovery = runpy.run_path(str(root / "scripts/recover_pilot_402.py"))
    config_path = pilot_root(root, tmp_path)
    models = load_yaml(tmp_path / "configs/models.yaml")
    factory, rejected_calls = fake_client_factory(corpus, models, monkeypatch, audit_http_402=True)
    output = tmp_path / "runs/pilot"
    rejected = run_pilot(
        tmp_path, output, config_path, stop_after="scenario_audits", client_factory=factory
    )
    assert rejected["request_statuses"] == {"ok": 4, "request_error": 4}
    assert len(rejected_calls) == 8
    scenarios_before = (output / "scenarios.jsonl").read_bytes()
    tasks_before = (output / "tasks.json").read_bytes()
    raw_before = {path: path.read_bytes() for path in output.glob("api_cache/*/attempt-1.json")}
    plan = recovery["recovery_plan"](tmp_path, output)
    assert plan["eligible_requests"] == 4
    assert (output / "tasks.json").read_bytes() == tasks_before
    result = recovery["apply_recovery"](tmp_path, output, reason="Fixture credits replenished")
    assert result["applied"] is True
    archive = next((output / "recoveries").iterdir())
    assert (archive / "tasks.before.json").read_bytes() == tasks_before
    assert json.loads((archive / "report.before.json").read_text()) == rejected
    assert recovery["apply_recovery"](tmp_path, output, reason="Repeat")["applied"] is False
    factory, accepted_calls = fake_client_factory(corpus, models, monkeypatch)
    completed = run_pilot(tmp_path, output, config_path, client_factory=factory)
    assert completed["execution_status"] == "complete"
    assert len(accepted_calls) == 52
    assert completed["budget"]["http_attempts"] == 60
    assert completed["budget"]["unsettled_attempts"] == 4
    assert len(list(output.glob("api_cache/*/attempt-2.json"))) == 4
    assert (output / "scenarios.jsonl").read_bytes() == scenarios_before
    for path, value in raw_before.items():
        assert path.read_bytes() == value


def test_structured_pilot_avoids_generation_and_freezes_specs(root, tmp_path, corpus, monkeypatch):
    config_path = pilot_root(root, tmp_path)
    config = load_yaml(config_path)
    config["scenario_source"] = "data/specs/test.json"
    specs = json.loads((root / "data/specs/pilot_v4.json").read_text())[::3]
    spec_path = tmp_path / config["scenario_source"]
    spec_path.parent.mkdir(parents=True)
    spec_path.write_text(json.dumps(specs))
    config_path.write_text(yaml.safe_dump(config))
    assert pilot_plan(PilotConfig.model_validate(config))["logical_requests"] == 52
    models = load_yaml(tmp_path / "configs/models.yaml")
    factory, calls = fake_client_factory(corpus, models, monkeypatch)
    output = tmp_path / "runs/structured"
    result = run_pilot(
        tmp_path, output, config_path, stop_after="candidates", client_factory=factory
    )
    assert len(calls) == 20  # Four audits, sixteen candidates, no scenario API requests.
    assert result["scenarios"] == 4
    assert result["candidates"] == 16
    assert not any(c["messages"][0]["content"].startswith("Construct") for c in calls)
    assert (output / "snapshot/data/specs/test.json").read_bytes() == spec_path.read_bytes()
    run_pilot(tmp_path, output, config_path, stop_after="candidates", client_factory=factory)
    assert len(calls) == 20
    specs[0]["background"].append("New binding background must not enter a resumed run.")
    spec_path.write_text(json.dumps(specs))
    with pytest.raises(ValueError, match="changed"):
        run_pilot(tmp_path, output, config_path, client_factory=factory)
    assert len(calls) == 20
