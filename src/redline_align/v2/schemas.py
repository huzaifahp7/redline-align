"""Records for the v2 pipeline; each rejects unexpected fields and impossible combinations."""

from collections.abc import Iterable
from typing import Annotated, Literal

from pydantic import Field, model_validator

from redline_align.artifacts import digest
from redline_align.schemas import (
    Assessment,
    DimensionScores,
    ProfileId,
    Provenance,
    Record,
    Revision,
    Text,
)

Strategy = Literal["protective", "compromise", "risk_allocation", "speed_to_signature"]
Regime = Literal["regime1_min", "regime2_max", "regime3_domain"]
Source = Regime | Literal["listwise"]
Variant = Literal["base", "sharpened"]
Order = Literal["forward", "reversed"]
ArmV2 = Literal["conditional", "pooled", "shuffled", "conditional_no_reversal"]
Winner = Literal["left", "right", "tie"]


def pair_id(scenario_id: str, a: str, b: str) -> str:
    """Return the order-free id of a candidate pair within one scenario."""
    return digest([scenario_id, *sorted([a, b])])[:24]


def source_variant(records: Iterable) -> tuple[str, str] | None:
    """Return the one (source, variant) shared by the records; None when there are none [GUESS]."""
    keys = {(record.source, record.variant) for record in records}
    if len(keys) > 1:
        raise ValueError(f"records must share one source and one variant, got {sorted(keys)}")
    return keys.pop() if keys else None


def _check_outcome(
    status: str, winner: str | None, left_valid: bool | None, right_valid: bool | None
) -> None:
    """Apply v1's rules: a valid output beats an invalid one, two invalid outputs tie."""
    if status == "missing":
        if any(value is not None for value in (winner, left_valid, right_valid)):
            raise ValueError("Missing judgments cannot contain a scored outcome")
        return
    if winner is None or left_valid is None or right_valid is None:
        raise ValueError("Completed judgments require validity and a winner")
    if left_valid != right_valid:
        if winner != ("left" if left_valid else "right"):
            raise ValueError("A valid output must beat an invalid output")
    elif not left_valid and winner != "tie":
        raise ValueError("Jointly invalid outputs must be reported as ties")


class MenuCandidate(Record):
    """Record one revision from the profile-blind menu with its strategy and generator role."""

    id: Text
    scenario_id: Text
    revision: Revision
    strategy: Strategy
    generator: Text
    provenance: Provenance


class JudgeAssessment(Record):
    """Record one judge's assessment of one candidate in one pass."""

    judge: Text
    pass_index: int = Field(ge=0)
    assessment: Assessment


class Aggregated(Record):
    """Combine judges into one validity flag and five regime-specific scores."""

    candidate_id: Text
    scenario_id: Text
    regime: Regime
    pass_index: int = Field(ge=0)
    valid: bool
    scores: dict[str, float]

    @model_validator(mode="after")
    def scores_cover_dimensions(self) -> "Aggregated":
        if set(self.scores) != set(DimensionScores.model_fields):
            raise ValueError("Scores must cover exactly the five dimensions")
        if any(not 0 <= value <= 2 for value in self.scores.values()):
            raise ValueError("Scores must lie in 0..2")
        return self


class Ranking(Record):
    """Record one listwise ranking of the shown candidates, best first."""

    id: Text
    scenario_id: Text
    profile: ProfileId
    variant: Variant
    order: Order
    repeat: int = Field(ge=0)
    judge: Text
    ranked_ids: list[Text] = Field(min_length=1)

    @model_validator(mode="after")
    def unique_ids(self) -> "Ranking":
        if len(set(self.ranked_ids)) != len(self.ranked_ids):
            raise ValueError("A ranking must not repeat a candidate")
        return self


