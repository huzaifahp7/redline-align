"""Load v2 study settings; [OPEN] values stay null and raise UndecidedError when read."""

from pathlib import Path
from typing import Annotated, Literal

from pydantic import Field, model_validator

from redline_align.config import Profile, load_yaml
from redline_align.schemas import DimensionScores, IssueFamily, ProfileId, Record
from redline_align.v2.schemas import Regime, Strategy, Variant

DIMENSIONS = tuple(DimensionScores.model_fields)
REGIMES = ("regime1_min", "regime2_max", "regime3_domain")
SOURCES = (*REGIMES, "listwise")
SPLITS = ("train", "pilot", "validation", "test")

Share = Annotated[float, Field(gt=0, le=1)]
DimensionRule = Literal["min", "max", "mean"]
ValidityRule = Literal["min", "max"]


class UndecidedError(ValueError):
    """Raise when code reads a value the study owner has not decided ([OPEN])."""


class V2Profile(Profile):
    """Add the sharpened description used by the one prespecified repair."""

    sharpened_description: str = Field(min_length=1)


class Menu(Record):
    """Fix the four candidate strategies and the two generator roles."""

    strategies: list[Strategy]
    generators: list[str]

    @model_validator(mode="after")
    def distinct_menu(self) -> "Menu":
        if len(self.strategies) != 4 or len(set(self.strategies)) != 4:
            raise ValueError("The menu needs four distinct strategies")
        if len(self.generators) != 2 or len(set(self.generators)) != 2:
            raise ValueError("The menu needs two distinct generators")
        return self


class Judges(Record):
    """Name the grading judge roles (two or more, distinct) and the ranking role."""

    training: list[str] = Field(min_length=2)
    ranking: str

    @model_validator(mode="after")
    def distinct_training_roles(self) -> "Judges":
        if len(set(self.training)) != len(self.training):
            raise ValueError("Grading judge roles must be distinct")
        return self


class RegimeRule(Record):
    """Map each dimension and validity to min, max, mean, or null while undecided."""

    client_protection: DimensionRule | None
    commercial_alignment: DimensionRule | None
    negotiation_quality: DimensionRule | None
    counterparty_acceptability: DimensionRule | None
    deal_closing: DimensionRule | None
    validity: ValidityRule | None


class Regimes(Record):
    """Hold the three grade regimes; legal correctness is client protection x validity per judge."""

    regime1_min: RegimeRule
    regime2_max: RegimeRule
    regime3_domain: RegimeRule
    legal_correctness: Literal["client_protection_x_validity"]
    invalid_clauses: Literal["exclude", "keep_zero"] | None


class Labels(Record):
    """Set how many passes and rankings must agree before a label is kept."""

    grade_passes: int = Field(gt=0)
    ranking_repeats: int = Field(gt=0)
    listwise_validity_regime: Regime
    max_pairs_per_context_profile: int = Field(gt=0)


class Gates(Record):
    """Set the thresholds for the pilot reliability and coverage gates."""

    pilot_contexts: int = Field(gt=0)
    required_source: Regime
    g1_min_agreement: Share
    g2_min_reversals_per_context: float = Field(gt=0)
    g2_min_share_contexts: Share


class Training(Record):
    """Set the learning-rate grid, seeds and manipulation-check thresholds."""

    lr_grid: list[Annotated[float, Field(gt=0)]] = Field(min_length=1)
    beta_grid: list[Annotated[float, Field(gt=0)]] = Field(min_length=1)
    lr_selection_seed: int
    seeds: list[int] = Field(min_length=1)
    min_changed_vs_base: Share
    min_profile_diff: Share
    slice: dict[str, int] | None = None

    @model_validator(mode="after")
    def increasing_grid(self) -> "Training":
        if any(b <= a for a, b in zip(self.lr_grid, self.lr_grid[1:], strict=False)):
            raise ValueError("The learning-rate grid must be strictly increasing")
        return self

    @model_validator(mode="after")
    def distinct_betas(self) -> "Training":
        if len(set(self.beta_grid)) != len(self.beta_grid):
            raise ValueError("The beta grid must hold distinct values")
        return self


class Evaluation(Record):
    """Set the bootstrap, audit and confidence settings for the endpoints."""

    order_combination: Literal["mean", "categorical"] | None
    e1_identical_score: float
    audit_fraction: Share
    bootstrap_replicates: int = Field(ge=100)
    bootstrap_seed: int
    confidence_level: float = Field(gt=0, lt=1)

    @model_validator(mode="after")
    def identical_score_is_zero_or_half(self) -> "Evaluation":
        if self.e1_identical_score not in (0.0, 0.5):
            raise ValueError("e1_identical_score must be 0.0 or 0.5")
        return self


class V2Study(Record):
    """Validate every v2 constant; undecided [OPEN] values stay null until read."""

    schema_version: Literal[2]
    study_id: str
    split_seed: int
    issue_families: list[IssueFamily] = Field(min_length=1)
    split_counts: dict[str, int]
    profiles: dict[ProfileId, V2Profile]
    menu: Menu
    judges: Judges
    regimes: Regimes
    labels: Labels
    gates: Gates
    training: Training
    evaluation: Evaluation

    @model_validator(mode="after")
    def complete_design(self) -> "V2Study":
        if set(self.profiles) != {"protect", "close"}:
            raise ValueError("Both study profiles must be configured")
        if set(self.split_counts) != set(SPLITS):
            raise ValueError(f"Configure exactly the partitions {SPLITS}")
        if self.split_counts["pilot"] < 2 * self.gates.pilot_contexts:
            raise ValueError("The pilot pool must cover the pilot and its one repair")
        if any(value <= 0 for value in self.split_counts.values()):
            raise ValueError("Split counts must be positive")
        if len(set(self.issue_families)) != len(self.issue_families):
            raise ValueError("Issue families must be unique")
        return self

    def resolved_regime(self, name: str) -> dict[str, str]:
        """Return the six rules of one regime, raising while any needed value is [OPEN]."""
        rule = getattr(self.regimes, name)
        keys = (*DIMENSIONS, "validity")
        missing = [f"regimes.{name}.{key}" for key in keys if getattr(rule, key) is None]
        if missing:
            raise UndecidedError(f"Undecided [OPEN] config values: {', '.join(missing)}")
        return {key: getattr(rule, key) for key in keys}

    def invalid_clauses(self) -> str:
        """Return whether invalid clauses are excluded or kept with zero legal correctness."""
        if self.regimes.invalid_clauses is None:
            raise UndecidedError("Undecided [OPEN] config value: regimes.invalid_clauses")
        return self.regimes.invalid_clauses

    def order_combination(self) -> str:
        """Return the decided order-combination rule for evaluation."""
        if self.evaluation.order_combination is None:
            raise UndecidedError("Undecided [OPEN] config value: evaluation.order_combination")
        return self.evaluation.order_combination

    def profile_description(self, profile: ProfileId, variant: Variant) -> str:
        """Return the base or sharpened description of one profile."""
        item = self.profiles[profile]
        return {"base": item.description, "sharpened": item.sharpened_description}[variant]


def training_judge_roles(study: V2Study, collection: dict) -> list[str]:
    """Return the training judge roles once each has a decided model id."""
    for role in study.judges.training:
        if collection["roles"].get(role) is None:
            raise UndecidedError(f"Undecided [OPEN] model id: roles.{role} in collection.yaml")
    return study.judges.training


def load_v2_study(path: Path) -> V2Study:
    """Load and validate the v2 study configuration from YAML."""
    return V2Study.model_validate(load_yaml(path))
