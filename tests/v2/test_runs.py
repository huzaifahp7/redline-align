"""The run matrix, rate and beta selection, escalation and resolve (ports of v1 tests)."""

from collections import Counter
from pathlib import Path

import pytest

from redline_align.v2.config import load_v2_study
from redline_align.v2.runs import (
    escalated,
    resolve,
    run_matrix,
    stage_one,
    stage_one_ranking,
    with_rates,
)

STUDY = load_v2_study(Path(__file__).resolve().parents[2] / "configs/v2/study.yaml")
LR = STUDY.training.lr_grid  # lowest, middle, top
BETA = STUDY.training.beta_grid  # the first beta is the training.yaml default
SELECTED = {"conditional": LR[0], "pooled": LR[1]}


def test_matrix_has_27_unique_runs_with_purpose_counts(v2_study) -> None:
    runs = run_matrix(v2_study)
    assert len(runs) == 27
    assert len({r.run_id for r in runs}) == 27
    counts = Counter(r.purpose for r in runs)
    assert [
        counts[p] for p in ("lr_selection", "main", "shuffled_control", "no_reversal_control")
    ] == [12, 12, 2, 1]


def test_sources_drop_main_runs_of_other_regimes(v2_study) -> None:
    runs = run_matrix(v2_study, sources=["regime3_domain"])
    assert len(runs) == 19
    assert len({r.run_id for r in runs}) == 19
    assert {r.source for r in runs if r.purpose == "main"} == {"regime3_domain"}


def test_sources_must_include_the_required_source(v2_study) -> None:
    with pytest.raises(ValueError, match="required source"):
        run_matrix(v2_study, sources=["regime1_min", "regime2_max"])


def test_stage_one_is_the_nine_conditional_rate_beta_runs(v2_study) -> None:
    runs = stage_one(v2_study)
    assert [r.run_id for r in runs] == [
        f"regime3_domain__conditional__seed17__lr{LR[0]:g}",
        f"regime3_domain__conditional__seed17__lr{LR[0]:g}__beta{BETA[1]:g}",
        f"regime3_domain__conditional__seed17__lr{LR[0]:g}__beta{BETA[2]:g}",
        f"regime3_domain__conditional__seed17__lr{LR[1]:g}",
        f"regime3_domain__conditional__seed17__lr{LR[1]:g}__beta{BETA[1]:g}",
        f"regime3_domain__conditional__seed17__lr{LR[1]:g}__beta{BETA[2]:g}",
        f"regime3_domain__conditional__seed17__lr{LR[2]:g}",
        f"regime3_domain__conditional__seed17__lr{LR[2]:g}__beta{BETA[1]:g}",
        f"regime3_domain__conditional__seed17__lr{LR[2]:g}__beta{BETA[2]:g}",
    ]
    assert len({r.run_id for r in runs}) == 9
    assert {r.purpose for r in runs} == {"lr_selection"}
    assert [r.beta for r in runs[:3]] == list(BETA)


def test_stage_one_ranking_orders_by_reversal_then_accuracy_then_rate_then_beta(v2_study) -> None:
    def reward(reversal, accuracy):
        return {"accuracy": accuracy, "reversal_accuracy": reversal}

    metrics = {r.run_id: reward(0.5, 0.5) for r in stage_one(v2_study)}
    top = f"regime3_domain__conditional__seed17__lr{LR[1]:g}__beta{BETA[1]:g}"
    metrics[top] = reward(0.8, 0.4)
    ties = [f"regime3_domain__conditional__seed17__lr{LR[2]:g}__beta{BETA[2]:g}"]
    metrics[ties[0]] = reward(0.6, 0.9)
    lowest = f"regime3_domain__conditional__seed17__lr{LR[0]:g}"
    metrics[f"{lowest}__beta{BETA[2]:g}"] = reward(0.6, 0.9)
    metrics[f"{lowest}__beta{BETA[1]:g}"] = reward(None, 1.0)
    ranked = [r.run_id for r in stage_one_ranking(metrics, v2_study)]
    assert ranked[0] == top
    assert ranked[1:3] == [
        f"{lowest}__beta{BETA[2]:g}",
        f"regime3_domain__conditional__seed17__lr{LR[2]:g}__beta{BETA[2]:g}",
    ]
    assert ranked[-1] == f"{lowest}__beta{BETA[1]:g}"


def test_stage_one_ranking_refuses_missing_rewards(v2_study) -> None:
    with pytest.raises(ValueError, match="no validation reward"):
        stage_one_ranking({}, v2_study)


def test_listwise_reference_adds_four_runs(v2_study) -> None:
    runs = run_matrix(v2_study, listwise_reference=True)
    assert len(runs) == 31
    assert len({r.run_id for r in runs}) == 31
    assert sum(r.source == "listwise" for r in runs) == 4


