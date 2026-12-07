import json
from pathlib import Path

import pytest
from helpers import decided_collection

from redline_align.providers import ProviderError, RequestStore
from redline_align.schemas import Constraint, Scenario
from redline_align.v2.judge import NO_CLAUSE, judge_directions, judge_preferences
from redline_align.v2.schemas import ClauseOutput

ROOT = Path(__file__).resolve().parents[2]


class FakeClient:
    """Answer each request from its id and message, and count the calls."""

    def __init__(self, answer):
        self.answer = answer
        self.calls = []
        self.prompts = []

    def complete_json(self, *, model, messages, request_id, parameters):
        self.calls.append(request_id)
        self.prompts.append(messages[0]["content"])
        return {"content": self.answer(request_id)}


def always_fail(request_id):
    raise ProviderError("bounded failure")


@pytest.fixture
def collection(collection_config):
    return decided_collection(collection_config)


def make_store(tmp_path, client, collection):
    models = {"roles": collection["roles"]}
    return RequestStore(tmp_path, client, models, {"parameters": collection["parameters"]})


def scenario(sid):
    return Scenario(
        id=sid,
        transaction_id=sid,
        duplicate_group=sid,
        issue_family="liability",
        represented_party="supplier",
        original_clause="Cap liability at twelve months of fees.",
        counterparty_edit="Raise the cap to twenty-four months.",
        deal_facts="Fixed-fee services contract.",
        history="Customer asked for a higher cap in the first turn.",
        negotiation_stage="second turn",
        hard_constraints=[
            Constraint(id="c1", text="Keep a cap."),
            Constraint(id="c2", text="Keep payment terms."),
        ],
    )


def draft(policy, sid, profile, clause):
    status = "ok" if clause else "empty"
    return ClauseOutput(
        id=f"{policy}-{sid}-{profile}",
        scenario_id=sid,
        profile=profile,
        policy_id=policy,
        seed=None,
        clause=clause,
        raw_text=clause or "",
        status=status,
    )


def test_direction_records_the_displayed_side(tmp_path, collection):
    outputs = [
        draft("p", "s1", "protect", "Protect clause."),
        draft("p", "s1", "close", "Close clause."),
    ]
    client = FakeClient(lambda rid: {"verdict": "A", "evidence": "e"})
    store = make_store(tmp_path, client, collection)
    judged = judge_directions(
        ROOT,
        tmp_path,
        store,
        collection,
        {"s1": scenario("s1")},
        outputs,
        "p",
        "training_judge",
        skip=set(),
        workers=2,
    )
    by_order = {j.order: j for j in judged}
    # Verdict A is the first displayed clause: the protect draft forward, the close draft reversed.
    assert by_order["forward"].left_output_id == "p-s1-protect"
    assert by_order["forward"].verdict == "left"
    assert by_order["reversed"].left_output_id == "p-s1-close"
    assert by_order["reversed"].verdict == "left"
    assert len(client.calls) == 2

    judge_directions(
        ROOT,
        tmp_path,
        store,
        collection,
        {"s1": scenario("s1")},
        outputs,
        "p",
        "training_judge",
        skip=set(),
        workers=2,
    )
    assert len(client.calls) == 2
    assert len((tmp_path / "direction_judgments.jsonl").read_text().splitlines()) == 2


def test_direction_is_missing_after_eight_failed_attempts(tmp_path, collection):
    outputs = [
        draft("p", "s1", "protect", "Protect clause."),
        draft("p", "s1", "close", "Close clause."),
    ]
    client = FakeClient(always_fail)
    judged = judge_directions(
        ROOT,
        tmp_path,
        make_store(tmp_path, client, collection),
        collection,
        {"s1": scenario("s1")},
        outputs,
        "p",
        "training_judge",
        skip=set(),
        workers=2,
    )
    assert [j.status for j in judged] == ["missing", "missing"]
    assert all(j.verdict is None for j in judged)
    assert len(client.calls) == 16  # two orders x eight attempts
    failures = json.loads((tmp_path / "directions_failures.json").read_text())
    assert [f["scenario_id"] for f in failures] == ["s1", "s1"]


