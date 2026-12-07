import json
from pathlib import Path

import pytest
from test_v2_pipeline import menu_for, scenario

from redline_align.artifacts import write_json, write_jsonl
from redline_align.config import load_yaml
from redline_align.providers import RequestStore
from redline_align.v2 import evaluate, runs
from redline_align.v2.config import load_v2_study
from redline_align.v2.schemas import ClauseOutput, PreferenceJudgment, Reversal, pair_id

ROOT = Path(__file__).resolve().parents[2]
STUDY = load_v2_study(ROOT / "configs/v2/study.yaml")
COLLECTION = load_yaml(ROOT / "configs/v2/collection.yaml")
REQUIRED = "regime3_domain"
MAIN = "regime3_domain__conditional__seed17"
GRID = [run.run_id for run in runs.stage_one(STUDY)]
ORDER = GRID[::-1]  # the intended ranking, top first: the stage-one run with the last rate and beta
LOW, MID, HIGH = sorted(STUDY.training.lr_grid)
TEST_IDS = ["x1", "x2", "x3"]
ALL_RUNS = [r.run_id for r in runs.run_matrix(STUDY) if r.purpose != "lr_selection"]
JUDGED = [r for r in ALL_RUNS if r.startswith(REQUIRED)]
CONDITIONAL = [r for r in JUDGED if "__conditional__" in r and "no_reversal" not in r]
POOLED = [r for r in JUDGED if "__pooled__" in r]
REGIME1_CONDITIONAL = [
    r.run_id
    for r in runs.run_matrix(STUDY)
    if r.source == "regime1_min" and r.arm == "conditional" and r.purpose == "main"
]


class FakeClient:
    """Answer each request from its id and count the calls that reach the model."""

    def __init__(self, answer):
        self.answer = answer
        self.calls = []

    def complete_json(self, *, model, messages, request_id, parameters):
        self.calls.append(request_id)
        return {"content": self.answer(request_id)}


def answer_judge(request_id):
    """E1 picks A; E2 picks A (left) with both clauses valid."""
    if request_id.startswith("e1-"):
        return {"verdict": "A", "evidence": "e"}
    return {"a_valid": True, "b_valid": True, "winner": "A", "evidence": "e"}


def output_rows(policy, split, ids, text) -> list[ClauseOutput]:
    """Clause outputs for every (scenario, profile); text(sid, profile) gives each clause."""
    return [
        ClauseOutput(
            id=f"{policy}-{sid}-{profile}",
            scenario_id=sid,
            profile=profile,
            policy_id=policy,
            seed=None,
            clause=text(sid, profile),
            raw_text="",
            status="ok",
        )
        for sid in ids
        for profile in ("protect", "close")
    ]


def write_generations(output: Path, policy: str, split: str, ids, *, changed: bool) -> None:
    """Generations that differ from base (changed) or reproduce it, with protect != close."""
    text = (lambda s, p: f"{policy} {s} {p}") if changed else (lambda s, p: f"base {s} {p}")
    write_jsonl(
        output / "generations" / f"{policy}__{split}.jsonl", output_rows(policy, split, ids, text)
    )


def split_run(output: Path) -> None:
    """Scenarios, the frozen split and a menu: validation v1, v2; test x1, x2, x3."""
    ids = ["v1", "v2", *TEST_IDS]
    write_jsonl(output / "scenarios.jsonl", [scenario(sid, "liability") for sid in ids])
    splits = {"v1": "validation", "v2": "validation", **dict.fromkeys(TEST_IDS, "test")}
    write_json(output / "splits.json", splits)
    write_jsonl(output / "menu.jsonl", menu_for("x1") + menu_for("x3"))


def write_order(output: Path, order: list[str]) -> None:
    """Validation rewards of stage-one runs, so that stage_one_ranking puts them in this order."""
    for i, run_id in enumerate(order):
        reward = {
            "n": 2,
            "accuracy": 1 - i / 10,
            "mean_margin": 0.0,
            "n_reversal": 1,
            "reversal_accuracy": 1 - i / 10,
            "by_profile": {},
        }
        write_json(output / "results" / run_id / "result.json", {"validation_reward": reward})


