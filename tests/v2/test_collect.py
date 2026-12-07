import hashlib
import itertools
import json
from collections import Counter
from pathlib import Path

import pytest
from helpers import decided_collection

from redline_align.artifacts import write_jsonl
from redline_align.providers import ProviderError, RequestStore
from redline_align.schemas import Constraint, Provenance, Revision, Scenario
from redline_align.v2.collect import (
    collect_assessments,
    collect_menu,
    collect_rankings,
    coverage_slots,
    request_ok,
    screen_and_split,
)
from redline_align.v2.config import DIMENSIONS
from redline_align.v2.schemas import MenuCandidate

ROOT = Path(__file__).resolve().parents[2]


class FakeClient:
    """Answer each request from its id and message, and count the calls."""

    def __init__(self, answer):
        self.answer = answer
        self.calls = []

    def complete_json(self, *, model, messages, request_id, parameters):
        self.calls.append(request_id)
        return {"content": self.answer(request_id, messages)}


def always_fail(request_id, messages):
    raise ProviderError("bounded failure")


def revision(request_id, messages):
    return {"replacement_clause": f"clause {request_id}", "rationale": "why"}


def grade(request_id, messages):
    return {
        "constraint_checks": [
            {"constraint_id": cid, "status": "pass", "evidence": "clause text"}
            for cid in ("c1", "c2")
        ],
        "factual_support": True,
        "well_formed": True,
        "scores": dict.fromkeys(DIMENSIONS, 1),
        "evidence": dict.fromkeys(DIMENSIONS, "evidence"),
    }


def make_store(tmp_path, client, collection):
    models = {"roles": collection["roles"]}
    return RequestStore(tmp_path, client, models, {"parameters": collection["parameters"]})


def scenario(sid, family="liability", text="Cap liability at twelve months of fees."):
    return Scenario(
        id=sid,
        transaction_id=sid,
        duplicate_group=sid,
        issue_family=family,
        represented_party="supplier",
        original_clause=text,
        counterparty_edit="Raise the cap to twenty-four months.",
        deal_facts="Fixed-fee services contract.",
        history="Customer asked for a higher cap in the first turn.",
        negotiation_stage="second turn",
        hard_constraints=[
            Constraint(id="c1", text="Keep a cap."),
            Constraint(id="c2", text="Keep payment terms."),
        ],
    )


def candidate(cid, sid):
    return MenuCandidate(
        id=cid,
        scenario_id=sid,
        revision=Revision(replacement_clause=f"clause {cid}", rationale="why"),
        strategy="protective",
        generator="candidate_generator_a",
        provenance=Provenance(model="m", request_id=cid, prompt_hash="h", seed=1),
    )


@pytest.fixture
def collection(collection_config):
    return decided_collection(collection_config)


def test_slots_split_each_family_evenly_with_balanced_roles(v2_study):
    slots = coverage_slots(v2_study)
    total = sum(v2_study.split_counts.values())
    assert len(slots) == len({s["id"] for s in slots}) == total
    per_family = total // len(v2_study.issue_families)
    assert Counter(s["issue_family"] for s in slots) == dict.fromkeys(
        v2_study.issue_families, per_family
    )
    roles = Counter((s["issue_family"], s["represented_role"]) for s in slots)
    for family in v2_study.issue_families:
        assert abs(roles[(family, "supplier")] - roles[(family, "customer")]) <= 1


def test_slots_reject_uneven_family_split(v2_study):
    uneven = v2_study.model_copy(
        update={"split_counts": {"train": 241, "pilot": 40, "validation": 40, "test": 60}}
    )
    with pytest.raises(ValueError, match="evenly"):
        coverage_slots(uneven)


def test_menu_subset_then_full_list_keeps_rows_and_does_not_raise(
    tmp_path, decided_study, collection
):
    def fail_one(rid, messages):
        if rid.startswith("s2-c3/"):
            raise ProviderError("bounded failure")
        return revision(rid, messages)

    store = make_store(tmp_path, FakeClient(fail_one), collection)
    s1, s2 = scenario("s1"), scenario("s2", "payment")
    collect_menu(ROOT, tmp_path, store, collection, decided_study, [s2], workers=2)
    menu = collect_menu(ROOT, tmp_path, store, collection, decided_study, [s1, s2], workers=2)
    assert len(menu) == 15 and "s2-c3" not in {m.id for m in menu}
    failures = json.loads((tmp_path / "menu_failures.json").read_text())
    assert [f["request_id"] for f in failures] == ["s2-c3"]


