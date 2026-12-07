"""Training rows, the no-reversal control, overlength removal and arm views (ports of v1 tests)."""

from pathlib import Path

import pytest

from redline_align.prompts import context_payload, render_prompt
from redline_align.v2.dataset import (
    POOLED_TEXT,
    arm_views,
    build_rows,
    no_reversal_rows,
    overlength_row_ids,
    reversal_share,
)
from redline_align.v2.schemas import PairLabel, Reversal, TrainingRow, pair_id

ROOT = Path(__file__).resolve().parents[2]
PROMPTS = ROOT / "prompts/v2"
ASSIGN = {"fixture-01": "train", "fixture-02": "train", "fixture-03": "validation"}


def _label(scenario, a, b, profile, winner, strength=1.0, source="regime1_min", variant="base"):
    loser = b if winner == a else a
    return PairLabel(
        pair_id=pair_id(scenario, a, b),
        scenario_id=scenario,
        profile=profile,
        source=source,
        variant=variant,
        winner_id=winner,
        loser_id=loser,
        strength=strength,
    )


def _reversal(scenario, a, b, protect_winner, close_winner, variant="base"):
    return Reversal(
        pair_id=pair_id(scenario, a, b),
        scenario_id=scenario,
        source="regime1_min",
        variant=variant,
        protect_winner_id=protect_winner,
        close_winner_id=close_winner,
    )


def _labelled_corpus():
    """One reversal pair in fixture-01, one stable pair in fixture-02."""
    labels = [
        _label(
            "fixture-01",
            "fixture-01-protective",
            "fixture-01-compromise",
            "protect",
            "fixture-01-protective",
        ),
        _label(
            "fixture-01",
            "fixture-01-protective",
            "fixture-01-compromise",
            "close",
            "fixture-01-compromise",
        ),
        _label(
            "fixture-02",
            "fixture-02-protective",
            "fixture-02-compromise",
            "protect",
            "fixture-02-protective",
        ),
        _label(
            "fixture-02",
            "fixture-02-protective",
            "fixture-02-compromise",
            "close",
            "fixture-02-protective",
        ),
    ]
    reversals = [
        _reversal(
            "fixture-01",
            "fixture-01-protective",
            "fixture-01-compromise",
            "fixture-01-protective",
            "fixture-01-compromise",
        )
    ]
    return labels, reversals


def _row(row_id, profile, chosen, rejected, *, is_reversal=False, scenario="fixture-01"):
    return TrainingRow(
        id=row_id,
        pair_id=f"pair-{row_id}",
        scenario_id=scenario,
        profile=profile,
        source="regime1_min",
        variant="base",
        chosen_id=chosen,
        rejected_id=rejected,
        is_reversal=is_reversal,
    )


def _reversal_corpus(scenario, strengths):
    """One reversal per strength, each with both profile labels at that strength."""
    labels, reversals = [], []
    for i, strength in enumerate(strengths):
        a, b = f"{scenario}-p{i}", f"{scenario}-c{i}"
        labels += [
            _label(scenario, a, b, "protect", a, strength=strength),
            _label(scenario, a, b, "close", b, strength=strength),
        ]
        reversals.append(_reversal(scenario, a, b, a, b))
    return labels, reversals


def test_reversal_pair_gives_two_opposite_rows(v2_study) -> None:
    labels = [
        _label("fixture-01", "x", "y", "protect", "x"),
        _label("fixture-01", "x", "y", "close", "y"),
    ]
    rows = build_rows(
        labels,
        [_reversal("fixture-01", "x", "y", "x", "y")],
        ASSIGN,
        v2_study,
        split="train",
    )
    by_profile = {r.profile: r for r in rows}
    assert (by_profile["protect"].chosen_id, by_profile["protect"].rejected_id) == ("x", "y")
    assert (by_profile["close"].chosen_id, by_profile["close"].rejected_id) == ("y", "x")
    assert all(r.is_reversal for r in rows)
    assert [r.id for r in rows] == sorted(r.id for r in rows)


def test_reversal_without_matching_label_raises(v2_study) -> None:
    with pytest.raises(ValueError, match="lacks a matching"):
        build_rows(
            [],
            [_reversal("fixture-01", "x", "y", "x", "y")],
            ASSIGN,
            v2_study,
            split="train",
        )


