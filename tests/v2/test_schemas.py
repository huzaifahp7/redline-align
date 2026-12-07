import pytest
from pydantic import ValidationError

from redline_align.v2.schemas import (
    ClauseOutput,
    DirectionJudgment,
    PairLabel,
    PreferenceJudgment,
    Ranking,
    Reversal,
    TrainingRow,
    pair_id,
    source_variant,
)

PID = pair_id("s1", "c1", "c2")


def test_pair_id_is_order_free():
    assert pair_id("s1", "c1", "c2") == pair_id("s1", "c2", "c1")
    assert len(PID) == 24


def test_ranking_rejects_repeated_candidates():
    with pytest.raises(ValidationError):
        Ranking(
            id="r1",
            scenario_id="s1",
            profile="protect",
            variant="base",
            order="forward",
            repeat=0,
            judge="j",
            ranked_ids=["c1", "c1"],
        )


def test_pair_label_rejects_same_winner_and_loser():
    with pytest.raises(ValidationError):
        PairLabel(
            pair_id=pair_id("s1", "c1", "c1"),
            scenario_id="s1",
            profile="close",
            source="listwise",
            variant="base",
            winner_id="c1",
            loser_id="c1",
            strength=0.1,
        )


def test_reversal_requires_different_winners():
    with pytest.raises(ValidationError, match="different winners"):
        Reversal(
            pair_id=PID,
            scenario_id="s1",
            source="regime1_min",
            variant="base",
            protect_winner_id="c1",
            close_winner_id="c1",
        )


def test_reversal_and_training_row_require_a_variant():
    with pytest.raises(ValidationError, match="variant"):
        Reversal(
            pair_id=PID,
            scenario_id="s1",
            source="regime1_min",
            protect_winner_id="c1",
            close_winner_id="c2",
        )
    with pytest.raises(ValidationError, match="variant"):
        TrainingRow(
            id="r1",
            pair_id=PID,
            scenario_id="s1",
            profile="protect",
            source="regime1_min",
            chosen_id="c1",
            rejected_id="c2",
            is_reversal=True,
        )


def test_source_variant_returns_the_shared_pair_or_none():
    labels = [
        PairLabel(
            pair_id=PID,
            scenario_id="s1",
            profile=profile,
            source="listwise",
            variant="sharpened",
            winner_id="c1",
            loser_id="c2",
            strength=1.0,
        )
        for profile in ("protect", "close")
    ]

    assert source_variant(labels) == ("listwise", "sharpened")
    assert source_variant([]) is None


@pytest.mark.parametrize(("status", "clause"), [("ok", None), ("empty", "text")])
def test_clause_output_status_must_match_clause(status, clause):
    with pytest.raises(ValidationError):
        ClauseOutput(
            id="o1",
            scenario_id="s1",
            profile="protect",
            policy_id="p",
            seed=1,
            clause=clause,
            raw_text="",
            status=status,
        )


def test_direction_ok_requires_verdict():
    with pytest.raises(ValidationError):
        DirectionJudgment(
            id="d1",
            policy_id="p",
            scenario_id="s1",
            seed=1,
            left_output_id="o1",
            right_output_id="o2",
            judge="j",
            order="forward",
            status="ok",
            verdict=None,
        )


def _preference(**changes) -> dict:
    base = dict(
        id="e1",
        left_policy="p",
        right_policy="q",
        scenario_id="s1",
        profile="protect",
        seed=1,
        left_output_id="o1",
        right_output_id="o2",
        judge="j",
        order="forward",
        status="ok",
        winner="left",
        left_valid=True,
        right_valid=True,
    )
    return {**base, **changes}


def test_preference_accepts_valid_beats_invalid():
    judgment = PreferenceJudgment(**_preference(right_valid=False, winner="left"))
    assert judgment.winner == "left"


@pytest.mark.parametrize(
    "changes",
    [
        {"right_valid": False, "winner": "right"},  # valid output lost
        {"left_valid": False, "right_valid": False, "winner": "left"},  # jointly invalid, not tie
        {"status": "missing"},  # missing carries a scored outcome
    ],
)
def test_preference_rejects_impossible_outcomes(changes):
    with pytest.raises(ValidationError):
        PreferenceJudgment(**_preference(**changes))
