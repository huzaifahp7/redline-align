import json

import pytest

from redline_align.evaluation.format_recovery import terminal_verdict

VERDICT = {"a_valid": True, "b_valid": False, "winner": "A", "evidence": "Fixture evidence"}


def response(text, finish="stop"):
    return {"choices": [{"finish_reason": finish, "message": {"content": text}}]}


def test_recovers_exact_object_from_explanation_and_fence():
    body = json.dumps(VERDICT)
    text = "An explanation before the result.\n```json\n" + body + "\n```"
    parsed, span = terminal_verdict(response(text))
    assert parsed.model_dump() == VERDICT
    assert text[span["start_character"] : span["end_character"]] == body


@pytest.mark.parametrize(
    "text,finish",
    [
        (json.dumps(VERDICT), "length"),
        (json.dumps(VERDICT) + "\n" + json.dumps(VERDICT), "stop"),
        (json.dumps(VERDICT) + "\nActually, reverse that result.", "stop"),
        (json.dumps(VERDICT | {"a_valid": "true"}), "stop"),
        ("No verdict was provided.", "stop"),
    ],
)
def test_rejects_truncated_ambiguous_or_nonconforming_responses(text, finish):
    with pytest.raises(ValueError):
        terminal_verdict(response(text, finish))
