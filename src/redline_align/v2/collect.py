"""v2 scenario, menu, assessment and ranking collection through RequestStore."""

import json
import random
import string
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from functools import cache
from itertools import product
from pathlib import Path
from typing import Literal

from pydantic import model_validator

from redline_align.artifacts import digest, read_jsonl, write_json, write_jsonl
from redline_align.collection import TOPICS
from redline_align.data.scenario_specs import ScenarioSpec
from redline_align.data.splits import assign_splits, find_near_duplicates, scenario_fingerprint
from redline_align.prompts import context_payload, render_prompt
from redline_align.schemas import Assessment, Record, Revision, Scenario, ScenarioAudit, Text
from redline_align.v2.config import V2Study, training_judge_roles
from redline_align.v2.schemas import JudgeAssessment, MenuCandidate, Ranking


def request_seed(config: dict, request_id: str) -> int:
    """Seed of one logical request, from its id so that list position cannot change it."""
    return config["seed"] + int(digest(request_id)[:8], 16) % 1_000_000


def request_ok(
    store,
    request_id: str,
    role: str,
    schema,
    prompt: str,
    local: dict,
    seed: int,
    max_attempts=3,
    accept: Callable[[dict], bool] | None = None,
) -> dict | None:
    """Return the first ok, accepted result of up to max_attempts attempts, each with its own id."""
    for attempt in range(1, max_attempts + 1):
        result = store.request(
            f"{request_id}/a{attempt}", role, schema, prompt, local, seed + attempt
        )
        if result["status"] == "ok" and (accept is None or accept(result["record"])):
            return result
    return None


def write_failures(output: Path, stage: str, failed: list[dict]) -> None:
    """Record every logical call of a stage that has no ok attempt, sorted by request id."""
    write_json(output / f"{stage}_failures.json", sorted(failed, key=lambda f: f["request_id"]))


def stored(path: Path, schema) -> list:
    """Return the rows already recorded in a JSONL file, or an empty list."""
    return read_jsonl(path, schema) if path.exists() else []


def merge_records(path: Path, schema, rows: list, key) -> list:
    """Rewrite a JSONL output merged by key: new rows replace recorded rows, others are kept."""
    merged = {key(row): row for row in stored(path, schema)}
    merged.update((key(row), row) for row in rows)
    result = list(merged.values())
    write_jsonl(path, result)
    return result