def write_manipulation(output: Path, run_id: str, source: str, *, passed: bool) -> None:
    """A manipulation record with the fields judge_test reads."""
    write_json(
        output / "manipulation" / f"{run_id}.json",
        {"run_id": run_id, "source": source, "passed": passed},
    )


def write_gate(output: Path, passed: bool) -> None:
    """A frozen stage gate record."""
    write_json(
        output / "stage_gate.json",
        {
            "passed": passed,
            "run_id": GRID[0],
            "learning_rate": LOW,
            "beta": STUDY.training.beta_grid[0],
            "changed_vs_base": 1.0,
            "profile_diff": 1.0,
            "candidates": [],
            "missing_runs": [],
        },
    )


def write_action(output: Path, train: list[str]) -> None:
    """The source decisions of the pilot, as gates.study_action returns them."""
    sources = ("regime1_min", "regime2_max", REQUIRED)
    write_json(
        output / "pilot" / "study_action.json",
        {"train": train, "dropped": [s for s in sources if s not in train]},
    )


def write_selected(output: Path) -> None:
    """The learning rates selected per arm."""
    selected = {"conditional": LOW, "pooled": LOW, "beta": STUDY.training.beta_grid[0]}
    write_json(output / "results" / "selected_lr.json", selected | {"from_stage_gate": GRID[0]})


def judge_ready(output: Path, *, gate=True, action=(REQUIRED,)) -> None:
    """Write the gate records judge_test reads: passing manipulation for every conditional run."""
    write_selected(output)
    write_gate(output, gate)
    write_action(output, list(action))
    for run_id in CONDITIONAL:
        write_manipulation(output, run_id, REQUIRED, passed=True)


def judge_store(output: Path):
    """A RequestStore over a fake client, as the paid steps build over the real one."""
    client = FakeClient(answer_judge)
    store = RequestStore(
        output, client, {"roles": COLLECTION["roles"]}, {"parameters": COLLECTION["parameters"]}
    )
    return client, store


@pytest.fixture
def run_dir(tmp_path):
    split_run(tmp_path)
    write_generations(tmp_path, "base", "validation", ["v1", "v2"], changed=False)
    return tmp_path


def test_manipulation_records_pass_or_fail_and_never_an_escalation(run_dir):
    write_selected(run_dir)
    write_generations(run_dir, MAIN, "validation", ["v1", "v2"], changed=False)
    record = evaluate.manipulation(ROOT, run_dir, MAIN)
    assert record["passed"] is False
    assert "escalation_run_id" not in record and "escalated" not in record
    assert json.loads((run_dir / "manipulation" / f"{MAIN}.json").read_text()) == record
    with pytest.raises(ValueError, match="escalation"):
        evaluate.manipulation(ROOT, run_dir, f"{MAIN}__esc_lr{MID:g}")


def test_stage_gate_passes_with_the_top_ranked_run_and_freezes(run_dir):
    write_order(run_dir, ORDER)
    write_generations(run_dir, ORDER[0], "validation", ["v1", "v2"], changed=True)
    first = evaluate.stage_gate(ROOT, run_dir)
    top = STUDY.training.beta_grid[-1]
    assert first["passed"] is True
    assert first["run_id"] == ORDER[0]
    assert (first["learning_rate"], first["beta"]) == (HIGH, top)
    assert (first["changed_vs_base"], first["profile_diff"]) == (1.0, 1.0)
    assert [c["run_id"] for c in first["candidates"]] == ORDER
    assert first["missing_runs"] == []
    write_order(run_dir, GRID)
    assert evaluate.stage_gate(ROOT, run_dir) == first


def test_stage_gate_takes_the_second_run_when_the_top_fails(run_dir):
    write_order(run_dir, ORDER)
    write_generations(run_dir, ORDER[0], "validation", ["v1", "v2"], changed=False)
    write_generations(run_dir, ORDER[1], "validation", ["v1", "v2"], changed=True)
    result = evaluate.stage_gate(ROOT, run_dir)
    assert result["passed"] is True
    assert result["run_id"] == ORDER[1]
    assert [c["passed"] for c in result["candidates"][:2]] == [False, True]


