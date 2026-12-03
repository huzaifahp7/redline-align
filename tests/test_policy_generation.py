from redline_align.evaluation.generation import parse_output


def test_policy_output_parser_preserves_malformed_content_and_length_stops():
    row = {
        "id": "output-1",
        "scenario_id": "test-1",
        "profile": "protect",
        "arm": "conditional",
        "seed": 17,
        "run_id": "conditional-seed-17",
    }
    valid = '{"replacement_clause":"Pay within 30 days.","rationale":"Meets the deadline."}'
    assert parse_output(row, valid, finish_reason="eos").status == "ok"
    for text, finish in (
        (valid, "length"),
        (f"```json\n{valid}\n```", "eos"),
        ("", "eos"),
        ('{"replacement_clause":"Pay."}', "eos"),
    ):
        result = parse_output(row, text, finish_reason=finish)
        assert result.status == "malformed" and result.revision is None
        assert result.raw_text == text
