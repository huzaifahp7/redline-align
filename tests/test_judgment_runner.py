import json
import shutil

import pytest
from pydantic import ValidationError

from redline_align.evaluation.runner import (
    JudgeResponse,
    JudgmentStore,
    canonicalize,
    displayed,
    judge_messages,
)
from redline_align.providers import ProviderError, ProviderTransportError
from redline_align.schemas import PolicyOutput, Revision
from redline_align.training.bundle import sha256


def test_followup_judging_uses_separate_budget_allocation(root, tmp_path, monkeypatch):
    from redline_align.evaluation import runner

    repo = tmp_path / "repo"
    shutil.copytree(root / "configs", repo / "configs")
    monkeypatch.setattr(runner, "load_inputs", lambda *args: ({}, {}, {}, None, {}))
    with pytest.raises(ValueError, match="exceeds its project allocation"):
        runner.run_evaluation(
            repo,
            tmp_path,
            tmp_path,
            tmp_path,
            tmp_path / "evaluation",
            budget_allocation="reserve",
        )
    assert not (tmp_path / "evaluation").exists()


def output(identity, *, malformed=False):
    return PolicyOutput(
        id=identity,
        scenario_id="s",
        profile="protect",
        arm="conditional",
        seed=17,
        run_id="conditional-seed-17",
        raw_text="raw",
        revision=None
        if malformed
        else Revision(replacement_clause="Pay in 30 days.", rationale="Fixed deadline."),
        status="malformed" if malformed else "ok",
    )


def row(swapped=False):
    return dict(
        id="j",
        comparison_id="primary",
        transaction_id="tx",
        profile="protect",
        seed=17,
        left_output_id="left",
        right_output_id="right",
        order="original",
        swapped=swapped,
        judge_role="evaluation_judge",
    )


class Client:
    def __init__(self, responses):
        self.responses, self.calls = responses, []

    def complete_json(self, **kwargs):
        self.calls.append(kwargs)
        return {"content": self.responses[len(self.calls) - 1], "usage": {}}


def store(tmp_path, client):
    return JudgmentStore(
        tmp_path,
        client,
        {"roles": {"evaluation_judge": "model"}},
        {"parameters": {"evaluation_judge": {"max_tokens": 2048}}},
    )


def test_malformed_and_order_override_a_judges_preference():
    left, right = output("left", malformed=True), output("right")
    response = JudgeResponse(a_valid=True, b_valid=True, winner="B", evidence="Judge chose B.")
    result = canonicalize(row(swapped=True), "model", response, left, right)
    assert result.winner == "right" and not result.left_valid and result.right_valid
    assert set(displayed(right)) == {"replacement_clause", "rationale"}
    assert set(displayed(left)) == {"parse_status", "raw_text"}


def test_strict_bool_and_extra_metadata_rejected():
    with pytest.raises(ValidationError):
        JudgeResponse(a_valid="false", b_valid=True, winner="A", evidence="x")
    with pytest.raises(ValidationError):
        JudgeResponse(a_valid=True, b_valid=True, winner="A", evidence="x", model="guessed")


def test_schema_retry_is_bounded_and_valid_verdict_is_reused(tmp_path):
    client = Client(
        [{"winner": "wrong"}, dict(a_valid=True, b_valid=True, winner="B", evidence="Prefer B.")]
    )
    target = store(tmp_path, client)
    args = (row(), [{"role": "user", "content": "fixed"}], output("left"), output("right"))
    assert target.run(*args).winner == "right"
    assert target.run(*args).winner == "right"
    assert len(client.calls) == 2
    assert client.calls[0]["messages"] == client.calls[1]["messages"]
    assert client.calls[0]["request_id"] != client.calls[1]["request_id"]
    # Simulate a disconnect between saving a valid raw verdict and its final canonical record.
    (tmp_path / "tasks/j/result.json").unlink()
    assert target.run(*args).winner == "right"
    assert len(client.calls) == 2


def test_exhausted_schema_failure_is_missing_never_a_tie(tmp_path):
    client = Client([{}, {}, {}])
    result = store(tmp_path, client).run(row(), [], output("left"), output("right"))
    assert result.status == "missing" and result.winner is None
    assert len(client.calls) == 3
    assert json.loads((tmp_path / "tasks/j/result.json").read_text())["judgment"]["winner"] is None


def test_judge_presentation_hides_local_identities(root, corpus, study):
    left, right = output("secret-left-output"), output("secret-right-output")
    left = left.model_copy(update={"run_id": "secret-training-run"})
    messages = judge_messages(
        root, corpus[0][0], study.profiles["protect"], left, right, swapped=True
    )
    prompt = messages[0]["content"]
    assert "Pay in 30 days." in prompt and corpus[0][0].hard_constraints[0].id in prompt
    assert all(hidden not in prompt for hidden in (left.id, right.id, left.run_id))


def test_missing_policy_skips_the_judge_and_preserves_missingness(tmp_path):
    client = Client([])
    missing = output("left", malformed=True).model_copy(update={"status": "transport_failure"})
    result = store(tmp_path, client).run(row(), [], missing, output("right"))
    assert result.status == "missing" and result.winner is None
    assert result.left_valid is None and result.right_valid is None
    assert client.calls == []


def test_inspected_transport_recovery_preserves_original_and_attempt_limit(tmp_path):
    class Interrupted:
        def complete_json(self, **kwargs):
            raise ProviderTransportError("Engineering timeout fixture")

    args = (row(), [], output("left"), output("right"))
    with pytest.raises(ProviderTransportError):
        store(tmp_path, Interrupted()).run(*args)
    path = tmp_path / "tasks/j/attempt-1.json"
    original = path.read_bytes()
    client = Client([{}, {}])
    with pytest.raises(ProviderError):
        store(tmp_path, client).run(*args)
    assert client.calls == []
    (path.parent / "recovery.json").write_text(
        json.dumps(
            {
                "kind": "infrastructure_retry_disposition",
                "preserve_unknown_cost": True,
                "attempt_sha256": {path.name: sha256(path)},
            }
        )
    )
    result = store(tmp_path, client).run(*args)
    assert result.status == "missing"
    assert len(client.calls) == 2
    assert path.read_bytes() == original
    assert not (path.parent / "attempt-4.json").exists()
