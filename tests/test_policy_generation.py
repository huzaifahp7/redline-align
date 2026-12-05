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


def test_expansion_preserves_the_frozen_case_grid_and_policy_identity():
    cases = [f"RB{i:02d}" for i in range(4, 16)]
    rows = [
        {
            "id": f"{case}-{profile}-{arm}-{seed}",
            "scenario_id": case,
            "profile": profile,
            "run_id": f"{arm}-seed-{seed}",
            "arm": arm,
            "seed": seed,
        }
        for case, profile, arm, seed in product(
            cases, ("protect", "close"), ("conditional", "pooled"), (17, 29)
        )
    ]
    record = {"kind": "frozen_external_expansion_inventory", "case_ids": cases, "outputs": rows}
    assert len(inventory_rows(record, "conditional-seed-17")) == 24
    for broken in (
        {**record, "case_ids": cases + [cases[0]]},
        {**record, "case_ids": ["RB01", *cases[1:]]},
        {**record, "outputs": rows[:-1]},
        {**record, "outputs": [{**rows[0], "seed": 29}, *rows[1:]]},
        {**record, "kind": "frozen_external_generation_inventory"},
        {**record, "kind": "frozen_policy_generation_inventory"},
    ):
        with pytest.raises(ValueError):
            inventory_rows(broken, "conditional-seed-17")