def test_mixed_sources_raise(v2_study) -> None:
    a = _label("fixture-01", "x", "y", "protect", "x")
    b = _label("fixture-02", "x", "y", "protect", "x", source="listwise")
    with pytest.raises(ValueError, match="one source"):
        build_rows([a, b], [], ASSIGN, v2_study, split="train")


def test_mixed_variants_raise_and_row_ids_depend_on_the_variant(v2_study) -> None:
    base = _label("fixture-01", "x", "y", "protect", "x", variant="base")
    sharpened = _label("fixture-01", "x", "y", "protect", "x", variant="sharpened")
    with pytest.raises(ValueError, match="variant"):
        build_rows([base, sharpened], [], ASSIGN, v2_study, split="train")

    (row,) = build_rows([base], [], ASSIGN, v2_study, split="train")
    (other,) = build_rows([sharpened], [], ASSIGN, v2_study, split="train")
    assert row.id != other.id


def test_split_must_be_train_or_validation(v2_study) -> None:
    for split in ("test", "pilot"):
        with pytest.raises(ValueError, match="split"):
            build_rows([], [], ASSIGN, v2_study, split=split)


def test_empty_result_raises(v2_study) -> None:
    with pytest.raises(ValueError, match="no rows"):
        build_rows([], [], ASSIGN, v2_study, split="train")


def test_reversal_cap_keeps_the_four_strongest(v2_study) -> None:
    labels, reversals = _reversal_corpus("fixture-01", [1.0, 4.0, 2.0, 5.0, 3.0])
    rows = build_rows(labels, reversals, ASSIGN, v2_study, split="train")
    kept = {r.pair_id for r in rows}
    assert kept == {reversals[i].pair_id for i in (1, 2, 3, 4)}  # strengths 4, 2, 5, 3
    assert all(r.is_reversal for r in rows)
    assert len(rows) == 8


def test_cap_keeps_the_reversal_and_three_strongest_non_reversals(v2_study) -> None:
    labels = [
        _label("fixture-01", "a", f"b{i}", "protect", "a", strength=strength)
        for i, strength in enumerate([5.0, 4.0, 3.0, 2.0, 1.0])
    ] + [
        _label("fixture-01", "p", "q", "protect", "p", strength=0.1),
        _label("fixture-01", "p", "q", "close", "q", strength=0.1),
    ]
    reversals = [_reversal("fixture-01", "p", "q", "p", "q")]
    rows = build_rows(labels, reversals, ASSIGN, v2_study, split="train")
    protect = [r for r in rows if r.profile == "protect"]
    assert sum(r.is_reversal for r in protect) == 1
    kept = {r.pair_id for r in protect if not r.is_reversal}
    assert kept == {pair_id("fixture-01", "a", f"b{i}") for i in (0, 1, 2)}
    assert len(protect) == 4


def test_max_rows_is_contexts_times_two_profiles_times_cap(v2_study) -> None:
    labels = []
    for scenario in ("fixture-01", "fixture-02", "fixture-03"):
        for i in range(6):
            labels.append(_label(scenario, "a", f"b{i}", "protect", "a", strength=i + 1.0))
            labels.append(_label(scenario, "a", f"b{i}", "close", f"b{i}", strength=i + 1.0))
    assignments = {"fixture-01": "train", "fixture-02": "train", "fixture-03": "train"}
    rows = build_rows(labels, [], assignments, v2_study, split="train")
    assert len(rows) == 3 * 2 * 4 == 24


def test_pilot_and_test_scenarios_never_produce_rows(v2_study) -> None:
    labels, reversals = _labelled_corpus()
    labels += [
        _label("fixture-03", "p3", "q3", "protect", "p3"),
        _label("fixture-04", "p4", "q4", "protect", "p4"),
        _label("fixture-05", "p5", "q5", "protect", "p5"),
    ]
    assignments = {**ASSIGN, "fixture-04": "pilot", "fixture-05": "test"}
    train = build_rows(labels, reversals, assignments, v2_study, split="train")
    assert {r.scenario_id for r in train} == {"fixture-01", "fixture-02"}
    validation = build_rows(labels, reversals, assignments, v2_study, split="validation")
    assert {r.scenario_id for r in validation} == {"fixture-03"}
    control, _ = no_reversal_rows(
        labels, reversals, assignments, v2_study, split="train", main_rows=train, seed=1
    )
    assert {r.scenario_id for r in control} <= {"fixture-01", "fixture-02"}


