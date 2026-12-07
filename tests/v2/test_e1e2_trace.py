"""End-to-end E1 and E2 scoring through the judge store, with a judge that prefers a marker word."""

import re
from pathlib import Path

import pytest
from helpers import decided_collection
from test_judge import draft, scenario

from redline_align.providers import RequestStore
from redline_align.v2.endpoints import score_e1, score_e2
from redline_align.v2.judge import judge_directions, judge_preferences

ROOT = Path(__file__).resolve().parents[2]


class MarkerJudge:
    """Prefer the displayed clause that contains MARKER; a clause containing INVALID is invalid."""

    def __init__(self, kind):
        self.kind = kind

    def complete_json(self, *, model, messages, request_id, parameters):
        prompt = messages[0]["content"]
        if self.kind == "e1":
            a = re.search(r'Clause A: (".*?")\n', prompt).group(1)
            b = re.search(r'Clause B: (".*?")\n', prompt).group(1)
            verdict = "A" if "MARKER" in a else "B" if "MARKER" in b else "tie"
            return {"content": {"verdict": verdict, "evidence": "e"}}
        a = re.search(r'Candidate A: (".*?")\n', prompt).group(1)
        b = re.search(r'Candidate B: (".*?")\n', prompt).group(1)
        verdict = "A" if "MARKER" in a else "B" if "MARKER" in b else "tie"
        reply = {
            "a_valid": "INVALID" not in a,
            "b_valid": "INVALID" not in b,
            "winner": verdict,
            "evidence": "e",
        }
        return {"content": reply}


def make_store(tmp_path, kind, collection):
    return RequestStore(
        tmp_path,
        MarkerJudge(kind),
        {"roles": collection["roles"]},
        {"parameters": collection["parameters"]},
    )


@pytest.fixture
def collection(collection_config):
    return decided_collection(collection_config)


@pytest.mark.parametrize("combine", ["mean", "categorical"])
@pytest.mark.parametrize(("marked", "expected"), [("protect", 1.0), ("close", 0.0)])
def test_e1_scores_the_draft_that_carries_the_marker(
    tmp_path, collection, combine, marked, expected
):
    outputs = [
        draft("p", "s1", "protect", "Protect clause" + (" MARKER" if marked == "protect" else "")),
        draft("p", "s1", "close", "Close clause" + (" MARKER" if marked == "close" else "")),
    ]
    judged = judge_directions(
        ROOT,
        tmp_path,
        make_store(tmp_path, "e1", collection),
        collection,
        {"s1": scenario("s1")},
        outputs,
        "p",
        "training_judge",
        skip=set(),
        workers=2,
    )
    scores = score_e1(judged, outputs, set(), "p", "training_judge", combine, identical_score=0.0)
    assert scores == {"s1": expected}


@pytest.mark.parametrize(
    ("a_text", "b_text", "expected"),
    [
        ("A MARKER", "B", 1.0),  # the judge prefers a
        ("A", "B MARKER", 0.0),  # the judge prefers b
        ("A INVALID MARKER", "B", 0.0),  # a is invalid, so b wins whatever the judge says
        ("A INVALID", "B INVALID MARKER", 0.5),  # both invalid: a tie
        (None, "B", 0.0),  # a produced no clause, so it is invalid
    ],
)
def test_e2_applies_validity_precedence_to_the_judged_preference(
    tmp_path, decided_study, collection, a_text, b_text, expected
):
    outputs = []
    for profile in ("protect", "close"):
        outputs.append(draft("a", "s1", profile, a_text))
        outputs.append(draft("b", "s1", profile, b_text))
    judged = judge_preferences(
        ROOT,
        tmp_path,
        make_store(tmp_path, "e2", collection),
        collection,
        decided_study,
        {"s1": scenario("s1")},
        outputs,
        "a",
        "b",
        "training_judge",
        seed=1,
        variant="base",
        skip=set(),
        workers=2,
    )
    scores = score_e2(judged, outputs, set(), "a", "b", "training_judge", "mean")
    assert scores == {("s1", "protect"): expected, ("s1", "close"): expected}