def test_menu_is_four_strategies_by_two_generators(tmp_path, decided_study, collection):
    client = FakeClient(revision)
    store = make_store(tmp_path, client, collection)
    scenarios = [scenario("s1"), scenario("s2", "payment")]
    menu = collect_menu(ROOT, tmp_path, store, collection, decided_study, scenarios, workers=2)
    grid = {
        (generator, strategy)
        for generator in decided_study.menu.generators
        for strategy in decided_study.menu.strategies
    }
    for item in scenarios:
        rows = [m for m in menu if m.scenario_id == item.id]
        assert len({m.id for m in rows}) == 8
        assert {(m.generator, m.strategy) for m in rows} == grid
    assert len(client.calls) == 16


def test_assessments_cover_judges_and_passes_and_rerun_requests_only_missing(
    tmp_path, decided_study, collection
):
    client = FakeClient(grade)
    store = make_store(tmp_path, client, collection)
    scenarios = [scenario("s1")]
    candidates = [candidate("s1-c1", "s1"), candidate("s1-c2", "s1")]

    def assess(passes):
        return collect_assessments(
            ROOT,
            tmp_path,
            store,
            collection,
            decided_study,
            collection,
            scenarios,
            candidates,
            passes=passes,
            workers=2,
        )

    rows = assess([1, 2])
    judges = decided_study.judges.training
    calls = 2 * len(candidates) * len(judges)
    assert {(r.assessment.candidate_id, r.judge, r.pass_index) for r in rows} == {
        (c.id, judge, p) for c in candidates for judge in judges for p in (1, 2)
    }
    assert len(client.calls) == calls
    assert len(assess([1, 2])) == calls and len(client.calls) == calls
    assert len(assess([1, 2, 3])) == 3 * len(candidates) * len(judges)
    assert len(client.calls) == 3 * len(candidates) * len(judges)


def test_assessment_with_a_wrong_constraint_id_is_retried_and_replays_without_calls(
    tmp_path, decided_study, collection
):
    def wrong_first(rid, messages):
        answer = grade(rid, messages)
        if rid.endswith("/a1"):
            answer["constraint_checks"][0]["constraint_id"] = "c9"
        return answer

    client = FakeClient(wrong_first)
    store = make_store(tmp_path, client, collection)
    candidates = [candidate("s1-c1", "s1")]

    def assess():
        return collect_assessments(
            ROOT,
            tmp_path,
            store,
            collection,
            decided_study,
            collection,
            [scenario("s1")],
            candidates,
            passes=[1],
            workers=1,
        )

    judges = decided_study.judges.training
    rows = assess()
    assert len(rows) == len(judges)
    assert len(client.calls) == 2 * len(judges)  # one wrong attempt, one accepted, per judge
    assert json.loads((tmp_path / "assessments_failures.json").read_text()) == []
    assert len(list((tmp_path / "invalid_assessments").glob("*.json"))) == len(judges)
    before = (tmp_path / "assessments.jsonl").read_text()
    assert len(assess()) == len(judges) and len(client.calls) == 2 * len(judges)
    assert (tmp_path / "assessments.jsonl").read_text() == before


def test_changed_scenario_text_on_rerun_raises(tmp_path, decided_study, collection):
    store = make_store(tmp_path, FakeClient(grade), collection)
    candidates = [candidate("s1-c1", "s1")]

    def assess(text):
        return collect_assessments(
            ROOT,
            tmp_path,
            store,
            collection,
            decided_study,
            collection,
            [scenario("s1", text=text)],
            candidates,
            passes=[1],
            workers=1,
        )

    assess("Cap liability at twelve months of fees.")
    with pytest.raises(ValueError, match="changed on resume"):
        assess("Cap liability at six months of fees.")


def test_ranking_with_a_different_valid_set_is_a_new_call(tmp_path, decided_study, collection):
    client = FakeClient(lambda rid, messages: {"ranking": ["A", "B", "C"], "evidence": "e"})
    store = make_store(tmp_path, client, collection)
    candidates = [candidate(f"s1-c{n}", "s1") for n in (1, 2, 3, 4, 5)]
    write_jsonl(tmp_path / "menu.jsonl", candidates)

    def rank(ids):
        return collect_rankings(
            ROOT,
            tmp_path,
            store,
            collection,
            decided_study,
            [scenario("s1")],
            {"s1": ids},
            variant="base",
            repeats=[0],
            workers=2,
        )

    rank([c.id for c in candidates[:3]])
    assert len(client.calls) == 4
    # The second set is a new logical call per ranking; the file keeps the first set's rows too.
    rows = rank([c.id for c in candidates[2:]])
    assert len(client.calls) == 8 and len(rows) == 8
    assert json.loads((tmp_path / "rankings_failures.json").read_text()) == []


