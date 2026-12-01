from collections import Counter

import pytest

from redline_align.data.preferences import build_pairs
from redline_align.prompts import context_payload, render_prompt
from redline_align.training.dataset import build_training_views


def test_arms_preserve_pairs_and_pooled_conflicts(corpus, study, root):
    scenarios, candidates, _ = corpus
    pairs, _ = build_pairs(*corpus, study, 0.1)
    splits = {s.id: "train" for s in scenarios}
    views, _ = build_training_views(
        scenarios, candidates, pairs, splits, study, root / "prompts", seed=17
    )
    for index, row in enumerate(views["conditional"]):
        for arm in ("pooled", "shuffled"):
            other = views[arm][index]
            for field in ("pair_id", "chosen", "rejected"):
                assert row[field] == other[field]
    assert Counter(r["prompt_profile"] for r in views["conditional"]) == Counter(
        r["prompt_profile"] for r in views["shuffled"]
    )
    rows = [r for r in views["pooled"] if r["scenario_id"] == scenarios[0].id]
    assert rows[0]["prompt"] == rows[1]["prompt"]
    assert rows[0]["chosen"] == rows[1]["rejected"]
    assert rows[0]["rejected"] == rows[1]["chosen"]


def test_length_filter_removes_pair_from_all_arms(corpus, study, root):
    scenarios, candidates, _ = corpus
    pairs, _ = build_pairs(*corpus, study, 0.1)

    def length(prompt, completion):
        return 4000 if study.profiles["protect"].description in prompt[0]["content"] else 100

    views, exclusions = build_training_views(
        scenarios,
        candidates,
        pairs,
        {s.id: "train" for s in scenarios},
        study,
        root / "prompts",
        seed=17,
        sequence_length=length,
    )
    assert all(rows == [] for rows in views.values())
    assert len(exclusions) == len(pairs)


def test_training_export_rejects_test_pairs(corpus, study, root):
    scenarios, candidates, _ = corpus
    pairs, _ = build_pairs(*corpus, study, 0.1)
    with pytest.raises(ValueError, match="does not belong"):
        build_training_views(
            scenarios,
            candidates,
            pairs,
            {s.id: "test" for s in scenarios},
            study,
            root / "prompts",
            seed=17,
        )


def test_candidate_prompt_exposes_only_context_and_variation(corpus, study, root):
    text = render_prompt(
        root / "prompts",
        "candidate.jinja",
        context=context_payload(corpus[0][0]),
        strategy="protective",
    )
    for profile in study.profiles.values():
        assert profile.description not in text
    assert "fixture-01" not in text
    assert corpus[0][0].original_clause in text


def test_pilot_pairs_are_excluded_even_if_assigned_to_training(corpus, study, root):
    scenarios, candidates, _ = corpus
    pairs, _ = build_pairs(*corpus, study, 0.1)
    pairs[0] = pairs[0].model_copy(update={"scenario_id": "pilot-v2-scenario"})
    with pytest.raises(ValueError, match="Pilot records are excluded"):
        build_training_views(
            scenarios,
            candidates,
            pairs,
            {s.id: "train" for s in scenarios},
            study,
            root / "prompts",
            seed=17,
        )