def test_stage_gate_fails_with_no_run_id_when_no_run_passes(run_dir):
    write_order(run_dir, ORDER)
    for run_id in ORDER:
        write_generations(run_dir, run_id, "validation", ["v1", "v2"], changed=False)
    result = evaluate.stage_gate(ROOT, run_dir)
    assert result["passed"] is False
    assert result["run_id"] is None and result["learning_rate"] is None and result["beta"] is None
    assert result["changed_vs_base"] is None and result["profile_diff"] is None
    assert not any(c["passed"] for c in result["candidates"])


def test_stage_gate_ranks_a_partial_grid_and_lists_the_missing_runs(run_dir):
    present = ORDER[:3]
    write_order(run_dir, present)
    write_generations(run_dir, present[0], "validation", ["v1", "v2"], changed=True)
    result = evaluate.stage_gate(ROOT, run_dir)
    assert result["run_id"] == present[0]
    assert [c["run_id"] for c in result["candidates"]] == present
    assert result["missing_runs"] == [r for r in GRID if r not in present]


def test_stage_gate_skips_a_run_without_validation_generations(run_dir):
    write_order(run_dir, ORDER)
    write_generations(run_dir, ORDER[1], "validation", ["v1", "v2"], changed=True)
    result = evaluate.stage_gate(ROOT, run_dir)
    assert result["run_id"] == ORDER[1]
    assert result["candidates"][0]["generated"] is False
    assert result["candidates"][0]["passed"] is False


def test_stage_gate_refuses_without_any_stage_one_result(run_dir):
    with pytest.raises(ValueError, match="no stage-one run"):
        evaluate.stage_gate(ROOT, run_dir)


def test_judge_test_refuses_without_the_source_decision(run_dir):
    judge_ready(run_dir)
    (run_dir / "pilot" / "study_action.json").unlink()
    _, store = judge_store(run_dir)
    with pytest.raises(ValueError, match="study_action"):
        evaluate.judge_test(ROOT, run_dir, store, COLLECTION)


def test_judge_test_refuses_when_no_source_is_trained(run_dir):
    judge_ready(run_dir, action=())
    _, store = judge_store(run_dir)
    with pytest.raises(ValueError, match="no trained source"):
        evaluate.judge_test(ROOT, run_dir, store, COLLECTION)


def test_judge_test_refuses_before_the_stage_gate_passes(run_dir):
    judge_ready(run_dir, gate=False)
    _, store = judge_store(run_dir)
    with pytest.raises(ValueError, match="stage_gate did not pass"):
        evaluate.judge_test(ROOT, run_dir, store, COLLECTION)


def test_judge_test_stops_when_a_required_conditional_run_fails(run_dir):
    judge_ready(run_dir)
    write_manipulation(run_dir, MAIN, REQUIRED, passed=False)
    _, store = judge_store(run_dir)
    with pytest.raises(ValueError, match="failed the manipulation check"):
        evaluate.judge_test(ROOT, run_dir, store, COLLECTION)


def test_judge_test_needs_a_record_for_every_conditional_run(run_dir):
    judge_ready(run_dir)
    (run_dir / "manipulation" / f"{CONDITIONAL[-1]}.json").unlink()
    _, store = judge_store(run_dir)
    with pytest.raises(ValueError, match="no manipulation record"):
        evaluate.judge_test(ROOT, run_dir, store, COLLECTION)


def test_judge_test_judges_every_run_of_a_passing_source(run_dir):
    judge_ready(run_dir)
    write_generations(run_dir, "base", "test", TEST_IDS, changed=False)
    for run_id in JUDGED:
        write_generations(run_dir, run_id, "test", TEST_IDS, changed=True)
    client, store = judge_store(run_dir)
    report = evaluate.judge_test(ROOT, run_dir, store, COLLECTION, workers=1)
    assert report["runs"] == JUDGED  # comparators are judged unconditionally
    assert report["e1_missing"] == dict.fromkeys(JUDGED, 0)
    assert report["complete"] is True
    assert sum(c.startswith("e1-") for c in client.calls) == 6 * len(JUDGED)  # 3 contexts x 2