def test_display_order_is_seeded_per_repeat_and_reversed_is_its_mirror(
    tmp_path, decided_study, collection
):
    client = FakeClient(lambda rid, messages: {"ranking": list("ABCDEFGH"), "evidence": "e"})
    store = make_store(tmp_path, client, collection)
    scenarios = [scenario(f"s{n}") for n in range(1, 5)]
    candidates = [candidate(f"s{n}-c{k}", f"s{n}") for n in range(1, 5) for k in range(1, 9)]
    write_jsonl(tmp_path / "menu.jsonl", candidates)
    valid = {s.id: [c.id for c in candidates if c.scenario_id == s.id] for s in scenarios}
    rankings = collect_rankings(
        ROOT,
        tmp_path,
        store,
        collection,
        decided_study,
        scenarios,
        valid,
        variant="base",
        repeats=[0, 1],
        workers=2,
    )
    by = {(r.scenario_id, r.profile, r.repeat, r.order): r.ranked_ids for r in rankings}
    first_differs = [
        by[(s.id, "protect", 0, "forward")][0] != by[(s.id, "protect", 1, "forward")][0]
        for s in scenarios
    ]
    assert any(first_differs)
    for s in scenarios:
        for repeat in (0, 1):
            forward = by[(s.id, "protect", repeat, "forward")]
            assert by[(s.id, "protect", repeat, "reversed")] == forward[::-1]
            assert sorted(forward) == sorted(valid[s.id])


def test_position_bias_yields_fewer_than_28_four_of_four_stable_pairs(
    tmp_path, decided_study, collection
):
    # Pure position bias: the judge always ranks the displayed letters A..H in order.
    client = FakeClient(lambda rid, messages: {"ranking": list("ABCDEFGH"), "evidence": "e"})
    store = make_store(tmp_path, client, collection)
    candidates = [candidate(f"s1-c{n}", "s1") for n in range(1, 9)]
    write_jsonl(tmp_path / "menu.jsonl", candidates)
    rankings = collect_rankings(
        ROOT,
        tmp_path,
        store,
        collection,
        decided_study,
        [scenario("s1")],
        {"s1": [c.id for c in candidates]},
        variant="base",
        repeats=[0, 1],
        workers=2,
    )
    protect = [r for r in rankings if r.profile == "protect"]
    assert len(protect) == 4
    stable = 0
    for x, y in itertools.combinations(sorted(c.id for c in candidates), 2):
        sides = {r.ranked_ids.index(x) < r.ranked_ids.index(y) for r in protect}
        stable += len(sides) == 1
    assert stable < 28


def test_request_ok_retries_under_new_request_ids_and_stops_at_first_ok(tmp_path, collection):
    def fail_first(rid, messages):
        return always_fail(rid, messages) if rid.endswith("/a1") else revision(rid, messages)

    client = FakeClient(fail_first)
    store = make_store(tmp_path, client, collection)
    result = request_ok(store, "x", "candidate_generator_a", Revision, "prompt", {}, 17)
    assert result["status"] == "ok"
    assert client.calls == ["x/a1", "x/a2"]


def test_request_ok_gives_up_after_three_attempts_and_does_not_retry_on_rerun(tmp_path, collection):
    client = FakeClient(always_fail)
    store = make_store(tmp_path, client, collection)
    assert request_ok(store, "y", "candidate_generator_a", Revision, "prompt", {}, 17) is None
    assert client.calls == ["y/a1", "y/a2", "y/a3"]
    assert request_ok(store, "y", "candidate_generator_a", Revision, "prompt", {}, 17) is None
    assert len(client.calls) == 3


def test_rankings_map_letters_back_in_both_display_orders(tmp_path, decided_study, collection):
    client = FakeClient(lambda rid, messages: {"ranking": ["C", "A", "B"], "evidence": "e"})
    store = make_store(tmp_path, client, collection)
    candidates = [candidate(f"s1-c{n}", "s1") for n in (1, 2, 3)]
    write_jsonl(tmp_path / "menu.jsonl", candidates)
    rankings = collect_rankings(
        ROOT,
        tmp_path,
        store,
        collection,
        decided_study,
        [scenario("s1")],
        {"s1": [c.id for c in candidates]},
        variant="base",
        repeats=[0],
        workers=2,
    )
    ranked = {(r.profile, r.order): r.ranked_ids for r in rankings}
    # The answer C, A, B picks the third, first, second displayed candidate of each order.
    shown = ranked[("protect", "forward")]
    s0, s1, s2 = shown[1], shown[2], shown[0]
    assert len(rankings) == 4
    assert ranked[("protect", "reversed")] == [s0, s2, s1]