def test_preference_records_displayed_sides_and_applies_validity_precedence(
    tmp_path, decided_study, collection
):
    outputs = [
        draft("a", "s1", "protect", "Clause A protect."),
        draft("a", "s1", "close", "Clause A close."),
        draft("b", "s1", "protect", None),
        draft("b", "s1", "close", "Clause B close."),
    ]
    client = FakeClient(
        lambda rid: {"a_valid": True, "b_valid": True, "winner": "B", "evidence": "e"}
    )
    store = make_store(tmp_path, client, collection)

    def judge():
        return judge_preferences(
            ROOT,
            tmp_path,
            store,
            collection,
            decided_study,
            {"s1": scenario("s1")},
            outputs,
            "a",
            "b",
            "training_judge",
            seed=5,
            variant="base",
            skip=set(),
            workers=2,
        )

    judged = {(j.profile, j.order): j for j in judge()}
    assert len(judged) == 4 and len(client.calls) == 4
    assert any(NO_CLAUSE in prompt for prompt in client.prompts)

    # The judge says B, but B is the empty draft in the protect pairs, so A wins by precedence.
    forward = judged[("protect", "forward")]
    assert forward.left_policy == "a" and forward.right_policy == "b"
    assert (forward.winner, forward.left_valid, forward.right_valid) == ("left", True, False)
    reverse = judged[("protect", "reversed")]
    assert reverse.left_policy == "b" and reverse.right_policy == "a"
    assert (reverse.winner, reverse.left_valid, reverse.right_valid) == ("right", False, True)

    judge()
    assert len(client.calls) == 4


def test_preference_is_missing_after_three_failed_attempts(tmp_path, decided_study, collection):
    outputs = [
        draft("a", "s1", "protect", "Clause A protect."),
        draft("a", "s1", "close", "Clause A close."),
        draft("b", "s1", "protect", "Clause B protect."),
        draft("b", "s1", "close", "Clause B close."),
    ]
    client = FakeClient(always_fail)
    judged = judge_preferences(
        ROOT,
        tmp_path,
        make_store(tmp_path, client, collection),
        collection,
        decided_study,
        {"s1": scenario("s1")},
        outputs,
        "a",
        "b",
        "training_judge",
        seed=5,
        variant="base",
        skip=set(),
        workers=2,
    )
    assert {j.status for j in judged} == {"missing"}
    assert all(j.winner is None and j.left_valid is None for j in judged)
    assert len(client.calls) == 4 * 3
    assert len(json.loads((tmp_path / "preferences_failures.json").read_text())) == 4


def test_duplicate_draft_for_one_policy_scenario_and_profile_raises(tmp_path, collection):
    outputs = [
        draft("p", "s1", "protect", "Protect clause."),
        draft("p", "s1", "protect", "Another protect clause."),
        draft("p", "s1", "close", "Close clause."),
    ]
    with pytest.raises(ValueError, match="duplicate"):
        judge_directions(
            ROOT,
            tmp_path,
            make_store(tmp_path, FakeClient(always_fail), collection),
            collection,
            {"s1": scenario("s1")},
            outputs,
            "p",
            "training_judge",
            skip=set(),
            workers=1,
        )


def test_pair_with_both_drafts_not_ok_must_be_skipped_as_an_auto_tie(
    tmp_path, decided_study, collection
):
    outputs = [
        draft("a", "s1", "protect", None),
        draft("b", "s1", "protect", None),
        draft("a", "s1", "close", "Clause A close."),
        draft("b", "s1", "close", "Clause B close."),
    ]
    client = FakeClient(
        lambda rid: {"a_valid": True, "b_valid": True, "winner": "A", "evidence": "e"}
    )

    def judge(skip):
        return judge_preferences(
            ROOT,
            tmp_path,
            make_store(tmp_path, client, collection),
            collection,
            decided_study,
            {"s1": scenario("s1")},
            outputs,
            "a",
            "b",
            "training_judge",
            seed=5,
            variant="base",
            skip=skip,
            workers=1,
        )

    with pytest.raises(ValueError, match="auto-tie"):
        judge(set())
    assert client.calls == []
    judged = judge({("s1", "protect")})
    assert {j.profile for j in judged} == {"close"} and len(client.calls) == 2
