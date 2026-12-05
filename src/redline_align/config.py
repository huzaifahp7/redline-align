"""Load strict study settings; provider credentials never enter these objects."""

import math
from pathlib import Path

import yaml
from pydantic import Field, model_validator

from redline_align.schemas import DimensionScores, IssueFamily, ProfileId, Record, Split


class Profile(Record):
    """Define a priority description and its five utility weights."""

    description: str = Field(min_length=1)
    weights: dict[str, float]

    @model_validator(mode="after")
    def normalized_weights(self) -> "Profile":
        if set(self.weights) != set(DimensionScores.model_fields):
            raise ValueError("Profile weights must cover exactly the five dimensions")
        if any(not math.isfinite(w) or w < 0 for w in self.weights.values()):
            raise ValueError("Profile weights must be finite and nonnegative")
        if not math.isclose(sum(self.weights.values()), 1.0, abs_tol=1e-9):
            raise ValueError("Profile weights must sum to one")
        return self


class Preferences(Record):
    """Validate margin selection, repeat agreement and pair limits."""

    margin_options: list[float]
    selected_margin: float | None
    fallback_margin: float
    agreement_target: float = Field(gt=0, le=1)
    min_calibration_pairs: int = Field(gt=0)
    min_calibration_contexts: int = Field(gt=0)
    calibration_contexts: int = Field(gt=0)
    calibration_repeats: int = Field(ge=2)
    max_pairs_per_context_profile: int = Field(gt=0)
    selection: str
    weighting: str

    @model_validator(mode="after")
    def valid_margin_rules(self) -> "Preferences":
        if not self.margin_options or any(not 0 <= m < 1 for m in self.margin_options):
            raise ValueError("Margins must lie in [0, 1)")
        if len(set(self.margin_options)) != len(self.margin_options):
            raise ValueError("Margin options must be unique")
        if self.fallback_margin not in self.margin_options:
            raise ValueError("Fallback must be one of the candidate margins")
        if self.selected_margin is not None and self.selected_margin not in self.margin_options:
            raise ValueError("Selected margin must be one of the candidate margins")
        if self.selection != "largest_gap_then_candidate_id" or self.weighting != "equal_pair":
            raise ValueError("Unsupported pair selection or weighting rule")
        return self


class Analysis(Record):
    """Specify transaction bootstrap and minimum reporting coverage."""

    confidence_level: float = Field(gt=0, lt=1)
    bootstrap_replicates: int = Field(ge=100)
    bootstrap_seed: int
    tie_credit: float
    resampling_unit: str
    profile_weights: str
    seed_weights: str

    @model_validator(mode="after")
    def supported_analysis(self) -> "Analysis":
        if self.tie_credit != 0.5 or self.resampling_unit != "transaction":
            raise ValueError("This protocol uses half-credit ties and transaction bootstrap units")
        if self.profile_weights != "equal" or self.seed_weights != "equal":
            raise ValueError("Profiles and matched seeds must receive equal analysis weight")
        return self


class Study(Record):
    """Validate the shared study design and priority profiles."""

    schema_version: int
    study_id: str
    status: str
    split_seed: int
    issue_families: list[IssueFamily]
    split_counts: dict[Split, int]
    profiles: dict[ProfileId, Profile]
    preferences: Preferences
    analysis: Analysis

    @model_validator(mode="after")
    def complete_design(self) -> "Study":
        if self.schema_version != 1 or self.status not in {"draft", "frozen"}:
            raise ValueError("Unsupported schema version or protocol status")
        if set(self.profiles) != {"protect", "close"}:
            raise ValueError("Both study profiles must be configured")
        if set(self.split_counts) != {"train", "validation", "test"}:
            raise ValueError("All three partitions must be configured")
        if any(value <= 0 for value in self.split_counts.values()):
            raise ValueError("Split counts must be positive")
        if self.status == "frozen" and self.preferences.selected_margin is None:
            raise ValueError("A frozen protocol requires a calibrated margin")
        return self


def load_yaml(path: Path) -> dict:
    """Load an explicit file, requiring a mapping at the root."""
    value = yaml.safe_load(path.read_text())
    if not isinstance(value, dict):
        raise ValueError(f"Expected a YAML mapping: {path}")
    return value


def load_study(path: Path) -> Study:
    """Load and validate the study configuration from YAML."""

    return Study.model_validate(load_yaml(path))