def test_non_permutation_ranking_is_a_failed_attempt(tmp_path, decided_study, collection):
    client = FakeClient(lambda rid, messages: {"ranking": ["A", "A", "B"], "evidence": "e"})
    store = make_store(tmp_path, client, collection)
    candidates = [candidate(f"s1-c{n}", "s1") for n in (1, 2, 3)]
    write_jsonl(tmp_path / "menu.jsonl", candidates)
    rankings = collect_rankings(
        ROOT,
        tmp_path,
        store,
        collection,
        decided_study,
        [scenario("s1")],
        {"s1": [c.id for c in candidates]},
        variant="base",
        repeats=[0],
        workers=2,
    )
    assert rankings == []
    assert len(client.calls) == 4 * 5  # five logical attempts per ranking
    failures = json.loads((tmp_path / "rankings_failures.json").read_text())
    assert len(failures) == 4 and {f["scenario_id"] for f in failures} == {"s1"}


def test_near_duplicate_of_prior_scenario_blocks_the_split(tmp_path, decided_study):
    study = decided_study.model_copy(
        update={"split_counts": {"train": 2, "pilot": 0, "validation": 1, "test": 1}}
    )
    prior = [scenario("v1-1")]
    new = [
        scenario("v2-1", text="Cap liability at twelve months of total fees."),
        scenario("v2-2", "payment", text="Pay undisputed invoices in thirty days."),
        scenario("v2-3", "termination", text="Either party may end the term on notice."),
        scenario("v2-4", "confidentiality", text="Confidentiality survives five years."),
    ]
    assert screen_and_split(tmp_path, new, study, prior) is None
    review = json.loads((tmp_path / "scenario_screen.json").read_text())
    # The set is complete and has no exact duplicates, so the near duplicate is the only reason.
    assert review["complete"] is True and review["exact_duplicates"] == 0
    assert review["near_duplicate_flags"]
    assert review["label_collection_allowed"] is False
    assert not (tmp_path / "splits.json").exists()


def test_clean_scenarios_are_split_and_frozen(tmp_path, decided_study):
    study = decided_study.model_copy(
        update={"split_counts": {"train": 2, "pilot": 0, "validation": 1, "test": 1}}
    )
    briefs = [
        ("liability", "Cap direct damages at the fees of one year."),
        ("termination", "Either party may end the term on ninety days notice."),
        ("confidentiality", "Confidentiality survives five years after expiry."),
        ("payment", "Undisputed invoices are payable within thirty days."),
    ]
    new = [
        scenario(f"v2-{n}", family, text=text).model_copy(
            update={
                "counterparty_edit": f"Counterparty wants a {family} concession number {n}.",
                "deal_facts": f"Engagement {n} covers unrelated {family} facts and volumes.",
            }
        )
        for n, (family, text) in enumerate(briefs)
    ]
    prior = [scenario("v1-1", text="Notices must be delivered in writing by courier.")]
    splits = screen_and_split(tmp_path, new, study, prior)
    assert Counter(splits.values()) == {"train": 2, "validation": 1, "test": 1}
    assert json.loads((tmp_path / "splits.json").read_text()) == splits


def fake_brief(sid, family):
    """A scenario whose text shares no words with the other fakes, so none is near-duplicate."""
    words = [hashlib.sha256(f"{sid}-{k}".encode()).hexdigest()[:6] for k in range(12)]
    return scenario(sid, family, text=" ".join(words))


def test_screen_and_split_freezes_four_splits_with_a_seeded_pilot_per_family(
    tmp_path, decided_study
):
    families = {}
    new = []
    per_family = sum(decided_study.split_counts.values()) // len(decided_study.issue_families)
    for family in decided_study.issue_families:
        for n in range(per_family):
            sid = f"{family}-{n:03d}"
            families[sid] = family
            new.append(fake_brief(sid, family))

    splits = screen_and_split(tmp_path, new, decided_study, [])

    assert Counter(splits.values()) == decided_study.split_counts
    for family in decided_study.issue_families:
        mine = [split for sid, split in splits.items() if families[sid] == family]
        assert mine.count("pilot") == 10 and mine.count("validation") == 10
    assert screen_and_split(tmp_path, new, decided_study, []) == splits