def test_only_lr_selection_runs_carry_a_rate(v2_study) -> None:
    runs = run_matrix(v2_study)
    rated = [r for r in runs if r.learning_rate is not None]
    assert {r.purpose for r in rated} == {"lr_selection"}
    assert sorted(r.learning_rate for r in rated if r.arm == "pooled") == sorted(
        v2_study.training.lr_grid
    )
    assert f"regime3_domain__conditional__seed17__lr{LR[0]:g}" in {r.run_id for r in rated}


def test_with_rates_applies_a_selected_beta_to_unrated_betas_only(v2_study) -> None:
    filled = with_rates(run_matrix(v2_study), SELECTED, beta=0.03)
    betas = {(r.arm, r.purpose): r.beta for r in filled if r.purpose != "lr_selection"}
    assert set(betas.values()) == {0.03}
    pooled_sweep = [r for r in filled if r.purpose == "lr_selection" and r.arm == "pooled"]
    assert {r.beta for r in pooled_sweep} == {0.03}
    stage = [r for r in filled if r.purpose == "lr_selection" and r.arm == "conditional"]
    assert [r.beta for r in stage] == [r.beta for r in stage_one(v2_study)]


def test_with_rates_fills_controls_from_conditional(v2_study) -> None:
    filled = with_rates(run_matrix(v2_study), {"conditional": 2e-5, "pooled": 5e-5})
    rates = {(r.arm, r.purpose): r.learning_rate for r in filled if r.purpose != "lr_selection"}
    assert rates[("conditional", "main")] == 2e-5
    assert rates[("pooled", "main")] == 5e-5
    assert rates[("shuffled", "shuffled_control")] == 2e-5
    assert rates[("conditional_no_reversal", "no_reversal_control")] == 2e-5


def test_escalation_steps_once_then_stops(v2_study) -> None:
    run = with_rates(
        [r for r in run_matrix(v2_study) if r.run_id == "regime1_min__conditional__seed17"],
        SELECTED,
    )[0]
    esc = escalated(run, v2_study)
    assert esc.run_id == f"regime1_min__conditional__seed17__esc_lr{LR[1]:g}"
    assert esc.learning_rate == pytest.approx(LR[1])
    with pytest.raises(ValueError, match="already an escalation"):
        escalated(esc, v2_study)
    top = run.model_copy(update={"learning_rate": LR[2]})
    assert escalated(top, v2_study) is None


def test_escalation_needs_a_rate(v2_study) -> None:
    unrated = next(r for r in run_matrix(v2_study) if r.purpose == "main")
    with pytest.raises(ValueError, match="no learning rate"):
        escalated(unrated, v2_study)


@pytest.mark.parametrize(
    ("run_id", "rate"),
    [
        ("regime1_min__pooled__seed29", LR[1]),
        ("listwise__conditional__seed17", LR[0]),
        (f"regime3_domain__conditional__seed17__lr{LR[0]:g}", LR[0]),
        (f"regime1_min__conditional__seed17__esc_lr{LR[1]:g}", LR[1]),
    ],
)
def test_resolve_accepts_normal_listwise_and_escalated_ids(v2_study, run_id, rate) -> None:
    resolved = resolve(run_id, v2_study, SELECTED)
    assert resolved.run_id == run_id
    assert resolved.learning_rate == pytest.approx(rate)


@pytest.mark.parametrize(
    "run_id",
    [
        f"regime1_min__conditional__seed17__esc_lr{LR[2]:g}",  # two steps up from the lowest
        f"regime1_min__conditional__seed17__esc_lr{LR[1]:g}__extra",
        "regime1_min__conditional__seed17__esc_lr",
        "regime1_min__conditional__seed17__other",
        "unknown__conditional__seed17",
    ],
)
def test_resolve_rejects_other_suffixes(v2_study, run_id) -> None:
    with pytest.raises(ValueError):
        resolve(run_id, v2_study, SELECTED)


def test_resolve_needs_selected_rates_for_unrated_runs(v2_study) -> None:
    with pytest.raises(ValueError, match="needs selected"):
        resolve("regime1_min__conditional__seed17", v2_study, None)
    assert (
        resolve(f"regime3_domain__conditional__seed17__lr{LR[0]:g}", v2_study, None).learning_rate
        == LR[0]
    )


def test_resolve_rejects_escalation_at_top_of_grid(v2_study) -> None:
    with pytest.raises(ValueError, match="not the valid escalation"):
        resolve(
            f"regime1_min__conditional__seed17__esc_lr{LR[1]:g}", v2_study, {"conditional": LR[2]}
        )
