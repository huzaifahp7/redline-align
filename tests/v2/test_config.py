from pathlib import Path

import pytest
from helpers import decided_collection
from pydantic import ValidationError

from redline_align.config import load_study, load_yaml
from redline_align.v2.config import (
    DIMENSIONS,
    UndecidedError,
    V2Study,
    training_judge_roles,
)

ROOT = Path(__file__).resolve().parents[2]
RAW = load_yaml(ROOT / "configs/v2/study.yaml")


def test_shipped_study_loads(v2_study):
    assert v2_study.study_id == "redline-align-v2"


def test_profile_weights_and_descriptions_match_v1(v2_study):
    v1 = load_study(ROOT / "configs/study.yaml")
    for name in ("protect", "close"):
        assert v2_study.profiles[name].weights == v1.profiles[name].weights
        assert v2_study.profiles[name].description == v1.profiles[name].description


def test_regime3_is_decided_and_legal_correctness_is_in_client_protection(v2_study):
    rule = v2_study.resolved_regime("regime3_domain")
    assert rule["client_protection"] == "min" and rule["validity"] == "max"
    assert v2_study.regimes.legal_correctness == "client_protection_x_validity"


def test_undecided_regime_key_names_itself():
    regime = {**RAW["regimes"]["regime3_domain"], "validity": None}
    raw = {**RAW, "regimes": {**RAW["regimes"], "regime3_domain": regime}}
    with pytest.raises(UndecidedError, match="regimes.regime3_domain.validity"):
        V2Study.model_validate(raw).resolved_regime("regime3_domain")


def test_open_invalid_clauses_names_its_key(v2_study):
    regimes = v2_study.regimes.model_copy(update={"invalid_clauses": None})
    undecided = v2_study.model_copy(update={"regimes": regimes})
    with pytest.raises(UndecidedError, match="regimes.invalid_clauses"):
        undecided.invalid_clauses()


def test_shipped_invalid_clauses_excludes(v2_study):
    assert v2_study.invalid_clauses() == "exclude"


@pytest.mark.parametrize("value", ["exclude", "keep_zero"])
def test_invalid_clauses_accepts_either_decided_rule(value):
    raw = {**RAW, "regimes": {**RAW["regimes"], "invalid_clauses": value}}
    assert V2Study.model_validate(raw).invalid_clauses() == value


def test_open_order_combination_names_its_key():
    raw = {**RAW, "evaluation": {**RAW["evaluation"], "order_combination": None}}
    with pytest.raises(UndecidedError, match="evaluation.order_combination"):
        V2Study.model_validate(raw).order_combination()


def test_shipped_order_combination_is_categorical(v2_study):
    assert v2_study.order_combination() == "categorical"


def test_open_training_judge_b_names_its_key(v2_study, collection_config):
    roles = {**collection_config["roles"], "training_judge_b": None}
    with pytest.raises(UndecidedError, match="roles.training_judge_b"):
        training_judge_roles(v2_study, {**collection_config, "roles": roles})


def test_decided_study_resolves_regimes(decided_study):
    keys = (*DIMENSIONS, "validity")
    assert decided_study.resolved_regime("regime1_min") == {
        **dict.fromkeys(DIMENSIONS, "min"),
        "validity": "max",
    }
    assert decided_study.resolved_regime("regime2_max") == dict.fromkeys(keys, "max")
    assert decided_study.resolved_regime("regime3_domain")["client_protection"] == "min"


def test_decided_study_order_and_judge_roles(decided_study, collection_config):
    assert decided_study.order_combination() == "categorical"
    roles = training_judge_roles(decided_study, decided_collection(collection_config))
    assert roles == ["training_judge", "training_judge_b"]  # GLM dropped from the panel 2026-12-05


def test_sharpened_description_is_selected_by_variant(v2_study):
    base = v2_study.profile_description("close", "base")
    sharpened = v2_study.profile_description("close", "sharpened")
    assert base != sharpened
    assert sharpened.startswith("Prioritize getting a commercially reasonable deal signed")


@pytest.mark.parametrize("grid", [[], [2e-5, 2e-5], [5e-5, 2e-5, 5e-6]])
def test_lr_grid_must_be_nonempty_and_strictly_increasing(grid):
    raw = {**RAW, "training": {**RAW["training"], "lr_grid": grid}}
    with pytest.raises(ValidationError):
        V2Study.model_validate(raw)


@pytest.mark.parametrize("grid", [[], [0.1, 0.1], [0.1, 0.0], [0.1, -0.03]])
def test_beta_grid_must_be_nonempty_positive_and_distinct(grid):
    raw = {**RAW, "training": {**RAW["training"], "beta_grid": grid}}
    with pytest.raises(ValidationError):
        V2Study.model_validate(raw)


def test_first_beta_is_the_training_yaml_beta():
    training = load_yaml(ROOT / "configs/training.yaml")
    assert RAW["training"]["beta_grid"][0] == training["beta"]


def test_menu_needs_four_distinct_strategies():
    menu = {
        **RAW["menu"],
        "strategies": ["protective", "protective", "compromise", "risk_allocation"],
    }
    with pytest.raises(ValidationError):
        V2Study.model_validate({**RAW, "menu": menu})


@pytest.mark.parametrize("roles", [["a"], ["a", "a"], ["a", "a", "b"]])
def test_grading_needs_two_or_more_distinct_judges(roles):
    judges = {**RAW["judges"], "training": roles}
    with pytest.raises(ValidationError):
        V2Study.model_validate({**RAW, "judges": judges})


@pytest.mark.parametrize("roles", [["a", "b"], ["a", "b", "c"]])
def test_grading_accepts_two_or_three_distinct_judges(roles):
    judges = {**RAW["judges"], "training": roles}
    assert V2Study.model_validate({**RAW, "judges": judges}).judges.training == roles


def test_split_counts_must_name_the_four_splits():
    counts = {k: v for k, v in RAW["split_counts"].items() if k != "pilot"}
    with pytest.raises(ValidationError, match="partitions"):
        V2Study.model_validate({**RAW, "split_counts": counts})


def test_pilot_pool_must_cover_pilot_and_repair():
    counts = {**RAW["split_counts"], "pilot": 39}  # 2 x pilot_contexts (20) = 40
    with pytest.raises(ValidationError, match="pilot pool"):
        V2Study.model_validate({**RAW, "split_counts": counts})


def test_shipped_split_counts_are_the_four_way_split(v2_study):
    # train shrank to 100 on 2026-12-05 (60 accepted scenarios per family); the others are fixed
    assert v2_study.split_counts == {"train": 100, "pilot": 40, "validation": 40, "test": 60}


@pytest.mark.parametrize("value", [0.25, 1.0])
def test_e1_identical_score_is_zero_or_half(value):
    evaluation = {**RAW["evaluation"], "e1_identical_score": value}
    with pytest.raises(ValidationError):
        V2Study.model_validate({**RAW, "evaluation": evaluation})


def test_shipped_e1_identical_score_is_half(v2_study):
    assert v2_study.evaluation.e1_identical_score == 0.5
