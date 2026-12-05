"""Build matched prompt-completion datasets without loading a GPU model."""

import random
from collections.abc import Callable
from pathlib import Path

from redline_align.artifacts import canonical_json
from redline_align.config import Study
from redline_align.data.splits import validate_partitions
from redline_align.prompts import context_payload, render_prompt
from redline_align.schemas import Candidate, PreferencePair, Scenario, Split


def build_training_views(
    scenarios: list[Scenario],
    candidates: list[Candidate],
    pairs: list[PreferencePair],
    assignments: dict[str, Split],
    study: Study,
    prompt_dir: Path,
    *,
    seed: int,
    split: str = "train",
    sequence_length: Callable[[list[dict], list[dict]], int] | None = None,
    max_sequence_length: int = 3072,
) -> tuple[dict[str, list[dict]], list[dict]]:
    """Render all arms from the same ordered pair records.

    Pass a tokenizer-based length callback before real training. If any possible
    profile prompt or completion exceeds the budget, remove the pair in every arm.
    The shuffled control permutes observed labels without changing their counts.
    """
    if split not in {"train", "validation"}:
        raise ValueError("Test data cannot be exported as a training/validation dataset")
    if any(pair.scenario_id.startswith("pilot-") for pair in pairs):
        raise ValueError("Pilot records are excluded from study training and validation exports")
    validate_partitions(scenarios, assignments)
    if len({p.id for p in pairs}) != len(pairs):
        raise ValueError("Duplicate pair IDs")
    contexts = {s.id: s for s in scenarios}
    outputs = {c.id: c for c in candidates}
    if len(outputs) != len(candidates):
        raise ValueError("Duplicate candidate IDs")
    eligible, exclusions = [], []
    prompts: dict[tuple[str, str], list[dict]] = {}
    for pair in sorted(pairs, key=lambda p: p.id):
        if pair.scenario_id not in assignments or assignments[pair.scenario_id] != split:
            raise ValueError(f"Pair {pair.id} does not belong to requested split {split}")
        scenario = contexts[pair.scenario_id]
        if pair.transaction_id != scenario.transaction_id:
            raise ValueError("Pair transaction does not match its scenario")
        for candidate_id in (pair.chosen_id, pair.rejected_id):
            if candidate_id not in outputs or outputs[candidate_id].scenario_id != scenario.id:
                raise ValueError("Pair candidates must belong to the same scenario")
        completions = {
            field: [{"role": "assistant", "content": canonical_json(outputs[cid].revision)}]
            for field, cid in (("chosen", pair.chosen_id), ("rejected", pair.rejected_id))
        }
        for profile_id in [*study.profiles, "unspecified"]:
            description = (
                "Client priorities are unspecified."
                if profile_id == "unspecified"
                else study.profiles[profile_id].description
            )
            prompts[(pair.id, profile_id)] = [
                {
                    "role": "user",
                    "content": render_prompt(
                        prompt_dir,
                        "policy.jinja",
                        context=context_payload(scenario),
                        profile_description=description,
                    ),
                }
            ]
        if sequence_length is not None and any(
            sequence_length(prompts[(pair.id, profile_id)], completion) > max_sequence_length
            for profile_id in [*study.profiles, "unspecified"]
            for completion in completions.values()
        ):
            exclusions.append({"pair_id": pair.id, "reason": "overlength_in_at_least_one_view"})
            continue
        eligible.append((pair, completions))
    rng = random.Random(seed)
    rng.shuffle(eligible)
    shuffled_profiles = [pair.profile for pair, _ in eligible]
    random.Random(seed + 1).shuffle(shuffled_profiles)
    result: dict[str, list[dict]] = {arm: [] for arm in ("conditional", "pooled", "shuffled")}
    for (pair, completions), shuffled_profile in zip(eligible, shuffled_profiles, strict=True):
        for arm, profile in (
            ("conditional", pair.profile),
            ("pooled", "unspecified"),
            ("shuffled", shuffled_profile),
        ):
            result[arm].append(
                {
                    "pair_id": pair.id,
                    "scenario_id": pair.scenario_id,
                    "label_profile": pair.profile,
                    "prompt_profile": profile,
                    "prompt": prompts[(pair.id, profile)],
                    **completions,
                }
            )
    return result, exclusions