def test_a_failing_non_required_source_is_skipped(run_dir):
    judge_ready(run_dir, action=("regime1_min", REQUIRED))
    for run_id in REGIME1_CONDITIONAL:
        write_manipulation(run_dir, run_id, "regime1_min", passed=False)
    write_generations(run_dir, "base", "test", TEST_IDS, changed=False)
    for run_id in JUDGED:
        write_generations(run_dir, run_id, "test", TEST_IDS, changed=True)
    _, store = judge_store(run_dir)
    # No regime1 drafts exist: judging it would raise, so a clean report shows it was skipped.
    report = evaluate.judge_test(ROOT, run_dir, store, COLLECTION, workers=1)
    assert report["runs"] == JUDGED


def drafts(policy: str, base: bool) -> list[ClauseOutput]:
    """Test drafts: x2 is identical under both profiles and in base; x1 and x3 differ by profile."""
    return output_rows(
        policy,
        "test",
        TEST_IDS,
        lambda s, p: "same" if s == "x2" else (f"base {s} {p}" if base else f"{policy} {s} {p}"),
    )


def direction(run_id, ids, sid, order, verdict):
    """One E1 judgment of a run; forward shows protect first, reversed shows close first."""
    protect, close = ids[(sid, "protect")], ids[(sid, "close")]
    left, right = (protect, close) if order == "forward" else (close, protect)
    return {
        "id": f"e1-{sid}-{order}",
        "policy_id": run_id,
        "scenario_id": sid,
        "seed": 17,
        "left_output_id": left,
        "right_output_id": right,
        "judge": "evaluation_judge",
        "order": order,
        "status": "ok",
        "verdict": verdict,
        "evidence": "",
    }


def preference(ids, base_ids, sid, profile, order, winner) -> PreferenceJudgment:
    """One E2 judgment of the run (policy a) against base; forward shows the run first."""
    run, base = ids[(sid, profile)], base_ids[(sid, profile)]
    forward = order == "forward"
    return PreferenceJudgment(
        id=f"e2-{sid}-{profile}-{order}",
        left_policy=MAIN if forward else "base",
        right_policy="base" if forward else MAIN,
        scenario_id=sid,
        profile=profile,
        seed=17,
        left_output_id=run if forward else base,
        right_output_id=base if forward else run,
        judge="evaluation_judge",
        order=order,
        status="ok",
        winner=winner,
        left_valid=True,
        right_valid=True,
    )


