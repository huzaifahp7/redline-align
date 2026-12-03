import runpy
from pathlib import Path
from types import SimpleNamespace

import pytest

from redline_align.providers import ProviderError, ProviderTransportError

retry_one = runpy.run_path(
    str(Path(__file__).resolve().parents[1] / "scripts/retry_missing_judgments.py")
)["retry_one"]


@pytest.mark.parametrize("outcome", ["ok", "schema_failure", "transport_failure"])
def test_additional_pass_makes_one_call_and_reuses_its_record(tmp_path, outcome):
    row = {
        "id": "case",
        "comparison_id": "primary",
        "transaction_id": "tx",
        "profile": "protect",
        "seed": 17,
        "left_output_id": "left",
        "right_output_id": "right",
        "order": "original",
        "swapped": False,
    }
    calls = []

    class Client:
        def complete_json(self, **kwargs):
            calls.append(kwargs)
            if outcome == "schema_failure":
                raise ProviderError("Malformed fixture")
            if outcome == "transport_failure":
                raise ProviderTransportError("Interrupted fixture")
            return {"content": {"a_valid": True, "b_valid": True, "winner": "A", "evidence": "x"}}

    messages = [{"role": "user", "content": "Original prompt"}]
    parameters = {"max_tokens": 2048}
    args = (
        Client(),
        row,
        "fixture",
        messages,
        parameters,
        SimpleNamespace(status="ok"),
        SimpleNamespace(status="ok"),
        tmp_path,
    )
    if outcome == "transport_failure":
        with pytest.raises(ProviderTransportError):
            retry_one(*args)
    else:
        retry_one(*args)
    result = retry_one(*args)
    assert len(calls) == 1
    assert calls[0]["messages"] == messages
    assert calls[0]["parameters"] == parameters
    assert (
        result["status"]
        == {"ok": "ok", "schema_failure": "missing", "transport_failure": "interrupted"}[outcome]
    )
    assert result["predeclared"] is False
