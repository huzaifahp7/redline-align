"""Pilot gates G1 and G2 at their thresholds, the repair-or-stop decision, pilot selection."""

import math
from collections import Counter

import pytest

from redline_align.v2.gates import (
    PilotResult,
    StudyStopped,
    evaluate_pilot,
    next_action,
    select_pilot_contexts,
    study_action,
)
from redline_align.v2.schemas import PairLabel, pair_id


def _reversal_labels(counts: dict[str, int]) -> list[PairLabel]:
    """For each scenario, n pairs labelled under both profiles with opposite winners."""
    labels = []
    for scenario, n in counts.items():
        for i in range(n):
            a, b = f"{scenario}-x{i}", f"{scenario}-y{i}"
            for profile, winner, loser in (("protect", a, b), ("close", b, a)):
                labels.append(
                    PairLabel(
                        pair_id=pair_id(scenario, a, b),
                        scenario_id=scenario,
                        profile=profile,
                        source="listwise",
                        variant="base",
                        winner_id=winner,
                        loser_id=loser,
                        strength=1.0,
                    )
                )
    return labels


EIGHT_SCENARIOS = {f"c{i}": 3 if i < 4 else 2 for i in range(8)}  # 4*3 + 4*2 = 20 reversals


def _evaluate(labels, *, study, g1_agree=17, g1_total=20, n=20, source="listwise"):
    return evaluate_pilot(labels, n, g1_agree, g1_total, study, source=source)


def test_gates_pass_exactly_at_threshold(v2_study):
    result = _evaluate(_reversal_labels(EIGHT_SCENARIOS), study=v2_study)

    assert result.n_reversals == 20
    assert result.reversals_per_context == pytest.approx(1.0)
    assert result.share_contexts_with_reversal == pytest.approx(0.40)
    assert result.g1_pass and result.g2_pass


def test_g2_fails_one_reversal_short(v2_study):
    counts = dict(EIGHT_SCENARIOS, c0=2)  # 19 reversals over 8 scenarios

    result = _evaluate(_reversal_labels(counts), study=v2_study)

    assert result.n_reversals == 19 and not result.g2_pass


def test_g2_fails_one_scenario_short(v2_study):
    counts = {f"c{i}": 3 if i < 6 else 2 for i in range(7)}  # 6*3 + 2 = 20 over 7 scenarios

    result = _evaluate(_reversal_labels(counts), study=v2_study)

    assert result.n_reversals == 20
    assert result.share_contexts_with_reversal == pytest.approx(0.35)
    assert not result.g2_pass


def test_g1_threshold_and_empty_denominator(v2_study):
    labels = _reversal_labels(EIGHT_SCENARIOS)

    threshold = v2_study.gates.g1_min_agreement  # 20 labels, so agreements step by 0.05
    passing = math.ceil(round(threshold * 20, 9))
    assert not _evaluate(labels, g1_agree=passing - 1, study=v2_study).g1_pass
    assert _evaluate(labels, g1_agree=passing, study=v2_study).g1_pass
    assert not _evaluate(labels, g1_agree=0, g1_total=0, study=v2_study).g1_pass


def test_zero_labels_still_gives_a_result(v2_study):
    result = _evaluate([], g1_agree=0, g1_total=0, source="regime3_domain", study=v2_study)

    assert result.source == "regime3_domain"
    assert result.n_reversals == 0 and not result.g1_pass and not result.g2_pass


def test_labels_of_another_source_raise(v2_study):
    with pytest.raises(ValueError, match="source"):
        _evaluate(_reversal_labels(EIGHT_SCENARIOS), study=v2_study, source="regime1_min")


def _pilot(g1: bool, g2: bool) -> PilotResult:
    return PilotResult(
        source="listwise",
        n_contexts=20,
        g1_agree=17 if g1 else 10,
        g1_total=20,
        g1_rate=0.85 if g1 else 0.5,
        g1_pass=g1,
        n_reversals=20 if g2 else 0,
        reversals_per_context=1.0 if g2 else 0.0,
        share_contexts_with_reversal=0.4 if g2 else 0.0,
        g2_pass=g2,
    )


@pytest.mark.parametrize(
    ("first", "repair", "expected"),
    [
        (_pilot(False, True), None, "stop"),
        (_pilot(True, True), None, "train"),
        (_pilot(True, False), None, "repair"),
        (_pilot(True, False), _pilot(True, True), "train"),
        (_pilot(True, False), _pilot(True, False), "stop"),
        (_pilot(True, False), _pilot(False, True), "stop"),
    ],
)
def test_next_action_branches(first, repair, expected):
    assert next_action(first, repair) == expected


def test_first_g1_failure_stops_even_when_the_repair_passes():
    assert next_action(_pilot(False, False), _pilot(True, True)) == "stop"


def test_repair_is_offered_once_and_never_for_ungradable_regimes():
    assert next_action(_pilot(True, False), repairable=False) == "stop"
    assert next_action(_pilot(True, True), repairable=False) == "train"
    assert next_action(_pilot(True, False), _pilot(True, False), repairable=True) == "stop"


def test_pilot_selection_is_balanced_and_deterministic(corpus):
    scenarios = corpus[0]
    assignments = {s.id: "pilot" for s in scenarios}
    families = {s.id: s.issue_family for s in scenarios}

    picked = select_pilot_contexts(scenarios, assignments, 8, seed=7)

    assert len(set(picked)) == 8
    assert Counter(families[sid] for sid in picked) == Counter(
        {f: 2 for f in set(families.values())}
    )
    assert select_pilot_contexts(scenarios, assignments, 8, seed=7) == picked


def test_repair_selection_excludes_the_first_pilot(corpus):
    scenarios = corpus[0]
    assignments = {s.id: "pilot" for s in scenarios}
    first = select_pilot_contexts(scenarios, assignments, 8, seed=7)

    repair = select_pilot_contexts(scenarios, assignments, 4, seed=9, exclude=first)

    assert len(repair) == 4 and not set(first) & set(repair)
    with pytest.raises(ValueError, match="only 4 available"):
        select_pilot_contexts(scenarios, assignments, 5, seed=9, exclude=first)


def test_pilot_selection_uses_pilot_scenarios_only(corpus):
    scenarios = corpus[0]
    assignments = {
        s.id: ("validation" if s.issue_family == "payment" else "pilot") for s in scenarios
    }

    picked = select_pilot_contexts(scenarios, assignments, 9, seed=7)

    assert {s.issue_family for s in scenarios if s.id in picked} == {
        "liability",
        "termination",
        "confidentiality",
    }
    with pytest.raises(ValueError, match="pilot"):
        select_pilot_contexts(scenarios, assignments, 10, seed=7)


def test_study_action_drops_every_source_not_marked_train(v2_study):
    actions = {"regime1_min": "stop", "regime2_max": "train", "regime3_domain": "train"}

    assert study_action(actions, v2_study) == (["regime2_max", "regime3_domain"], ["regime1_min"])


def test_study_action_stops_when_the_required_source_fails(v2_study):
    actions = {"regime1_min": "train", "regime3_domain": "repair"}

    with pytest.raises(StudyStopped, match="regime3_domain"):
        study_action(actions, v2_study)