def test_score_computes_hand_checked_endpoints(run_dir):
    judge_ready(run_dir, action=("regime1_min", REQUIRED))
    for run_id in REGIME1_CONDITIONAL:
        write_manipulation(run_dir, run_id, "regime1_min", passed=False)
    base_rows = drafts("base", base=True)
    write_jsonl(run_dir / "generations" / "base__test.jsonl", base_rows)
    base_ids = {(row.scenario_id, row.profile): row.id for row in base_rows}
    for run_id in JUDGED:
        write_jsonl(run_dir / "generations" / f"{run_id}__test.jsonl", drafts(run_id, base=False))

    reversals = [
        Reversal(
            pair_id=pair_id(sid, w1, w2),
            scenario_id=sid,
            source=REQUIRED,
            variant="base",
            protect_winner_id=w1,
            close_winner_id=w2,
        )
        for sid, w1, w2 in [("x1", "x1-c1", "x1-c2"), ("x3", "x3-c1", "x3-c2")]
    ]
    write_jsonl(run_dir / "reversals" / f"{REQUIRED}__test.jsonl", reversals)

    def reward(sid, profile, candidate, value):
        return {
            "policy_id": "",  # set per run below
            "scenario_id": sid,
            "profile": profile,
            "candidate_id": candidate,
            "reward": value,
        }

    # x1: both profiles rank their own winner first. x3: protect ranks the wrong clause first.
    rewards = [
        reward("x1", "protect", "x1-c1", 1.0),
        reward("x1", "protect", "x1-c2", 0.0),
        reward("x1", "close", "x1-c2", 1.0),
        reward("x1", "close", "x1-c1", 0.0),
        reward("x3", "protect", "x3-c1", 0.0),
        reward("x3", "protect", "x3-c2", 1.0),
        reward("x3", "close", "x3-c2", 1.0),
        reward("x3", "close", "x3-c1", 0.0),
    ]
    (run_dir / "rewards").mkdir()
    for run_id in CONDITIONAL + POOLED:
        lines = [{**r, "policy_id": run_id} for r in rewards]
        (run_dir / "rewards" / f"{run_id}.jsonl").write_text(
            "".join(json.dumps(r) + "\n" for r in lines)
        )

    # E1: conditional runs - x1 protect wins both orders (1.0), x3 orders disagree (split, 0.5),
    # x2 identical (0.5). Pooled runs - x1 tie in both orders (0.5), x3 and x2 as conditional.
    for run_id in CONDITIONAL + POOLED:
        ids = {(row.scenario_id, row.profile): row.id for row in drafts(run_id, base=False)}
        x1 = ("tie", "tie") if run_id in POOLED else ("left", "right")
        e1 = [
            direction(run_id, ids, "x1", "forward", x1[0]),
            direction(run_id, ids, "x1", "reversed", x1[1]),
            direction(run_id, ids, "x3", "forward", "left"),
            direction(run_id, ids, "x3", "reversed", "left"),
        ]
        write_jsonl(run_dir / "judgments" / "e1" / run_id / "direction_judgments.jsonl", e1)

    # E2 vs base for the first conditional run only: x1 wins both orders (1.0); x2 is an
    # auto-tie; x3 is a tie in forward and a loss for the run in reversed (0.5 and 0 -> 0.5 each).
    ids = {(row.scenario_id, row.profile): row.id for row in drafts(MAIN, base=False)}
    e2 = []
    for profile in ("protect", "close"):
        e2.append(preference(ids, base_ids, "x1", profile, "forward", "left"))
        e2.append(preference(ids, base_ids, "x1", profile, "reversed", "right"))
        e2.append(preference(ids, base_ids, "x3", profile, "forward", "tie"))
        e2.append(preference(ids, base_ids, "x3", profile, "reversed", "left"))
    write_jsonl(
        run_dir / "judgments" / "e2" / f"{MAIN}__vs__base" / "preference_judgments.jsonl", e2
    )

    result = evaluate.score(ROOT, run_dir)
    assert result["alpha"] == pytest.approx(0.05)
    assert result["sources"]["regime1_min"] == {"failed_manipulation": True}
    assert result["sources"]["regime2_max"] == {"dropped": True}
    source = result["sources"][REQUIRED]
    block = source["runs"][MAIN]
    assert block["e1"]["e1"] == pytest.approx(2 / 3)
    assert block["e1"]["n_contexts"] == 3
    assert block["e1"]["n_identical"] == 1
    assert block["e1"]["n_failed_generation"] == 0
    assert block["e1"]["identity_rate"] == {"identical": 2, "total": 6}
    assert block["e1"]["split_rate"] == {"n_both_orders": 2, "n_split_flip": 1, "n_split_tie": 0}
    assert block["e1"]["e1_differing_only"] == {"n": 2, "e1": pytest.approx(0.75)}
    assert block["e1"]["e1_single_order_v1_rule"]["n"] == 3
    assert block["e2_vs_base"]["win_share"] == pytest.approx(4 / 6)
    assert block["e2_vs_base"]["n_items"] == 6
    assert block["e2_vs_base"]["split_rate"] == {
        "n_both_orders": 4,
        "n_split_flip": 0,
        "n_split_tie": 2,
    }
    assert block["reversal_accuracy"]["share"] == pytest.approx(0.75)
    assert block["reversal_accuracy"]["n_items"] == 4

    # Conditional minus pooled on E1: per context 0.5 (x1), 0 (x2), 0 (x3); mean 1/6, with a CI.
    e1 = source["contrasts"]["conditional_vs_pooled"]["e1"]
    assert e1["complete"] is True
    assert e1["estimate"] == pytest.approx(1 / 6)
    assert e1["ci"][0] <= e1["estimate"] <= e1["ci"][1]
    assert e1["p"] is not None
    # No E2 between the conditional and pooled runs was judged, so H2 is missing.
    assert source["contrasts"]["conditional_vs_pooled"]["e2"]["complete"] is False
    reversal = source["contrasts"]["conditional_vs_pooled"]["reversal"]
    assert reversal["complete"] is True and reversal["estimate"] == pytest.approx(0.0)

    family = result["family"]
    assert family["complete"] is False
    assert family["hypotheses"]["H1_e1_conditional_vs_pooled"]["p"] is not None
    assert family["hypotheses"]["H2_e2_conditional_vs_pooled"] == {
        "p": None,
        "p_holm": None,
        "reject": None,
    }
    assert json.loads((run_dir / "results" / "endpoints.json").read_text())["n_test_contexts"] == 3


