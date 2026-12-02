from decimal import Decimal
from difflib import SequenceMatcher

import pytest

from redline_align.config import Profile
from redline_align.data.preferences import build_pairs, calibrate_margin, weighted_score
from redline_align.data.splits import (
    assign_splits,
    find_near_duplicates,
    normalize_text,
    validate_partitions,
)
from redline_align.schemas import Assessment


def test_splits_are_reproducible_and_balanced(corpus):
    scenarios, _, _ = corpus
    counts = {"train": 4, "validation": 4, "test": 4}
    first = assign_splits(scenarios, counts, seed=11)
    assert first == assign_splits(list(reversed(scenarios)), counts, seed=11)
    for split in counts:
        rows = [s for s in scenarios if first[s.id] == split]
        assert len(rows) == counts[split]
        assert len({s.issue_family for s in rows}) == 4


@pytest.mark.parametrize("threshold", [0.25, 0.5, 0.92, 1.0])
def test_fast_duplicate_screen_matches_original_ordered_ratio(corpus, threshold):
    # Include exact/near duplicates, unequal lengths, and an order-sensitive match.
    texts = ["a" * 100, "a" * 92 + "b" * 8, "a" * 100, "b" * 10, "tide", "diet"]
    scenarios = [
        corpus[0][0].model_copy(
            update={
                "id": str(i),
                "original_clause": text,
                "counterparty_edit": text,
                "deal_facts": text,
            }
        )
        for i, text in enumerate(texts)
    ]
    expected = []
    for i, left in enumerate(scenarios):
        for right in scenarios[i + 1 :]:
            a = normalize_text(
                " ".join([left.original_clause, left.counterparty_edit, left.deal_facts])
            )
            b = normalize_text(
                " ".join([right.original_clause, right.counterparty_edit, right.deal_facts])
            )
            ratio = SequenceMatcher(None, a, b, autojunk=False).ratio()
            if ratio >= threshold:
                expected.append({"left": left.id, "right": right.id, "similarity": ratio})
    assert find_near_duplicates(scenarios, threshold) == expected


@pytest.mark.parametrize("field", ["transaction_id", "duplicate_group"])
def test_related_contexts_cannot_cross_splits(corpus, field):
    scenarios = corpus[0][:2]
    scenarios[1] = scenarios[1].model_copy(update={field: getattr(scenarios[0], field)})
    with pytest.raises(ValueError, match="cross partitions"):
        validate_partitions(scenarios, {scenarios[0].id: "train", scenarios[1].id: "test"})


def test_profile_weights_reverse_the_same_pair(corpus, study):
    pairs, _ = build_pairs(*corpus, study, 0.10)
    for scenario in corpus[0]:
        p = {pair.profile: pair for pair in pairs if pair.scenario_id == scenario.id}
        assert p["protect"].chosen_id == p["close"].rejected_id
        assert p["close"].chosen_id == p["protect"].rejected_id


def test_invalid_candidate_and_missing_constraint_are_rejected(corpus, study):
    scenarios, candidates, assessments = corpus
    invalid = assessments[0].model_copy(update={"factual_support": False})
    pairs, exclusions = build_pairs(scenarios, candidates, [invalid, *assessments[1:]], study, 0.10)
    assert all(invalid.candidate_id not in (p.chosen_id, p.rejected_id) for p in pairs)
    assert {"candidate_id": invalid.candidate_id, "reason": "invalid_or_uncertain"} in exclusions
    data = assessments[0].model_dump()
    data["constraint_checks"][1]["constraint_id"] = "unknown"
    with pytest.raises(ValueError, match="Incomplete constraint"):
        build_pairs(
            scenarios, candidates, [Assessment.model_validate(data), *assessments[1:]], study, 0.10
        )


def test_strict_margin_has_no_float_boundary_bug(corpus, study):
    scenarios, candidates, assessments = corpus
    # With this weighting the fixture pair differs by exactly 0.10.
    profile = Profile(
        description="Boundary fixture",
        weights={
            "client_protection": 0.20,
            "commercial_alignment": 0.40,
            "negotiation_quality": 0.30,
            "counterparty_acceptability": 0.05,
            "deal_closing": 0.05,
        },
    )
    configured = study.model_copy(update={"profiles": {"protect": profile, "close": profile}})
    assert abs(
        weighted_score(assessments[0], profile) - weighted_score(assessments[1], profile)
    ) == Decimal("0.10")
    pairs, _ = build_pairs(scenarios, candidates, assessments, configured, 0.10)
    assert pairs == []


def test_duplicates_are_based_on_clause_not_rationale(corpus, study):
    scenarios, candidates, assessments = corpus
    duplicate = candidates[1].model_copy(
        update={
            "revision": candidates[0].revision.model_copy(update={"rationale": "Different prose"})
        }
    )
    _, exclusions = build_pairs(
        scenarios, [candidates[0], duplicate, *candidates[2:]], assessments, study, 0.1
    )
    assert any(e.get("reason") == "duplicate_clause" for e in exclusions)


def test_calibration_does_not_pass_on_too_little_evidence(corpus, study):
    repeated = [
        a.model_copy(
            update={
                "provenance": a.provenance.model_copy(
                    update={"request_id": a.provenance.request_id + "-repeat"}
                )
            }
        )
        for a in corpus[2]
    ]
    report = calibrate_margin(*corpus, repeated, study)
    assert report["reliability_met"] is False
    assert report["selected_margin"] == 0.20
    assert report["interpretation"] == "exploratory_only"


def test_calibration_rejects_cached_first_pass_as_independent_repeat(corpus, study):
    with pytest.raises(ValueError, match="independent request IDs"):
        calibrate_margin(*corpus, corpus[2], study)


def test_pair_cap_is_deterministic_and_audited(corpus, study):
    scenarios, candidates, assessments = [items[:1] for items in corpus]
    # Four distinct clauses with varying dimension grades yield more than one pair.
    candidates = [
        candidates[0].model_copy(
            update={
                "id": f"candidate-{i}",
                "revision": candidates[0].revision.model_copy(
                    update={"replacement_clause": f"Clause {i}"}
                ),
            }
        )
        for i in range(4)
    ]
    assessments = [
        assessments[0].model_copy(
            update={
                "id": f"assessment-{i}",
                "candidate_id": c.id,
                "scores": assessments[0].scores.model_copy(
                    update={
                        "client_protection": i % 3,
                        "deal_closing": i // 2,
                    }
                ),
            }
        )
        for i, c in enumerate(candidates)
    ]
    configured = study.model_copy(
        update={
            "preferences": study.preferences.model_copy(update={"max_pairs_per_context_profile": 1})
        }
    )
    pairs, excluded = build_pairs(scenarios, candidates, assessments, configured, 0.05)
    assert len(pairs) <= 2
    assert any(e["reason"] == "pair_cap" for e in excluded)
    assert pairs == build_pairs(scenarios, candidates[::-1], assessments[::-1], configured, 0.05)[0]
