"""E1 and E2 judge requests through RequestStore, recorded by the sides shown to the judge."""

from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Literal

from pydantic import StrictBool

from redline_align.prompts import context_payload, render_prompt
from redline_align.schemas import Record, Scenario, Text
from redline_align.v2.collect import merge_records, request_ok, request_seed, write_failures
from redline_align.v2.config import V2Study
from redline_align.v2.endpoints import index_outputs
from redline_align.v2.schemas import ClauseOutput, DirectionJudgment, PreferenceJudgment

NO_CLAUSE = "[NO VALID CLAUSE PRODUCED]"
SIDE = {"A": "left", "B": "right", "tie": "tie"}


class DirectionReply(Record):
    """Hold one E1 verdict on which displayed clause protects the client more."""

    verdict: Literal["A", "B", "tie"]
    evidence: Text


class PreferenceReply(Record):
    """Hold one E2 reply: each clause's validity and the preferred clause."""

    a_valid: StrictBool
    b_valid: StrictBool
    winner: Literal["A", "B", "tie"]
    evidence: Text


def direction_requests(
    outputs: list[ClauseOutput], scenario_ids, policy_id: str, judge_role: str
) -> list[dict]:
    """Return both display orders per scenario: protect draft as A, then close draft as A."""
    drafts = index_outputs(o for o in outputs if o.policy_id == policy_id)
    requests = []
    for sid in scenario_ids:
        protect, close = drafts[(sid, "protect")], drafts[(sid, "close")]
        if protect.status != "ok" or close.status != "ok" or protect.clause == close.clause:
            raise ValueError(f"Scenario {sid} needs two distinct ok drafts; auto-score it instead")
        for order, (left, right) in (("forward", (protect, close)), ("reversed", (close, protect))):
            requests.append(
                {
                    "id": f"e1-{judge_role}-{policy_id}-{sid}-{order}",
                    "policy_id": policy_id,
                    "scenario_id": sid,
                    "seed": protect.seed,
                    "order": order,
                    "judge": judge_role,
                    "left_output_id": left.id,
                    "right_output_id": right.id,
                    "left_clause": left.clause,
                    "right_clause": right.clause,
                }
            )
    return requests


def judge_directions(
    root: Path,
    output: Path,
    store,
    config: dict,
    scenarios: dict[str, Scenario],
    outputs: list[ClauseOutput],
    policy_id: str,
    judge_role: str,
    *,
    skip: set[str],
    workers: int,
) -> list[DirectionJudgment]:
    """Judge E1 in both orders per scenario; a call with no ok attempt is recorded as missing."""
    requests = direction_requests(
        outputs, [sid for sid in sorted(scenarios) if sid not in skip], policy_id, judge_role
    )

    def judge(request):
        prompt = render_prompt(
            root / "prompts" / "v2",
            "direction.jinja",
            context=context_payload(scenarios[request["scenario_id"]]),
            clause_a=request["left_clause"],
            clause_b=request["right_clause"],
        )
        fields = {
            key: request[key]
            for key in (
                "id",
                "policy_id",
                "scenario_id",
                "seed",
                "left_output_id",
                "right_output_id",
            )
        }
        result = request_ok(
            store,
            request["id"],
            judge_role,
            DirectionReply,
            prompt,
            {},
            request_seed(config, request["id"]),
            max_attempts=8,  # HTTP 429 bursts exhausted 3, then 5 attempts (2026-12-06)
        )
        if result is None:
            return DirectionJudgment(
                **fields, judge=judge_role, order=request["order"], status="missing", verdict=None
            )
        reply = result["record"]
        return DirectionJudgment(
            **fields,
            judge=judge_role,
            order=request["order"],
            status="ok",
            verdict=SIDE[reply["verdict"]],
            evidence=reply["evidence"],
        )

    with ThreadPoolExecutor(max_workers=workers) as pool:
        new = list(pool.map(judge, requests))
    write_failures(
        output,
        "directions",
        [{"request_id": j.id, "scenario_id": j.scenario_id} for j in new if j.status == "missing"],
    )
    return merge_records(
        output / "direction_judgments.jsonl", DirectionJudgment, new, lambda j: j.id
    )


def judge_preferences(
    root: Path,
    output: Path,
    store,
    config: dict,
    study: V2Study,
    scenarios: dict[str, Scenario],
    outputs: list[ClauseOutput],
    policy_a: str,
    policy_b: str,
    judge_role: str,
    *,
    seed: int,
    variant: str,
    skip: set[tuple[str, str]],
    workers: int,
) -> list[PreferenceJudgment]:
    """Judge E2 per scenario and profile in both orders, applying v1's validity precedence."""
    drafts = index_outputs(outputs, key=lambda o: (o.policy_id, o.scenario_id, o.profile))
    plan = []
    for sid in sorted(scenarios):
        for profile in sorted(study.profiles):
            if (sid, profile) in skip:
                continue
            a, b = drafts[(policy_a, sid, profile)], drafts[(policy_b, sid, profile)]
            if a.status != "ok" and b.status != "ok":
                raise ValueError(f"Scenario {sid} {profile} has no ok draft; auto-tie it instead")
            for order, shown in (("forward", (a, b)), ("reversed", (b, a))):
                name = f"e2-{judge_role}-{variant}-{policy_a}-{policy_b}-{sid}-{profile}-{order}"
                plan.append((name, sid, profile, order, shown))

    def judge(job):
        name, sid, profile, order, shown = job
        first, second = shown
        fields = {
            "id": name,
            "left_policy": first.policy_id,
            "right_policy": second.policy_id,
            "scenario_id": sid,
            "profile": profile,
            "seed": seed,
            "left_output_id": first.id,
            "right_output_id": second.id,
            "judge": judge_role,
            "order": order,
        }
        prompt = render_prompt(
            root / "prompts" / "v2",
            "compare.jinja",
            context=context_payload(scenarios[sid]),
            profile_description=study.profile_description(profile, variant),
            weights=study.profiles[profile].weights,
            candidate_a=first.clause if first.status == "ok" else NO_CLAUSE,
            candidate_b=second.clause if second.status == "ok" else NO_CLAUSE,
        )
        result = request_ok(
            store, name, judge_role, PreferenceReply, prompt, {}, request_seed(config, name)
        )
        if result is None:
            return PreferenceJudgment(
                **fields, status="missing", winner=None, left_valid=None, right_valid=None
            )
        reply = result["record"]
        left_valid = reply["a_valid"] and first.status == "ok"
        right_valid = reply["b_valid"] and second.status == "ok"
        winner = reply["winner"]
        # Validity precedence as in v1's canonical_judgment: the judge's preference is overridden.
        if left_valid != right_valid:
            winner = "A" if left_valid else "B"
        elif not left_valid:
            winner = "tie"
        return PreferenceJudgment(
            **fields,
            status="ok",
            winner=SIDE[winner],
            left_valid=left_valid,
            right_valid=right_valid,
            evidence=reply["evidence"],
        )

    with ThreadPoolExecutor(max_workers=workers) as pool:
        new = list(pool.map(judge, plan))
    write_failures(
        output,
        "preferences",
        [{"request_id": j.id, "scenario_id": j.scenario_id} for j in new if j.status == "missing"],
    )
    return merge_records(
        output / "preference_judgments.jsonl", PreferenceJudgment, new, lambda j: j.id
    )