def test_family_adjusts_the_three_hypotheses_by_holm() -> None:
    family = evaluate._family({"H1": 0.01, "H2": 0.04, "H3": 0.03}, 0.05)
    assert family["complete"] is True
    # Sorted 0.01, 0.03, 0.04 with multipliers 3, 2, 1: 0.03, 0.06, then max(0.06, 0.04) = 0.06.
    holm = {k: v["p_holm"] for k, v in family["hypotheses"].items()}
    assert holm == pytest.approx({"H1": 0.03, "H2": 0.06, "H3": 0.06})
    assert {k: v["reject"] for k, v in family["hypotheses"].items()} == {
        "H1": True,
        "H2": False,
        "H3": False,
    }


def test_incomplete_family_keeps_m_and_rejects_nothing() -> None:
    family = evaluate._family({"H1": 0.01, "H2": None, "H3": 0.03}, 0.05)
    assert family["complete"] is False
    assert family["hypotheses"] == {
        "H1": {"p": 0.01, "p_holm": None, "reject": None},
        "H2": {"p": None, "p_holm": None, "reject": None},
        "H3": {"p": 0.03, "p_holm": None, "reject": None},
    }


def test_write_generation_inputs_writes_scenarios_and_reward_rows(run_dir):
    result = evaluate.write_generation_inputs(ROOT, run_dir, "test")
    assert result == {"scenarios": 3, "reward_rows": None}
    assert len((run_dir / "eval" / "scenarios__test.jsonl").read_text().splitlines()) == 3
    with pytest.raises(ValueError, match="test split only"):
        evaluate.write_generation_inputs(ROOT, run_dir, "validation", source=REQUIRED)
    reversal = Reversal(
        pair_id=pair_id("x1", "x1-c1", "x1-c2"),
        scenario_id="x1",
        source=REQUIRED,
        variant="base",
        protect_winner_id="x1-c1",
        close_winner_id="x1-c2",
    )
    write_jsonl(run_dir / "reversals" / f"{REQUIRED}__test.jsonl", [reversal])
    result = evaluate.write_generation_inputs(ROOT, run_dir, "test", source=REQUIRED)
    assert result == {"scenarios": 3, "reward_rows": 4}  # two profiles x two winners


def test_summary_gives_a_ci_only_when_every_context_is_complete():
    full = evaluate._summary({"a": 0.2, "b": 0.4, "c": 0.1}, 3, (0.0, 0.5), STUDY)
    assert full["complete"] is True
    assert full["estimate"] == pytest.approx(0.7 / 3)
    assert full["ci"][0] <= full["estimate"] <= full["ci"][1]
    assert 0 < full["p"] <= 1
    partial = evaluate._summary({"a": 0.2}, 3, (0.0, 0.5), STUDY)
    assert partial == {"complete": False, "n": 3, "n_complete": 1, "bounds": [0.0, 0.5]}
