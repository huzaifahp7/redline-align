import pytest

from redline_align.training import tokenization


def check(monkeypatch, *, prompt, chosen, rejected, fixtures):
    monkeypatch.setattr(
        tokenization,
        "encode_pair",
        lambda row, tokenizer: {
            "prompt_input_ids": [0] * prompt,
            "chosen_input_ids": [0] * chosen,
            "rejected_input_ids": [0] * rejected,
        },
    )
    return tokenization.assert_smoke_covers_rows([{"pair_id": "frozen-pair"}], None, fixtures)


def test_long_prompt_smoke_does_not_qualify_long_completions(monkeypatch):
    with pytest.raises(ValueError, match="does not cover frozen pair"):
        check(
            monkeypatch,
            prompt=1496,
            chosen=480,
            rejected=300,
            fixtures=[{"prompt": 2889, "chosen": 14, "rejected": 9}],
        )
    check(
        monkeypatch,
        prompt=1496,
        chosen=480,
        rejected=300,
        fixtures=[{"prompt": 1536, "chosen": 512, "rejected": 512}],
    )


def test_one_tested_shape_must_cover_both_dimensions_and_branches(monkeypatch):
    for fixtures in (
        [
            {"prompt": 2000, "chosen": 9, "rejected": 9},
            {"prompt": 100, "chosen": 512, "rejected": 512},
        ],
        [{"prompt": 2000, "chosen": 512, "rejected": 9}],
    ):
        with pytest.raises(ValueError, match="does not cover"):
            check(monkeypatch, prompt=1496, chosen=480, rejected=300, fixtures=fixtures)


@pytest.mark.parametrize(
    "fixtures",
    [
        [],
        [{"prompt": True, "chosen": 512, "rejected": 512}],
        [{"prompt": 1536, "chosen": 512, "rejected": 0}],
    ],
)
def test_missing_or_invalid_fixture_measurements_do_not_qualify_training(monkeypatch, fixtures):
    with pytest.raises(ValueError, match="positive observed"):
        check(monkeypatch, prompt=1496, chosen=480, rejected=300, fixtures=fixtures)