def coverage_slots(study: V2Study) -> list[dict]:
    """Fix the decisions per family with their topic and represented role before generation."""
    total = sum(study.split_counts.values())
    if total % len(study.issue_families):
        raise ValueError("Decisions must divide evenly across issue families")
    per_family = total // len(study.issue_families)
    return [
        {
            "id": f"{family}-{index + 1:03d}",
            "issue_family": family,
            "topic": TOPICS[family][index % len(TOPICS[family])],
            "represented_role": "supplier" if (index + index // 10) % 2 == 0 else "customer",
            "variant": index // len(TOPICS[family]) + 1,
        }
        for index in range(per_family)
        for family in study.issue_families
    ]


def collect_scenarios(root, output, store, config, study, *, workers) -> list[Scenario]:
    """Fill each v2 slot within its attempt bound, keeping one disposition file per slot."""
    slots = coverage_slots(study)

    def collect(slot):
        disposition = output / "scenario_slots" / f"{slot['id']}.json"
        if disposition.exists():
            return json.loads(disposition.read_text())
        attempts = []
        for attempt in range(1, config["max_scenario_attempts_per_slot"] + 1):
            sid = f"{config['collection_id']}-{slot['id']}-a{attempt}"
            generated = store.request(
                sid + "/specification",
                "scenario_generator",
                ScenarioSpec,
                render_prompt(root / "prompts", "scenario_spec.jinja", slot=slot),
                {"id": sid, "issue_family": slot["issue_family"]},
                request_seed(config, sid + "/specification"),
            )
            reason, row = "generation_failed", None
            if generated["status"] == "ok":
                spec = ScenarioSpec.model_validate(generated["record"])
                party = next(p for p in spec.parties if p.id == spec.represented_party)
                if party.role != slot["represented_role"]:
                    reason = "represented_role_mismatch"
                else:
                    row = spec.render(sid)
                    audit = store.request(
                        sid + "/audit",
                        "training_judge",
                        ScenarioAudit,
                        render_prompt(
                            root / "prompts", "scenario_audit.jinja", context=context_payload(row)
                        ),
                        {"id": sid + "-audit", "scenario_id": sid},
                        request_seed(config, sid + "/audit"),
                    )
                    if audit["status"] == "ok":
                        accepted = ScenarioAudit.model_validate(audit["record"]).accepted
                        reason = "accepted" if accepted else "audit_flagged"
                    else:
                        reason = "audit_failed"
            attempts.append({"scenario_id": sid, "disposition": reason})
            if reason == "accepted":
                break
        else:
            row = None
        result = {
            "slot": slot,
            "attempts": attempts,
            "scenario": row.model_dump() if row else None,
        }
        write_json(disposition, result)
        return result

    with ThreadPoolExecutor(max_workers=workers) as pool:
        results = list(pool.map(collect, slots))
    scenarios = [Scenario.model_validate(item["scenario"]) for item in results if item["scenario"]]
    write_jsonl(output / "scenarios.jsonl", scenarios)
    write_json(output / "scenario_dispositions.json", results)
    return scenarios


def _three_way_counts(counts: dict[str, int]) -> dict[str, int]:
    """Count validation as validation plus pilot, since v1's assign_splits knows three splits."""
    return {
        "train": counts["train"],
        "validation": counts["validation"] + counts["pilot"],
        "test": counts["test"],
    }


def _carve_pilot(
    assignments: dict[str, str], scenarios: list[Scenario], study: V2Study
) -> dict[str, str]:
    """Move the pilot count out of validation: equal share per family, seeded, sorted ids."""
    families = {s.id: s.issue_family for s in scenarios}
    base, extra = divmod(study.split_counts["pilot"], len(study.issue_families))
    rng = random.Random(study.split_seed)
    carved = dict(assignments)
    for index, family in enumerate(study.issue_families):
        ids = sorted(
            sid
            for sid, split in assignments.items()
            if split == "validation" and families[sid] == family
        )
        quota = base + (1 if index < extra else 0)  # [GUESS] leftovers go to the first families
        if quota > len(ids):
            raise ValueError(f"{family!r} has {len(ids)} validation scenarios, needs {quota}")
        rng.shuffle(ids)
        carved.update(dict.fromkeys(ids[:quota], "pilot"))
    return carved


def screen_and_split(
    output: Path, scenarios: list[Scenario], study: V2Study, prior: list[Scenario]
) -> dict | None:
    """Screen new scenarios against themselves and prior ones, then freeze the split if clean."""
    new_ids = {s.id for s in scenarios}
    if new_ids & {s.id for s in prior}:
        raise ValueError("Scenario IDs collide with prior scenarios")
    prior_prints = {scenario_fingerprint(s) for s in prior}
    prints = {scenario_fingerprint(s) for s in scenarios}
    # Rows beyond the first of each new fingerprint, plus rows that repeat a prior scenario.
    exact = len(scenarios) - len(prints - prior_prints)
    flags = [
        match
        for match in find_near_duplicates([*scenarios, *prior])
        if {match["left"], match["right"]} & new_ids
    ]
    complete = len(scenarios) == sum(study.split_counts.values())
    review = {
        "complete": complete,
        "prior_scenarios": len(prior),
        "exact_duplicates": exact,
        "near_duplicate_flags": flags,
        "label_collection_allowed": complete and not exact and not flags,
        "note": "Flagged duplicates require recorded author review before labels.",
    }
    write_json(output / "scenario_screen.json", review)
    if not review["label_collection_allowed"]:
        return None
    assignments = _carve_pilot(
        assign_splits(scenarios, _three_way_counts(study.split_counts), study.split_seed),
        scenarios,
        study,
    )
    path = output / "splits.json"
    if path.exists() and json.loads(path.read_text()) != assignments:
        raise ValueError("Frozen scenario split changed")
    write_json(path, assignments)
    return assignments


def collect_menu(root, output, store, config, study, scenarios, *, workers) -> list[MenuCandidate]:
    """Generate every strategy from every generator role for each scenario, profile-blind."""
    grid = [
        (role, strategy) for role in study.menu.generators for strategy in study.menu.strategies
    ]
    jobs = [
        (scenario, n + 1, role, strategy)
        for scenario in scenarios
        for n, (role, strategy) in enumerate(grid)
    ]
    failed: list[dict] = []

    def generate(job):
        scenario, number, role, strategy = job
        cid = f"{scenario.id}-c{number}"
        result = request_ok(
            store,
            cid,
            role,
            Revision,
            render_prompt(
                root / "prompts" / "v2",
                "candidate.jinja",
                context=context_payload(scenario),
                strategy=strategy,
            ),
            {},
            request_seed(config, cid),
        )
        if result is None:
            failed.append({"request_id": cid, "scenario_id": scenario.id, "generator": role})
            return None
        return MenuCandidate(
            id=cid,
            scenario_id=scenario.id,
            revision=Revision.model_validate(result["record"]),
            strategy=strategy,
            generator=role,
            provenance=result["provenance"],
        )

    with ThreadPoolExecutor(max_workers=workers) as pool:
        candidates = [row for row in pool.map(generate, jobs) if row is not None]
    write_failures(output, "menu", failed)
    return merge_records(output / "menu.jsonl", MenuCandidate, candidates, key=lambda c: c.id)


def collect_assessments(
    root,
    output,
    store,
    config,
    study,
    collection,
    scenarios,
    candidates,
    *,
    passes: list[int],
    workers,
) -> list[JudgeAssessment]:
    """Grade every candidate with each training judge and pass; replayed calls cost nothing."""
    judges = training_judge_roles(study, collection)
    contexts = {s.id: s for s in scenarios}
    path = output / "assessments.jsonl"
    jobs = [
        (candidate, judge, pass_index)
        for candidate in candidates
        for judge in judges
        for pass_index in passes
    ]
    failed: list[dict] = []

    def grade(job):
        candidate, judge, pass_index = job
        scenario = contexts[candidate.scenario_id]
        name = f"{candidate.id}-{judge}-pass-{pass_index}"
        expected = {c.id for c in scenario.hard_constraints}

        def covered(record: dict) -> bool:
            ok = {c["constraint_id"] for c in record["constraint_checks"]} == expected
            if not ok:
                write_json(
                    output / "invalid_assessments" / f"{name}.json",
                    {"reason": "constraint_coverage_mismatch", "record": record},
                )
            return ok

        rid = f"assess/{name}"
        result = request_ok(
            store,
            rid,
            judge,
            Assessment,
            render_prompt(
                root / "prompts" / "v2",
                "score.jinja",
                context=context_payload(scenario),
                revision=candidate.revision.model_dump(),
            ),
            {"id": name, "candidate_id": candidate.id},
            request_seed(config, rid),
            # Five logical attempts: on 2026-12-06 HTTP 429 bursts exhausted all three attempts
            # of 35 pilot gradings. Earlier attempts are cached, so only missing grades are retried.
            max_attempts=5,
            accept=covered,
        )
        if result is None:
            failed.append(
                {
                    "request_id": rid,
                    "scenario_id": candidate.scenario_id,
                    "candidate_id": candidate.id,
                    "judge": judge,
                    "pass_index": pass_index,
                }
            )
            return None
        return JudgeAssessment(
            judge=judge,
            pass_index=pass_index,
            assessment=Assessment.model_validate(result["record"]),
        )

    with ThreadPoolExecutor(max_workers=workers) as pool:
        new = [row for row in pool.map(grade, jobs) if row is not None]
    write_failures(output, "assessments", failed)
    return merge_records(
        path, JudgeAssessment, new, key=lambda r: (r.assessment.candidate_id, r.judge, r.pass_index)
    )


@cache
def ranking_reply(count: int) -> type[Record]:
    """Return the reply schema for ranking count letters; a non-permutation fails validation."""
    letters = tuple(string.ascii_uppercase[:count])

    class RankingReply(Record):
        """Hold one listwise ranking of the shown letters, best first."""

        ranking: list[Literal[letters]]
        evidence: Text

        @model_validator(mode="after")
        def permutation(self) -> "RankingReply":
            if sorted(self.ranking) != sorted(letters):
                raise ValueError("The ranking must list every shown letter exactly once")
            return self

    return RankingReply


def collect_rankings(
    root,
    output,
    store,
    config,
    study,
    scenarios,
    valid_ids: dict[str, list[str]],
    *,
    variant,
    repeats: list[int],
    orders=("forward", "reversed"),
    workers,
) -> list[Ranking]:
    """Rank each menu of two or more valid candidates per profile, repeat and display order."""
    contexts = {s.id: s for s in scenarios}
    clauses = {
        c.id: c.revision.replacement_clause for c in stored(output / "menu.jsonl", MenuCandidate)
    }
    judge = study.judges.ranking
    plan = []
    for sid, ids in sorted(valid_ids.items()):
        if len(ids) < 2:
            continue
        for repeat in repeats:
            # A seeded shuffle per (scenario, repeat) moves different candidates to the edges.
            forward = sorted(ids)
            random.Random(digest([config["seed"], sid, repeat])).shuffle(forward)
            for profile, order in product(sorted(study.profiles), orders):
                shown = forward if order == "forward" else forward[::-1]
                name = f"rank-{sid}-{profile}-{variant}-{order}-r{repeat}-{digest(shown)[:12]}"
                plan.append((name, sid, shown, profile, repeat, order))
    failed: list[dict] = []

    def rank(job):
        name, sid, shown, profile, repeat, order = job
        letters = string.ascii_uppercase[: len(shown)]
        result = request_ok(
            store,
            name,
            judge,
            ranking_reply(len(shown)),
            render_prompt(
                root / "prompts" / "v2",
                "rank.jinja",
                context=context_payload(contexts[sid]),
                profile={
                    "description": study.profile_description(profile, variant),
                    "weights": study.profiles[profile].weights,
                },
                candidates=[
                    {"letter": letter, "clause": clauses[cid]}
                    for letter, cid in zip(letters, shown, strict=True)
                ],
            ),
            {},
            request_seed(config, name),
            max_attempts=5,  # see collect_assessments: HTTP 429 bursts on 2026-12-06
        )
        if result is None:
            failed.append({"request_id": name, "scenario_id": sid})
            return None
        ranked = [shown[letters.index(letter)] for letter in result["record"]["ranking"]]
        return Ranking(
            id=name,
            scenario_id=sid,
            profile=profile,
            variant=variant,
            order=order,
            repeat=repeat,
            judge=judge,
            ranked_ids=ranked,
        )

    with ThreadPoolExecutor(max_workers=workers) as pool:
        new = [row for row in pool.map(rank, plan) if row is not None]
    write_failures(output, "rankings", failed)
    return merge_records(output / "rankings.jsonl", Ranking, new, key=lambda r: r.id)
