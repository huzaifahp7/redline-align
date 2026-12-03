from itertools import product

import pytest

from redline_align.evaluation.generation import inventory_rows, parse_output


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


def test_external_inventory_cannot_shrink_or_replace_the_main_grid():
    runs = [f"{arm}-seed-{seed}" for arm, seed in product(("conditional", "pooled"), (17, 29))]
    rows = [
        {"id": f"{case}-{profile}-{run}", "scenario_id": case, "profile": profile, "run_id": run}
        for case, profile, run in product(("RB01", "RB02", "RB03"), ("protect", "close"), runs)
    ]
    external = {"kind": "frozen_external_generation_inventory", "outputs": rows}
    assert len(inventory_rows(external, runs[0])) == 6
    with pytest.raises(ValueError):
        inventory_rows({**external, "kind": "frozen_policy_generation_inventory"}, runs[0])
    with pytest.raises(ValueError):
        inventory_rows({**external, "outputs": rows[:-1]}, runs[0])
    wrong = [{**row, "scenario_id": "RB01"} for row in rows]
    with pytest.raises(ValueError):
        inventory_rows({**external, "outputs": wrong}, runs[0])
