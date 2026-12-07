import json
from pathlib import Path

import pytest

from redline_align.artifacts import write_jsonl
from redline_align.v2 import redlinebench as rb
from redline_align.v2.config import load_v2_study
from redline_align.v2.endpoints import PROFILES

ROOT = Path(__file__).resolve().parents[2]
BODY = "Lorem ipsum dolor sit amet. " * 8  # 224 characters, eligible
PARAGRAPHS = [
    "P001: Short heading.",
    f"P002: {BODY}",
    f"P003: {'x' * 200}",
    f"P004: {'y' * 4001}",
    f"P005: {BODY}Extra.",
    f"P006: {BODY}More.",
    f"P007: {BODY}Last.",
]


def _rubric(rid: str, category: str, weight: int) -> dict:
    """One attorney criterion as stored in rubrics.json."""
    return {
        "id": rid,
        "criteria": f"Criterion text {rid}",
        "justification": f"Justification {rid}",
        "category": category,
        "weight": weight,
    }


def _write_task(source: Path, scenario: int, variant: str, rubrics: list[dict]) -> None:
    """Write one attorney-variant task with its rubrics.json and, for variant a, the contract."""
    folder = source / "tasks" / f"redline-s{scenario}-t1-g01{variant}"
    (folder / "tests").mkdir(parents=True)
    record = {
        "scenario_id": scenario,
        "scenario_label": f"Scenario {scenario}",
        "represented_party": "AgentCo" if scenario == 1 else "LargeCo",
        "counterparty": "LargeCo" if scenario == 1 else "AgentCo",
        "variant": variant,
        "input_group": f"s{scenario}-t1-g01",
        "rubrics": rubrics,
    }
    (folder / "tests/rubrics.json").write_text(json.dumps(record))
    if variant == "a":
        app = folder / "environment/app"
        (app / "grounding").mkdir(parents=True)
        (app / "grounding" / rb.CONTEXT_FILES[scenario]).write_text(
            "Title line\nCommercial  facts\nfor the deal.\n"
        )
        (app / "contract.paragraphs.txt").write_text("\n".join(PARAGRAPHS) + "\n")


@pytest.fixture
def source(tmp_path: Path) -> Path:
    """A two-scenario fake source; scenario 1 has variants a and b, scenario 2 has a."""
    root = tmp_path / "source"
    for scenario, variants in [(1, "ab"), (2, "a")]:
        for variant in variants:
            rubrics = [
                _rubric(f"s{scenario}{variant}-1", "Legal correctness", 3),
                _rubric(f"s{scenario}{variant}-2", "Negotiation Quality", 2),
            ]
            _write_task(root, scenario, variant, rubrics)
    return root


def _prepare(source: Path, out: Path, style: str = "v2") -> dict:
    """Prepare the fixture source against the repository's study and prompts."""
    out.mkdir(parents=True, exist_ok=True)
    return rb.prepare(ROOT, source, out, style)


def _rows(out: Path, style: str = "v2") -> list[dict]:
    """Rows of a prepared prompts file."""
    lines = (out / f"prompts__{style}.jsonl").read_text().splitlines()
    return [json.loads(line) for line in lines]


def test_prepare_eligibility_and_rows(source, tmp_path):
    out = tmp_path / "out"
    summary = _prepare(source, out)
    paragraphs = json.loads((out / "paragraphs.json").read_text())
    eligible = [p["pid"] for p in paragraphs["1"]["paragraphs"] if p["eligible"]]
    assert eligible == ["P002", "P003", "P005", "P006", "P007"]
    assert summary == {"scenarios": 2, "eligible": 10, "rows": 10 * len(PROFILES) * 2}
    rows = _rows(out)
    triage = next(r for r in rows if r["kind"] == "triage")
    edit = next(r for r in rows if r["kind"] == "edit")
    assert triage["id"] == f"s1-P002-{PROFILES[0]}-triage"
    assert triage["max_new_tokens"] == 8
    assert edit["id"] == f"s1-P002-{PROFILES[0]}-edit"
    assert edit["requires"] == triage["id"]
    assert edit["max_new_tokens"] == 512
    with pytest.raises(FileExistsError):
        _prepare(source, out)


@pytest.mark.parametrize("style", ["v1", "v2"])
def test_prompts_contain_clause_and_profile(source, tmp_path, style):
    out = tmp_path / style
    _prepare(source, out, style)
    study = load_v2_study(ROOT / "configs/v2/study.yaml")
    rows = _rows(out, style)
    for row in rows:
        text = row["messages"][0]["content"]
        assert study.profile_description(row["profile"], "base") in text
    triage = next(r for r in rows if r["kind"] == "triage")["messages"][0]["content"]
    assert "Answer with exactly one word: EDIT or LEAVE." in triage
    assert BODY.strip() in triage


