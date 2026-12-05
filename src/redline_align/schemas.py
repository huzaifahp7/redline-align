"""Validated records shared by every pipeline stage.

Provider identities belong in provenance, never in judge-facing candidate text.
"""

from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

ProfileId = Literal["protect", "close"]
Split = Literal["train", "validation", "test"]
IssueFamily = Literal["liability", "termination", "confidentiality", "payment"]
Arm = Literal["conditional", "pooled", "shuffled", "base"]
Text = Annotated[str, Field(min_length=1)]
Grade = Annotated[int, Field(ge=0, le=2, strict=True)]


class Record(BaseModel):
    """Reject unexpected fields so schema drift fails at the boundary."""

    model_config = ConfigDict(extra="forbid", frozen=True)


class Constraint(Record):
    """Identify a mandatory requirement within one negotiation brief."""

    id: Text
    text: Text


class Scenario(Record):
    """Represent a fictional transaction, clause decision and mandatory requirements."""

    id: Text
    transaction_id: Text
    duplicate_group: Text
    issue_family: IssueFamily
    represented_party: Text
    original_clause: Text
    counterparty_edit: Text
    deal_facts: Text
    history: str
    negotiation_stage: Text
    hard_constraints: list[Constraint] = Field(min_length=2, max_length=4)

    @model_validator(mode="after")
    def unique_constraint_ids(self) -> "Scenario":
        ids = [item.id for item in self.hard_constraints]
        if len(ids) != len(set(ids)):
            raise ValueError("Constraint IDs must be unique within a scenario")
        return self


class ScenarioAudit(Record):
    """Record coherence, feasibility and evidence from scenario screening."""

    id: str
    scenario_id: str
    coherent: bool
    in_scope: bool
    feasible: bool
    concerns: list[str]
    provenance: dict

    @property
    def accepted(self) -> bool:
        return self.coherent and self.in_scope and self.feasible


class Revision(Record):
    """Store the operative replacement clause and its supporting rationale."""

    replacement_clause: Text
    rationale: Text


class Provenance(Record):
    """Record the serving model, request identity and prompt digest."""

    model: Text
    request_id: Text
    prompt_hash: Text
    seed: int | None = None


class Candidate(Record):
    """Associate a generated revision with its scenario and construction strategy."""

    id: Text
    scenario_id: Text
    revision: Revision
    strategy: Literal["protective", "compromise"]
    provenance: Provenance


class ConstraintCheck(Record):
    """Record pass, fail or uncertainty with supporting clause evidence."""

    constraint_id: Text
    status: Literal["pass", "fail", "uncertain"]
    evidence: Text


class DimensionScores(Record):
    """Store the five ordinal grades used by both priority profiles."""

    client_protection: Grade
    commercial_alignment: Grade
    negotiation_quality: Grade
    counterparty_acceptability: Grade
    deal_closing: Grade


class Assessment(Record):
    """Profile-blind dimension findings; profile weights are applied in Python."""

    id: Text
    candidate_id: Text
    constraint_checks: list[ConstraintCheck] = Field(min_length=2)
    factual_support: bool
    well_formed: bool
    scores: DimensionScores
    evidence: dict[str, Text]
    provenance: Provenance

    @model_validator(mode="after")
    def complete_evidence(self) -> "Assessment":
        if set(self.evidence) != set(DimensionScores.model_fields):
            raise ValueError("Evidence must cover exactly the five scoring dimensions")
        ids = [check.constraint_id for check in self.constraint_checks]
        if len(ids) != len(set(ids)):
            raise ValueError("Duplicate constraint checks are not allowed")
        return self

    @property
    def valid(self) -> bool:
        return (
            self.factual_support
            and self.well_formed
            and all(check.status == "pass" for check in self.constraint_checks)
        )


class PreferencePair(Record):
    """Identify the chosen and rejected revisions under one priority profile."""

    id: Text
    scenario_id: Text
    transaction_id: Text
    profile: ProfileId
    chosen_id: Text
    rejected_id: Text
    assessment_ids: tuple[str, str]
    score_gap: float = Field(gt=0, le=1)
    margin: float = Field(ge=0, lt=1)

    @model_validator(mode="after")
    def distinct_candidates(self) -> "PreferencePair":
        if self.chosen_id == self.rejected_id:
            raise ValueError("A preference pair must contain distinct candidates")
        if self.score_gap <= self.margin:
            raise ValueError("A preference gap must strictly exceed its margin")
        return self


class PolicyOutput(Record):
    """Record a policy response, its identity and parsing outcome."""

    id: Text
    scenario_id: Text
    profile: ProfileId
    arm: Arm
    seed: int | None
    run_id: Text
    raw_text: str
    revision: Revision | None
    status: Literal["ok", "malformed", "transport_failure"]

    @model_validator(mode="after")
    def consistent_status(self) -> "PolicyOutput":
        if (self.status == "ok") != (self.revision is not None):
            raise ValueError("Only an ok output can have a parsed revision")
        return self


class Judgment(Record):
    """Canonical left/right outcome after undoing randomized A/B presentation."""

    id: Text
    comparison_id: Text
    transaction_id: Text
    profile: ProfileId
    seed: int
    left_output_id: Text
    right_output_id: Text
    judge: Text
    order: Literal["original", "reversed"]
    status: Literal["ok", "missing"]
    winner: Literal["left", "right", "tie"] | None
    left_valid: bool | None
    right_valid: bool | None
    evidence: str

    @model_validator(mode="after")
    def complete_outcome(self) -> "Judgment":
        if self.left_output_id == self.right_output_id:
            raise ValueError("A comparison requires two distinct outputs")
        if self.status == "ok":
            if self.winner is None or self.left_valid is None or self.right_valid is None:
                raise ValueError("Completed judgments require validity and a winner")
            if self.left_valid != self.right_valid:
                expected = "left" if self.left_valid else "right"
                if self.winner != expected:
                    raise ValueError("A valid output must beat an invalid output")
            elif not self.left_valid and self.winner != "tie":
                raise ValueError("Jointly invalid outputs must be reported as ties")
        elif any(value is not None for value in (self.winner, self.left_valid, self.right_valid)):
            raise ValueError("Missing judgments cannot contain a scored outcome")
        return self