def test_reversal_share_is_zero_without_rows() -> None:
    assert reversal_share([]) == 0.0


def _control_corpus():
    labels = [
        _label("fixture-01", "x", "y", "protect", "x"),
        _label("fixture-01", "x", "y", "close", "y"),
        _label("fixture-01", "a", "b", "protect", "a", strength=2.0),
        _label("fixture-01", "a", "c", "protect", "a", strength=1.0),
        _label("fixture-01", "a", "d", "close", "a"),
        _label("fixture-02", "e", "f", "protect", "e"),
    ]
    return labels, [_reversal("fixture-01", "x", "y", "x", "y")]


def test_no_reversal_control_keeps_main_non_reversal_rows_and_reports_shortfall(v2_study) -> None:
    labels, rev = _control_corpus()
    main = build_rows(labels, rev, ASSIGN, v2_study, split="train")
    assert len(main) == 6  # 2 reversal rows + 4 non-reversal rows

    control, shortfall = no_reversal_rows(
        labels,
        rev,
        ASSIGN,
        v2_study,
        split="train",
        main_rows=main,
        seed=1,
    )

    main_plain = {r.id for r in main if not r.is_reversal}
    assert main_plain <= {r.id for r in control}
    assert len(control) == 4 and shortfall == 2  # the pool has no other non-reversal rows
    assert not any(r.is_reversal for r in control)
    assert pair_id("fixture-01", "x", "y") not in {r.pair_id for r in control}


def test_no_reversal_control_fills_round_robin_to_the_main_size(v2_study) -> None:
    labels, rev = _control_corpus()
    plain = _row("keep", "protect", "a", "b").model_copy(
        update={"pair_id": pair_id("fixture-01", "a", "b")}
    )
    main = [plain, _row("rev-1", "protect", "x", "y", is_reversal=True)]
    main.append(_row("rev-2", "close", "y", "x", is_reversal=True))

    control, shortfall = no_reversal_rows(
        labels,
        rev,
        ASSIGN,
        v2_study,
        split="train",
        main_rows=main,
        seed=3,
    )

    assert len(control) == 3 and shortfall == 0
    assert "keep" in {r.id for r in control}
    assert not any(r.is_reversal for r in control)


def test_no_reversal_control_never_exceeds_the_cap_per_context_and_profile(v2_study) -> None:
    labels = [
        _label("fixture-01", "a", f"b{i}", "protect", "a", strength=i + 1.0) for i in range(6)
    ]
    main = build_rows(labels, [], ASSIGN, v2_study, split="train")
    assert len(main) == 4
    # Two synthetic reversal rows lift the target to 6; the group is already full at the cap.
    main += [_row("rev-1", "protect", "x", "y", is_reversal=True)]
    main += [_row("rev-2", "close", "y", "x", is_reversal=True)]

    control, shortfall = no_reversal_rows(
        labels, [], ASSIGN, v2_study, split="train", main_rows=main, seed=1
    )

    assert len(control) == 4 and shortfall == 2


def test_no_reversal_control_is_reproducible_for_a_seed(v2_study) -> None:
    labels, rev = _control_corpus()
    main = [
        _row("keep", "protect", "a", "b"),
        _row("rev-1", "protect", "x", "y", is_reversal=True),
        _row("rev-2", "close", "y", "x", is_reversal=True),
    ]

    first = no_reversal_rows(
        labels,
        rev,
        ASSIGN,
        v2_study,
        split="train",
        main_rows=main,
        seed=5,
    )
    again = no_reversal_rows(
        labels,
        rev,
        ASSIGN,
        v2_study,
        split="train",
        main_rows=main,
        seed=5,
    )
    assert first == again