def test_parse_edit():
    fenced = '```json\n{"replacement_clause": "New text.", "rationale": "why"}\n```'
    assert rb.parse_edit(fenced, "v1") == "New text."
    assert rb.parse_edit('{"rationale": "only"}', "v1") is None
    assert rb.parse_edit("no json here", "v1") is None
    assert rb.parse_edit("  Clause text.  \n", "v2") == "Clause text."
    assert rb.parse_edit("   ", "v2") is None


def test_assemble_decisions_and_document(source, tmp_path):
    prepared = tmp_path / "prepared"
    _prepare(source, prepared)
    rows = []
    for profile in PROFILES:
        rows += [
            # P002: EDIT with a real change
            {"id": f"s1-P002-{profile}-triage", "text": "EDIT\n"},
            {"id": f"s1-P002-{profile}-edit", "text": "Replacement clause."},
            # P003: EDIT with no edit row, so the edit is missing
            {"id": f"s1-P003-{profile}-triage", "text": "edit"},
            # P005: triage starts with neither word, so it is unparseable and treated as LEAVE
            {"id": f"s1-P005-{profile}-triage", "text": "maybe"},
            # P006: EDIT whose text only differs in whitespace, so it is identical
            {"id": f"s1-P006-{profile}-triage", "text": "EDIT"},
            {"id": f"s1-P006-{profile}-edit", "text": BODY.replace(" ", "  ") + "More."},
            # P007: LEAVE
            {"id": f"s1-P007-{profile}-triage", "text": "LEAVE"},
        ]
    gens = tmp_path / "gens.jsonl"
    write_jsonl(gens, rows)
    assembled = tmp_path / "assembled"
    stats = rb.assemble(prepared, gens, assembled, "pol", "v2")
    protect = stats[f"{PROFILES[0]}__s1"]
    assert protect == {
        "paragraphs": 7,
        "eligible": 5,
        "edit_decisions": 3,
        "changed": 1,
        "unparseable_triage": 1,
        "edit_missing_or_unparseable": 1,
        "identical_edits": 1,
    }
    body = json.loads((assembled / f"pol__{PROFILES[0]}__s1.json").read_text())
    assert body["changes"] == [
        {"pid": "P002", "original": BODY.strip(), "replacement": "Replacement clause."}
    ]
    assert "P002 [CHANGED]\nDELETED: " + BODY.strip() in body["document"]
    assert "\nINSERTED: Replacement clause." in body["document"]
    assert body["document"].startswith("P001: Short heading.")
    assert "P003: " + "x" * 200 in body["document"]
    assert "P006: " + BODY + "More." in body["document"]


def _request_rows(criteria: dict[str, list[str]], profile: str = "protect") -> list[dict]:
    """Judge request rows, one per task, for policy pol."""
    return [
        {
            "id": f"pol__{profile}__{task}",
            "policy": "pol",
            "profile": profile,
            "task": task,
            "scenario": 1,
            "criteria_ids": ids,
            "prompt": "",
        }
        for task, ids in criteria.items()
    ]


def test_judge_requests_one_row_per_variant_and_hides_weights(source, tmp_path):
    prepared = tmp_path / "prepared"
    _prepare(source, prepared)
    gens = tmp_path / "gens.jsonl"
    gens.write_text("")
    assembled = tmp_path / "assembled"
    rb.assemble(prepared, gens, assembled, "pol", "v2")
    summary = rb.judge_requests(source, assembled, tmp_path / "judge")
    rows = [
        json.loads(x) for x in (tmp_path / "judge/judge_requests.jsonl").read_text().splitlines()
    ]
    # Two profiles x (two variants of scenario 1 + one variant of scenario 2)
    assert summary == {"requests": 6}
    by_id = {row["id"]: row for row in rows}
    row = by_id[f"pol__{PROFILES[0]}__redline-s1-t1-g01b"]
    assert row["criteria_ids"] == ["s1b-1", "s1b-2"]
    assert "Criterion text s1b-1" in row["prompt"]
    assert "AgentCo against LargeCo (Scenario 1)" in row["prompt"]
    assert "Legal correctness" not in row["prompt"]
    assert "weight" not in row["prompt"]


def _score_source(tmp_path: Path, rubric_list: list[list[dict]]) -> Path:
    """A fake source with two scenario-1 tasks whose rubrics are given."""
    source = tmp_path / "score_source"
    _write_task(source, 1, "a", rubric_list[0])
    _write_task(source, 1, "b", rubric_list[1])
    return source


def _verdicts(judge: str, request_id: str, verdicts: dict[str, bool]) -> dict:
    """One judge's judgment row."""
    return {
        "id": request_id,
        "judge": judge,
        "verdicts": [
            {"id": cid, "verdict": "PASS" if ok else "FAIL", "reason": "r"}
            for cid, ok in verdicts.items()
        ],
    }