class PairLabel(Record):
    """Record which of two candidates a profile prefers, with the label's strength."""

    pair_id: Text
    scenario_id: Text
    profile: ProfileId
    source: Source
    variant: Variant
    winner_id: Text
    loser_id: Text
    strength: float = Field(gt=0)

    @model_validator(mode="after")
    def consistent_pair(self) -> "PairLabel":
        if self.winner_id == self.loser_id:
            raise ValueError("A pair label needs two distinct candidates")
        if self.pair_id != pair_id(self.scenario_id, self.winner_id, self.loser_id):
            raise ValueError("pair_id must derive from the scenario and both candidates")
        return self


class Reversal(Record):
    """Record a candidate pair that two profiles order in opposite directions."""

    pair_id: Text
    scenario_id: Text
    source: Source
    variant: Variant
    protect_winner_id: Text
    close_winner_id: Text

    @model_validator(mode="after")
    def opposing_winners(self) -> "Reversal":
        if self.protect_winner_id == self.close_winner_id:
            raise ValueError("A reversal needs different winners under the two profiles")
        if self.pair_id != pair_id(self.scenario_id, self.protect_winner_id, self.close_winner_id):
            raise ValueError("pair_id must derive from the scenario and both candidates")
        return self


class TrainingRow(Record):
    """Record one chosen/rejected training pair under one profile."""

    id: Text
    pair_id: Text
    scenario_id: Text
    profile: ProfileId
    source: Source
    variant: Variant
    chosen_id: Text
    rejected_id: Text
    is_reversal: bool

    @model_validator(mode="after")
    def distinct_candidates(self) -> "TrainingRow":
        if self.chosen_id == self.rejected_id:
            raise ValueError("A training row must contain distinct candidates")
        return self


class RunSpec(Record):
    """Describe one training run: its source, arm, seed and learning rate."""

    run_id: Text
    source: Source
    arm: ArmV2
    seed: int
    learning_rate: Annotated[float, Field(gt=0)] | None
    purpose: Literal["lr_selection", "main", "shuffled_control", "no_reversal_control"]
    beta: Annotated[float, Field(gt=0)] | None = None  # None = the value in configs/training.yaml


class ClauseOutput(Record):
    """Record one policy completion: the clause text, or why there is none."""

    id: Text
    scenario_id: Text
    profile: ProfileId
    policy_id: Text
    seed: int | None
    clause: str | None
    raw_text: str
    status: Literal["ok", "empty", "truncated"]

    @model_validator(mode="after")
    def status_matches_clause(self) -> "ClauseOutput":
        if (self.status == "ok") != bool(self.clause):
            raise ValueError("Status ok requires a non-empty clause, and only ok may have one")
        return self


class DirectionJudgment(Record):
    """Record which of two clauses protects the client more (E1)."""

    id: Text
    policy_id: Text
    scenario_id: Text
    seed: int | None
    left_output_id: Text
    right_output_id: Text
    judge: Text
    order: Order
    status: Literal["ok", "missing"]
    verdict: Winner | None
    evidence: str = ""

    @model_validator(mode="after")
    def complete_verdict(self) -> "DirectionJudgment":
        if self.left_output_id == self.right_output_id:
            raise ValueError("A comparison requires two distinct outputs")
        if (self.status == "ok") != (self.verdict is not None):
            raise ValueError("A verdict is present exactly when the status is ok")
        return self


class PreferenceJudgment(Record):
    """Record validity of each clause and the preferred one under a profile (E2)."""

    id: Text
    left_policy: Text
    right_policy: Text
    scenario_id: Text
    profile: ProfileId
    seed: int | None
    left_output_id: Text
    right_output_id: Text
    judge: Text
    order: Order
    status: Literal["ok", "missing"]
    winner: Winner | None
    left_valid: bool | None
    right_valid: bool | None
    evidence: str = ""

    @model_validator(mode="after")
    def complete_outcome(self) -> "PreferenceJudgment":
        if self.left_output_id == self.right_output_id:
            raise ValueError("A comparison requires two distinct outputs")
        _check_outcome(self.status, self.winner, self.left_valid, self.right_valid)
        return self