def test_arm_views_share_rows_order_and_bare_completions(v2_study, corpus) -> None:
    scenarios, candidates, _ = corpus
    scenario_of = {s.id: s for s in scenarios}
    clause_of = {c.id: c.revision.replacement_clause for c in candidates}
    labels, reversals = _labelled_corpus()
    rows = build_rows(labels, reversals, ASSIGN, v2_study, split="train")

    views = arm_views(rows, scenario_of, clause_of, v2_study, PROMPTS, seed=7)

    orders = {arm: [e["row_id"] for e in entries] for arm, entries in views.items()}
    assert orders["conditional"] == orders["pooled"] == orders["shuffled"]
    assert sorted(orders["conditional"]) == sorted(r.id for r in rows)
    for arm in ("pooled", "shuffled"):
        assert [(e["chosen"], e["rejected"]) for e in views[arm]] == [
            (e["chosen"], e["rejected"]) for e in views["conditional"]
        ]
    for entry in views["conditional"]:
        content = entry["chosen"][0]["content"]
        assert content in clause_of.values()
        assert not content.lstrip().startswith("{")
        assert (
            v2_study.profile_description(entry["label_profile"], "base")
            in entry["prompt"][0]["content"]
        )
    for entry in views["pooled"]:
        assert POOLED_TEXT in entry["prompt"][0]["content"]
        assert v2_study.profile_description("protect", "base") not in entry["prompt"][0]["content"]


def _synthetic_rows(n: int) -> list[TrainingRow]:
    return [
        _row(
            f"row{i:02d}",
            "protect" if i % 2 == 0 else "close",
            "fixture-01-protective",
            "fixture-01-compromise",
        )
        for i in range(n)
    ]


def test_shuffled_arm_keeps_label_multiset_and_changes_prompts(v2_study, corpus) -> None:
    scenarios, candidates, _ = corpus
    scenario_of = {s.id: s for s in scenarios}
    clause_of = {c.id: c.revision.replacement_clause for c in candidates}
    views = arm_views(_synthetic_rows(12), scenario_of, clause_of, v2_study, PROMPTS, seed=7)
    conditional = [e["prompt_profile"] for e in views["conditional"]]
    shuffled = [e["prompt_profile"] for e in views["shuffled"]]
    assert sorted(shuffled) == sorted(conditional)
    assert shuffled != conditional


def test_arm_views_drop_rows_before_shuffling(v2_study, corpus) -> None:
    scenarios, candidates, _ = corpus
    scenario_of = {s.id: s for s in scenarios}
    clause_of = {c.id: c.revision.replacement_clause for c in candidates}
    rows = _synthetic_rows(6)

    views = arm_views(
        rows,
        scenario_of,
        clause_of,
        v2_study,
        PROMPTS,
        seed=7,
        drop=frozenset({"row00", "row03"}),
    )

    for entries in views.values():
        assert sorted(e["row_id"] for e in entries) == ["row01", "row02", "row04", "row05"]


def _prompt_length(study, scenario, text):
    return len(
        render_prompt(
            PROMPTS,
            "policy.jinja",
            context=context_payload(scenario),
            profile_description=text,
        )
    )


def test_overlength_ids_cover_every_profile_prompt_and_ignore_the_seed(v2_study, corpus) -> None:
    scenarios, candidates, _ = corpus
    scenario_of = {s.id: s for s in scenarios}
    scenario = scenario_of["fixture-01"]
    protect_text = v2_study.profile_description("protect", "base")
    close_text = v2_study.profile_description("close", "base")
    protect_len = _prompt_length(v2_study, scenario, protect_text)
    close_len = _prompt_length(v2_study, scenario, close_text)
    assert protect_len < close_len  # the close prompt is the longer one in this fixture

    maximum = close_len + 5
    clause_of = {
        "short": "x",
        "medium": "y" * (maximum - protect_len),  # fits the protect prompt, not the close one
        "long": "word " * 200,
        "tiny": "z",
    }
    rows = [
        _row("row-short", "protect", "short", "tiny"),
        _row("row-medium", "protect", "medium", "tiny"),
        _row("row-long", "close", "long", "tiny"),
    ]

    def length(prompt, completion):
        return len(prompt[0]["content"]) + len(completion[0]["content"])

    dropped = overlength_row_ids(rows, scenario_of, clause_of, v2_study, PROMPTS, length, maximum)

    assert dropped == ["row-long", "row-medium"]  # medium is a protect row, too long under close
    kept_views = {
        seed: {
            e["row_id"]
            for e in arm_views(
                rows,
                scenario_of,
                clause_of,
                v2_study,
                PROMPTS,
                seed=seed,
                drop=frozenset(dropped),
            )["conditional"]
        }
        for seed in (1, 2, 3)
    }
    assert kept_views == {1: {"row-short"}, 2: {"row-short"}, 3: {"row-short"}}