def test_score_rules_and_incomplete(tmp_path):
    source = _score_source(
        tmp_path,
        [
            [
                _rubric("c1", "Legal correctness", 4),
                _rubric("c2", "Negotiation Quality", 2),
                _rubric("c3", "Commercial Context", -1),
            ],
            [
                _rubric("d1", "Legal correctness", 1),
                _rubric("d2", "Commercial Context", -3),
            ],
        ],
    )
    judges = ["j1", "j2", "j3"]
    protect_a = "pol__protect__redline-s1-t1-g01a"
    protect_b = "pol__protect__redline-s1-t1-g01b"
    close_a = "pol__close__redline-s1-t1-g01a"
    close_b = "pol__close__redline-s1-t1-g01b"
    requests = tmp_path / "requests.jsonl"
    tasks = {
        "redline-s1-t1-g01a": ["c1", "c2", "c3"],
        "redline-s1-t1-g01b": ["d1", "d2"],
    }
    write_jsonl(requests, _request_rows(tasks) + _request_rows(tasks, profile="close"))
    judgments = tmp_path / "judgments.jsonl"
    rows = []
    # a: c1 passes in 2 of 3 judges, c2 in 1 of 3, c3 (penalty) in 2 of 3
    for judge, c1, c2, c3 in [
        ("j1", True, True, True),
        ("j2", True, False, True),
        ("j3", False, False, False),
    ]:
        rows.append(_verdicts(judge, protect_a, {"c1": c1, "c2": c2, "c3": c3}))
    # b: d1 fails for everyone, the penalty d2 passes for everyone and clamps the task to 0
    for judge in judges:
        rows.append(_verdicts(judge, protect_b, {"d1": False, "d2": True}))
    # close a is missing judge j3, so it is incomplete; close b is complete
    rows.append(_verdicts("j1", close_a, {"c1": True, "c2": True, "c3": True}))
    rows.append(_verdicts("j2", close_a, {"c1": True, "c2": True, "c3": True}))
    for judge in judges:
        rows.append(_verdicts(judge, close_b, {"d1": True, "d2": False}))
    write_jsonl(judgments, rows)

    summary = rb.score(source, requests, judgments, tmp_path / "scores", judges)
    protect = summary["results"]["pol"]["protect"]
    task_a = protect["tasks"]["redline-s1-t1-g01a"]
    # regime1: every judge must pass, and no criterion is passed by all three judges
    assert task_a["regime1_min"] == pytest.approx(0.0)
    # regime2: any judge; a penalty is lenient only if every judge applies it (j3 does not)
    assert task_a["regime2_max"] == pytest.approx(1.0)
    # regime3: strict for Legal and Commercial (the penalty applies), mean for Negotiation Quality
    assert task_a["regime3_domain"] == pytest.approx(max(0.0, (4 * 0 + 2 * (1 / 3) - 1 * 1) / 6))
    # majority: c1 and c3 pass with 2 of 3 judges, c2 does not
    assert task_a["majority"] == pytest.approx((4 * 1 + 2 * 0 - 1 * 1) / 6)
    task_b = protect["tasks"]["redline-s1-t1-g01b"]
    assert all(task_b[rule] == 0.0 for rule in rb.RULES)
    assert protect["complete_tasks"] == 2
    assert protect["scenarios"]["1"]["regime2_max"] == pytest.approx(1.0 / 2)
    assert protect["overall"]["majority"] == pytest.approx((0.5 + 0.0) / 2)

    close = summary["results"]["pol"]["close"]
    assert close["complete_tasks"] == 1
    assert summary["incomplete"] == [close_a]
    # close b: d1 passes for all judges and the penalty d2 is not triggered, so the reward is 1
    assert close["overall"]["regime2_max"] == pytest.approx(1.0)
    assert close["tasks"]["redline-s1-t1-g01b"]["majority"] == pytest.approx(1.0)
    assert "| pol | protect | 2 |" in (tmp_path / "scores/redlinebench_scores.md").read_text()


def test_score_rejects_unknown_category(tmp_path):
    source = _score_source(
        tmp_path,
        [[_rubric("c1", "Made up category", 1)], [_rubric("d1", "Legal correctness", 1)]],
    )
    requests = tmp_path / "requests.jsonl"
    write_jsonl(requests, _request_rows({"redline-s1-t1-g01a": ["c1"]}))
    judgments = tmp_path / "judgments.jsonl"
    write_jsonl(
        judgments,
        [
            _verdicts(judge, "pol__protect__redline-s1-t1-g01a", {"c1": True})
            for judge in ["j1", "j2"]
        ],
    )
    with pytest.raises(ValueError, match="Unknown RedlineBench category"):
        rb.score(source, requests, judgments, tmp_path / "scores", ["j1", "j2"])
